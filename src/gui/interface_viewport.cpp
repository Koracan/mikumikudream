#include "gui/interface_support.h"

#include "gui/language.h"
#include "gui/properties_panel.h"
#include "gui/viewport.h"
#include "gui/window.h"

#include "session/selection.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/view_orbit.h"
#include "core/text_builder.h"
#include "operators/text_lists.h"
#include "operators/scene_camera.h"
#include "operators/values.h"
#include "operators/gizmo_machine.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/derived_store.h"
#include "operators/picture.h"
#include "operators/rig_family.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "io/data_sink_text.h"
#include "session/phase_ledger.h"
#include "session/view_write.h"

#include <QtQuick/QQuickWindow>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <iterator>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerWith;
using operators::OperatorData;
using operators::Params;

//   The eight keys this viewport judges. One table behind the values cell a script reads, the key a press lands on and
//   the sentence a refusal names, so the three cannot say different things.
enum class ViewportKey { Translate, Rotate, AxisX, AxisY, AxisZ, Cancel, Play, HandOver };

struct ViewportKeyName {
    ViewportKey key;
    const char *name;
};

const ViewportKeyName kTheViewportKeys[] = {
    {ViewportKey::Translate, "g"},     {ViewportKey::Rotate, "r"},   {ViewportKey::AxisX, "x"},
    {ViewportKey::AxisY, "y"},         {ViewportKey::AxisZ, "z"},    {ViewportKey::Cancel, "escape"},
    {ViewportKey::HandOver, "return"}, {ViewportKey::Play, "space"},
};

bool a_viewport_key(const std::string &name, ViewportKey *out) {
    for (const ViewportKeyName &one : kTheViewportKeys) {
        if (name != one.name)
            continue;
        if (out != nullptr)
            *out = one.key;
        return true;
    }
    return false;
}

const char *viewport_key_name(ViewportKey key) {
    for (const ViewportKeyName &one : kTheViewportKeys) {
        if (one.key == key)
            return one.name;
    }
    return "";
}

std::string viewport_key_values_text(const std::string &separator) {
    TextBuilder text;
    for (const ViewportKeyName &one : kTheViewportKeys) {
        if (text.value().size() != 0)
            text.literal(separator);
        text.literal(one.name);
    }
    return text.take();
}

double a_number_of(const std::string &text, double fallback) {
    if (text.empty())
        return fallback;
    return std::strtod(text.c_str(), nullptr);
}

//   The three handles of each drag, one per letter: the axis a key locks a drag to is the handle of that drag that
//   stands on it.
values::GizmoHandle handle_along_axis(char axis, bool rotate) {
    if (axis == 'y')
        return rotate ? values::GizmoHandle::RotateY : values::GizmoHandle::TranslateY;
    if (axis == 'z')
        return rotate ? values::GizmoHandle::RotateZ : values::GizmoHandle::TranslateZ;
    return rotate ? values::GizmoHandle::RotateX : values::GizmoHandle::TranslateX;
}

//   Whether the bone the drag stands on turns around its own fixed axis: such a bone answers a turn in no other
//   direction, so a letter cannot lock a rotation of it to one.
bool selection_turns_around_a_fixed_axis(const EditData &edit, const session::View &view) {
    const ModelAsset *asset = operators::gizmo_detail::standing_asset(edit, view);
    const int selected = view.selection().main_bone();
    if (asset == nullptr || selected < 0 || static_cast<std::size_t>(selected) >= asset->skeleton.bones.size())
        return false;
    return asset->skeleton.bones[static_cast<std::size_t>(selected)].has_fixed_axis;
}

//   One navigation of the camera this view looks through. Free, that is the editor camera: the step is immediate and
//   the camera becomes the one the picture is drawn through. Attached, that is the scene camera: the step is held as
//   that camera's candidate framing, which camera_set_key lands as this frame's key.
void camera_navigated(const EditData &edit, session::View *view, bool pan, float dx, float dy, int height) {
    if (view->attached()) {
        const FrameIndex frame = operators::frame_this_session_stands_on(edit, *view);
        CameraParameters camera = operators::scene_camera_at(edit, *view, frame).camera;
        camera =
            pan ? values::scene_camera_pan(camera, dx, dy, height).camera : values::scene_camera_orbit(camera, dx, dy);
        GestureOverride candidate = view->candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = camera;
        candidate.put_camera(entry);
        *view = session::write_candidate(*view, candidate);
        return;
    }
    //   The first gesture seats the editor camera on the framing the picture already had (this frame's scene camera),
    //   so the step is the gesture's own and the eye does not jump.
    const FrameIndex frame = operators::frame_this_session_stands_on(edit, *view);
    EditorCamera camera = view->editor_camera().active
                              ? view->editor_camera()
                              : editor_camera_from(operators::scene_camera_at(edit, *view, frame).camera);
    if (pan)
        (void)editor_camera_pan(&camera, dx, dy, height);
    else
        (void)editor_camera_orbit(&camera, dx, dy);
    *view = session::write_editor_camera(*view, camera);
}

//   What one beat of the viewport walked, whether the world moved and what the batch it handed over holds.
struct BeatFacts {
    std::string beat;
    bool playing = false;
    bool world_advanced = false;
    bool world_carried = false;
    long long world_moves = 0;
    bool assembled = false;
    long long frame = 0;
    std::string pixels;
    std::string picture;
    bool drawn = false;
    long long draws = 0;
};

void write_beat_data(OperatorData &data, const BeatFacts &facts) {
    data.key("beat").text(facts.beat);
    data.key("playing").truth(facts.playing);
    data.key("world_advanced").truth(facts.world_advanced);
    data.key("world_carried").truth(facts.world_carried);
    data.key("world_moves").integer(facts.world_moves);
    data.key("assembled").truth(facts.assembled);
    data.key("frame").integer(facts.frame);
    data.key("pixels").text(facts.pixels);
    data.key("picture").text(facts.picture);
    data.key("drawn").truth(facts.drawn);
    data.key("draws").integer(facts.draws);
}

//   What this run handed the picture: the counters, the batch the item drew, the beat's own costs and the pointer the
//   widget last saw.
struct LedgerFacts {
    long long handovers = 0;
    long long pointer_events = 0;
    long long beats = 0;
    long long beats_due = 0;
    long long beat_lag_ms = 0;
    long long beats_dropped = 0;
    std::string picture;
    long long frame = 0;
    long long instances = 0;
    std::string pixels;
    long long draws = 0;
    bool drawn = false;
    std::string draw_failure;
    long long marker_segments = 0;
    long long cost_rounds = 0;
    double round_us = 0.0;
    double hand_over_us = 0.0;
    double upload_us = 0.0;
    double draw_us = 0.0;
    double device_pixel_ratio = 1.0;
    std::optional<ViewPointerPhase> last_phase;
    bool mouse_tracking = false;
    long long cursor = 0;
    std::vector<std::string> notes;
};

void write_ledger_data(OperatorData &data, const LedgerFacts &facts) {
    data.key("handovers").integer(facts.handovers);
    data.key("pointer_events").integer(facts.pointer_events);
    data.key("beats").integer(facts.beats);
    data.key("beats_due").integer(facts.beats_due);
    data.key("beat_lag_ms").integer(facts.beat_lag_ms);
    data.key("beats_dropped").integer(facts.beats_dropped);
    data.key("picture").text(facts.picture);
    data.key("frame").integer(facts.frame);
    data.key("instances").integer(facts.instances);
    data.key("picture_pixels").text(facts.pixels);
    data.key("draws").integer(facts.draws);
    data.key("drawn").truth(facts.drawn);
    data.key("draw_failure").text(facts.draw_failure);
    data.key("marker_segments").integer(facts.marker_segments);
    data.key("cost_rounds").integer(facts.cost_rounds);
    data.key("round_us").number(facts.round_us);
    data.key("hand_over_us").number(facts.hand_over_us);
    data.key("upload_us").number(facts.upload_us);
    data.key("draw_us").number(facts.draw_us);
    data.key("device_pixel_ratio").number(facts.device_pixel_ratio);
    data.key("last_phase").text(facts.last_phase ? view_pointer_phase_name(*facts.last_phase) : "");
    data.key("mouse_tracking").truth(facts.mouse_tracking);
    data.key("cursor").integer(facts.cursor);
    //   The drawing layer's own lines: they come from src/gpu_render, which this pass cannot change, so they are carried
    //   as the strings that layer spells them as.
    if (!facts.notes.empty()) {
        data.key("notes").begin_array();
        for (const std::string &note : facts.notes)
            data.text(note);
        data.end_array();
    }
}

//   The cells one ledger answer holds, read off the widget and the window that owns it: the drawing round's own report
//   and cost, the counters beside them, and the beat the window is on.
LedgerFacts ledger_facts_of(const Viewport &viewport) {
    MainWindow *window = window_of_this_run();
    const PointerEvent &pointer = viewport.last_pointer();
    const Viewport::Report report = viewport.report();
    const Viewport::BeatCost cost = viewport.beat_cost();
    const QQuickWindow *quick_window = viewport.window();
    LedgerFacts facts;
    facts.handovers = viewport.handovers();
    facts.pointer_events = viewport.pointer_events();
    if (window != nullptr) {
        facts.beats = window->beats();
        facts.beats_due = window->beats_due();
        facts.beat_lag_ms = window->beat_lag_ms();
        facts.beats_dropped = window->beats_dropped();
        facts.cursor = window->session().view().cursor();
    }
    facts.picture = viewport.last_picture();
    facts.frame = viewport.last_frame();
    facts.instances = viewport.last_instances();
    facts.pixels = TextBuilder().integer(report.pixels.width()).literal("x").integer(report.pixels.height()).take();
    facts.draws = report.frames;
    facts.drawn = report.ok;
    facts.draw_failure = report.failure;
    facts.marker_segments = static_cast<long long>(report.marker_segments);
    facts.cost_rounds = viewport.beat_rounds();
    facts.round_us = cost.round_us;
    facts.hand_over_us = cost.hand_over_us;
    facts.upload_us = cost.upload_us;
    facts.draw_us = cost.draw_us;
    facts.device_pixel_ratio = quick_window != nullptr ? quick_window->devicePixelRatio() : 1.0;
    facts.last_phase = pointer.phase;
    facts.mouse_tracking = viewport.acceptHoverEvents();
    facts.notes = report.notes;
    return facts;
}

//   The pixel one bone stands on: which bone of which model, the frame, the pair of pixels it was laid out on and the
//   world position it was drawn at.
void write_pixel_of_data(OperatorData &data, const operators::BonePixel &where) {
    data.key("model").text(where.model_cell);
    data.key("bone").integer(where.bone);
    data.key("bone_name").text(where.bone_name);
    data.key("frame").integer(where.frame);
    data.key("size").text(TextBuilder().integer(where.width).literal("x").integer(where.height).take());
    data.key("pixel_x").number(where.pixel_x);
    data.key("pixel_y").number(where.pixel_y);
    data.key("world").begin_array();
    data.number(where.world.x);
    data.number(where.world.y);
    data.number(where.world.z);
    data.end_array();
}

//   The pointer the viewport widget's own handlers last received, as that widget recorded it.
void write_viewport_pointer_data(OperatorData &data, const PointerEvent &pointer, long long pointer_events) {
    data.key("phase").text(pointer.phase ? view_pointer_phase_name(*pointer.phase) : "");
    data.key("button").text(pointer.button ? view_pointer_button_name(*pointer.button) : "");
    data.key("pointer_x").number(pointer.x);
    data.key("pointer_y").number(pointer.y);
    data.key("pointer_events").integer(pointer_events);
}

//   A g or r press: the drag it opened and whether the machine took it.
void write_drag_key_data(OperatorData &data, const std::string &key, const std::string &gesture, bool ok) {
    data.key("key").text(key);
    data.key("gesture").text(gesture);
    data.key("ok").truth(ok);
}

//   The escape key: the candidate the drag held is dropped.
void write_cancel_key_data(OperatorData &data) {
    data.key("key").text("escape");
    data.key("cancelled").truth(true);
    data.key("candidate").truth(false);
}

//   The space key: the playback is the other way round from what it was.
void write_play_key_data(OperatorData &data, bool playing) {
    data.key("key").text("space");
    data.key("playing").truth(playing);
}

//   A letter that locks the axis of the drag that runs, or one that had no drag to lock.
void write_axis_key_data(OperatorData &data, const std::string &key, bool locked, bool rotates, bool ok) {
    data.key("key").text(key);
    data.key("locked").truth(locked);
    if (!locked)
        return;
    data.key("gesture").text(rotates ? "rotate" : "translate");
    data.key("axis").text(key);
    data.key("ok").truth(ok);
}

//   The phases this port takes: a wheel turns the view through the call that owns it, so it is not one of them.
const ViewPointerPhase kThePhases[] = {
    ViewPointerPhase::Press,
    ViewPointerPhase::Move,
    ViewPointerPhase::Release,
};

std::string phase_values(std::string_view separator) {
    std::vector<std::string> names;
    for (const ViewPointerPhase phase : kThePhases)
        names.push_back(view_pointer_phase_name(phase));
    TextBuilder values;
    operators::write_joined(values, names, separator);
    return values.take();
}

bool a_phase_this_call_takes(std::string_view text, ViewPointerPhase *out) {
    for (const ViewPointerPhase phase : kThePhases) {
        if (text != view_pointer_phase_name(phase))
            continue;
        *out = phase;
        return true;
    }
    return false;
}

}

QString Viewport::ledgerJson() const {
    io::TextSink sink;
    OperatorData data(sink);
    write_ledger_data(data, ledger_facts_of(*this));
    return QString::fromStdString(sink.take());
}

void register_viewport_calls() {

    add_operator(a_call_with_data(
        "viewport_ledger", "the devices and the batches this run handed to the picture", {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            LedgerFacts facts;
            facts.notes.push_back(std::string());
            write_ledger_data(data, facts);
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("viewport_ledger", answer);
            if (window == nullptr)
                return answer;
            const Viewport *viewport = window->viewport();
            if (viewport == nullptr) {
                answer.refuse("viewport_ledger: this window has no viewport widget; nothing was read");
                return answer;
            }
            write_ledger_data(data, ledger_facts_of(*viewport));
            return answer;
        }));

    add_operator(a_call_with_data(
        "pixel_of", "the pixel one bone stands on in this viewport at the frame the session stands on",
        {
            {"bone", true, "which bone, by the index the session's own bone list gives it", "",
             operators::ParamType::Integer},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_pixel_of_data(data, operators::BonePixel{});
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("pixel_of", answer);
            if (window == nullptr)
                return answer;
            const int bone = static_cast<int>(operators::param_integer(params, "bone"));
            std::string no_canvas;
            const ViewportSite site = canvas_of_window(&no_canvas);
            if (!site.known()) {
                answer.refuse(
                    TextBuilder().literal("pixel_of: refusing: ").literal(no_canvas).literal("; nothing was read"));
                return answer;
            }
            const operators::BonePixel where = operators::pixel_of_a_bone(edit, view, site, bone);
            if (!where.ok) {
                answer.refuse(
                    TextBuilder().literal("pixel_of: refusing: ").literal(where.refusal).literal("; nothing was read"));
                return answer;
            }
            write_pixel_of_data(data, where);
            return answer;
        }));

    //   The one door a script has to a pointer, and the door the window's own pointer events land on: one phase of a
    //   pointer at one pixel of the item, recorded on the item and processed here. A middle drag navigates the camera
    //   this view looks through; the two other buttons take one step of the gizmo's own state machine.
    add_operator(a_call_with_data(
        "viewport_pointer",
        "one phase of a pointer event at one pixel of the viewport widget: a middle drag navigates the camera this view"
        " looks through, and the left or the right button takes one step of the gizmo's own state machine",
        {
            {"phase", true, "which phase of the pointer this is", phase_values(","), operators::ParamType::Text},
            {"x", true, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", true, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"button", false, "which button this event is about (a move with no button held carries none)",
             pointer_button_values(","), operators::ParamType::Text},
            {"held", false, "true = that button stays down during a move", "true,false", operators::ParamType::Switch},
            {"ctrl", false, "true = the control key is held with this event", "true,false",
             operators::ParamType::Switch},
            {"shift", false, "true = the shift key is held with this event", "true,false",
             operators::ParamType::Switch},
            {"alt", false, "true = the alt key is held with this event", "true,false", operators::ParamType::Switch},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_viewport_pointer_data(data, PointerEvent{}, 0);
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &history) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            MainWindow *window = window_or_nothing("viewport_pointer", answer);
            Viewport *widget = window != nullptr ? window->viewport() : nullptr;
            if (widget == nullptr) {
                answer.refuse("viewport_pointer: this window has no viewport widget, so a pointer stands nowhere;"
                              " nothing was done");
                return answer;
            }
            const std::string_view spelled_phase{operators::param_text(params, "phase")};
            ViewPointerPhase phase = ViewPointerPhase::Press;
            if (!a_phase_this_call_takes(spelled_phase, &phase)) {
                answer.refuse(TextBuilder()
                                  .literal("viewport_pointer: refusing: '")
                                  .literal(spelled_phase)
                                  .literal("' is not a phase of a pointer (")
                                  .literal(phase_values(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            const std::string_view spelled_button{operators::param_text(params, "button")};
            ViewPointerButton button = ViewPointerButton::Left;
            if (!spelled_button.empty() && !view_pointer_button_from(spelled_button, &button)) {
                answer.refuse(TextBuilder()
                                  .literal("viewport_pointer: refusing: '")
                                  .literal(spelled_button)
                                  .literal("' is not a button of a mouse (")
                                  .literal(pointer_button_values(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            //   A press or a release names the button it carries; a move carries none unless that button is still down,
            //   and a press that names none is the left one.
            const bool held = operators::param_switch(params, "held");
            PointerEvent event;
            event.phase = phase;
            if (!spelled_button.empty())
                event.button = button;
            if (phase == ViewPointerPhase::Move && !held)
                event.button.reset();
            if (!event.button && phase != ViewPointerPhase::Move)
                event.button = ViewPointerButton::Left;
            event.x = operators::param_number(params, "x");
            event.y = operators::param_number(params, "y");
            event.ctrl = operators::param_switch(params, "ctrl");
            event.shift = operators::param_switch(params, "shift");
            widget->note_pointer(event);
            if (event.button == ViewPointerButton::Middle) {
                const session::GizmoGesture gesture = view.gesture();
                if (phase == ViewPointerPhase::Move && !gesture.pointer_held) {
                    write_viewport_pointer_data(data, widget->last_pointer(), widget->pointer_events());
                    return answer;
                }
                int height = 0;
                if (phase == ViewPointerPhase::Move && event.shift) {
                    std::string no_canvas;
                    const ViewportSite canvas = canvas_of_window(&no_canvas);
                    if (!canvas.known()) {
                        answer.refuse(TextBuilder()
                                          .literal("viewport_pointer: refusing: a pan is measured in pixels and ")
                                          .literal(no_canvas)
                                          .literal("; nothing was done"));
                        return answer;
                    }
                    height = canvas.height;
                }
                const float dx = static_cast<float>(event.x) - gesture.pointer_x;
                const float dy = static_cast<float>(event.y) - gesture.pointer_y;
                //   The anchor the drag stands on lives in the view's gesture cell: a press records it and moves
                //   nothing by itself, a move is the step away from it and advances it, a release lets it go.
                session::GizmoGesture dragged = gesture;
                dragged.pointer_held = phase == ViewPointerPhase::Press || (phase == ViewPointerPhase::Move && held);
                dragged.pointer_x = static_cast<float>(event.x);
                dragged.pointer_y = static_cast<float>(event.y);
                session::View landed = session::write_gesture(view, dragged);
                if (phase == ViewPointerPhase::Move)
                    camera_navigated(edit, &landed, event.shift, dx, dy, height);
                answer.view() = landed;
                write_viewport_pointer_data(data, widget->last_pointer(), widget->pointer_events());
                return answer;
            }
            if (event.button != ViewPointerButton::Left && event.button != ViewPointerButton::Right &&
                !(phase == ViewPointerPhase::Move && held)) {
                write_viewport_pointer_data(data, widget->last_pointer(), widget->pointer_events());
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = canvas_of_window(&no_canvas);
            if (!site.known()) {
                answer.refuse(TextBuilder()
                                  .literal("viewport_pointer: refusing: ")
                                  .literal(no_canvas)
                                  .literal(", so a pointer stands nowhere; nothing was done"));
                return answer;
            }
            operators::GestureAt at;
            at.px = static_cast<float>(event.x);
            at.py = static_cast<float>(event.y);
            at.site = site;
            at.mode = event.ctrl ? values::SelectMode::Add : values::SelectMode::Replace;
            const operators::GizmoMachine &machine = operators::gizmo_machine();
            operators::GestureStep step;
            if (phase == ViewPointerPhase::Press && view.gesture().modal_dragging) {
                //   The drag a g or r key runs is not picked by a press: the left button ends it where the pose stands
                //   (the keys are the only writer) and the right one drops it. Neither picks a bone nor grabs a handle.
                step = event.button == ViewPointerButton::Right ? machine.gesture_is_cancelled(edit, view, history)
                                                                : machine.gesture_ends(at, edit, view, history);
            } else if (phase == ViewPointerPhase::Press) {
                //   A press is the one a mouse makes: a gizmo handle under the pointer is grabbed first, and a press
                //   that hits no handle picks. It never arms a drag of its own: the drag of the gizmo is the one a key
                //   began, and its progress comes from moves, not from a held button.
                operators::GestureBegin begin;
                begin.at = at;
                begin.grab_mode = view.gesture().grab_mode;
                begin.grab_spec = view.gesture().grab_spec;
                begin.drag_spec = view.gesture().drag_spec;
                begin.grab_armed = !view.selection().empty() && [&machine, &at, &edit, &view] {
                    const values::GizmoHandleHit hit = machine.handle_under_pointer(at, edit, view);
                    return hit.ok && hit.hit;
                }();
                begin.drag_armed = false;
                step = machine.gesture_begins(begin, edit, view, history);
            } else if (phase == ViewPointerPhase::Move) {
                step = machine.gesture_moves(at, edit, view, history);
            } else {
                step = machine.gesture_ends(at, edit, view, history);
            }
            answer.view() = step.view;
            if (!step.ok && !step.problem.empty()) {
                answer.refuse(TextBuilder().literal("viewport_pointer: ").literal(step.problem));
                return answer;
            }
            write_viewport_pointer_data(data, widget->last_pointer(), widget->pointer_events());
            return answer;
        }));

    add_operator(a_call_with_data(
        "viewport_key",
        "type one key into the viewport and answer the view it left: g and r open a drag, x, y and z lock the axis"
        " of the drag that runs, escape lets it go, space plays, and return belongs to the key pose",
        {
            {"key", true, "which key to type (the values cell lists the eight)", viewport_key_values_text(","),
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_drag_key_data(data, std::string(), std::string(), false);
            write_cancel_key_data(data);
            write_play_key_data(data, false);
            write_axis_key_data(data, std::string(), false, false, false);
            write_axis_key_data(data, std::string(), true, false, false);
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &history) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            const std::string key{operators::param_text(params, "key")};
            ViewportKey pressed = ViewportKey::Translate;
            if (!a_viewport_key(key, &pressed)) {
                answer.refuse(TextBuilder()
                                  .literal("viewport_key: refusing: '")
                                  .literal(key)
                                  .literal("' is not a key of this viewport (")
                                  .literal(viewport_key_values_text(", "))
                                  .literal("); nothing was done"));
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = canvas_of_window(&no_canvas);
            const operators::GizmoMachine &machine = operators::gizmo_machine();
            if (pressed == ViewportKey::Translate || pressed == ViewportKey::Rotate) {
                if (!site.known()) {
                    answer.refuse(TextBuilder()
                                      .literal("viewport_key: refusing: ")
                                      .literal(no_canvas)
                                      .literal(", so a keyboard drag stands nowhere; nothing was done"));
                    return answer;
                }
                if (view.selection().main_bone() < 0 && view.selection().main_morph().empty() &&
                    view.selection().controller.empty() && !view.selection().on_scene_camera) {
                    answer.refuse(TextBuilder()
                                      .literal("viewport_key: refusing: nothing is selected, so the '")
                                      .literal(key)
                                      .literal("' drag has no subject; nothing was done"));
                    return answer;
                }
                //   G and R are the two free drags: the subject follows the pointer in the view plane, and the
                //   handle is what says which of the two a drag is (a rotate handle is the only thing that turns it
                //   into a rotation). The drag stands on the pixel the pointer is at, never on the corner of the
                //   canvas: the ray it starts from is the one every later move is measured against.
                operators::ModalDrag drag;
                drag.spec.space = values::GizmoSpace::World;
                drag.spec.constraint = values::GizmoConstraint::View;
                drag.spec.handle = pressed == ViewportKey::Translate ? values::GizmoHandle::TranslateXY
                                                                     : values::GizmoHandle::RotateView;
                drag.site = site;
                const MainWindow *window = window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                //   A second g or r is the other drag, not a second one on top of the first: the begin takes the
                //   running drag back to the state it started on, so the state the last left press left is kept.
                const operators::GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, view, history);
                answer.view() = step.view;
                write_drag_key_data(data, key, pressed == ViewportKey::Translate ? "translate" : "rotate", step.ok);
                return answer;
            }
            if (pressed == ViewportKey::Cancel) {
                const operators::GestureStep step = machine.gesture_is_cancelled(edit, view, history);
                answer.view() = step.view;
                write_cancel_key_data(data);
                return answer;
            }
            if (pressed == ViewportKey::Play) {
                answer.view() = session::write_playback(view, !view.playing());
                write_play_key_data(data, !view.playing());
                return answer;
            }
            if (pressed == ViewportKey::AxisX || pressed == ViewportKey::AxisY || pressed == ViewportKey::AxisZ) {
                //   A letter locks the axis of the drag a g or r key runs: the drag goes back to the state it started
                //   on and opens again on the same pointer pixel around that one axis. With no such drag there is
                //   nothing to lock, so nothing is done. A bone that turns only around its own fixed axis is no subject
                //   of a locked turn, so that press leaves the drag exactly as it stands.
                const session::GizmoGesture &gesture = view.gesture();
                const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
                const bool locks = gesture.modal_dragging && site.known() &&
                                   !(rotates && selection_turns_around_a_fixed_axis(edit, view));
                if (!locks) {
                    write_axis_key_data(data, key, false, rotates, true);
                    return answer;
                }
                operators::ModalDrag drag;
                drag.spec.space = values::GizmoSpace::World;
                drag.spec.constraint = values::GizmoConstraint::Axis;
                drag.spec.handle = handle_along_axis(viewport_key_name(pressed)[0], rotates);
                drag.site = site;
                const MainWindow *window = window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                const operators::GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, view, history);
                answer.view() = step.view;
                write_axis_key_data(data, key, true, rotates, step.ok);
                return answer;
            }
            if (pressed == ViewportKey::HandOver) {
                answer.refuse("viewport_key: refusing: the candidate pose is written by the key pose"
                              " call (keypose), not by this key: Return hands the key over and"
                              " writes nothing here; nothing was done");
                return answer;
            }
            return answer;
        }));

    //   The clock's one call: it assembles the batch of bytes this frame stands on and hands it to the item that draws.
    //   The pair comes from that item - the canvas a run named for its file, and otherwise the pair the item draws at -
    //   because a batch is laid out for a pair of pixels and 0x0 is not an aspect.
    add_operator(a_visible_call_with_data(
        "beat_viewport", {},
        "hand the viewport one beat: assemble the batch of bytes this frame stands on and let the picture catch up",
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_beat_data(data, BeatFacts{});
        },
        [](const Params &, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            const session::View stepped = operators::playback_beat(edit, view);
            const std::string walked = !view.playing() ? "idle" : (stepped.playing() ? "walked" : "stopped");
            answer.view() = stepped;
            MainWindow *window = window_of_this_run();
            Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
            if (viewport == nullptr) {
                answer.refuse("beat_viewport: refusing: this window has no viewport widget, so the batch of this"
                              " beat has nowhere to be drawn; nothing was drawn");
                return answer;
            }
            const QSize pixels = viewport->canvas();
            ViewportSite site;
            site.width = pixels.width();
            site.height = pixels.height();
            if (!site.known()) {
                answer.refuse(
                    TextBuilder()
                        .literal("beat_viewport: refusing: this window's viewport carries no pixel pair yet (")
                        .integer(site.width)
                        .literal("x")
                        .integer(site.height)
                        .literal("), and a batch is assembled for a pair of pixels; nothing was drawn"));
                return answer;
            }
            //   A stop still runs the world: the real-time preview carries its world one frame on every beat, and the
            //   playback is the only beat that moves the cursor instead.
            operators::WorldBeat advanced;
            if (!stepped.playing()) {
                const values::PhaseTimer advancing(values::Phase::RealTimeWorldAdvance);
                advanced = operators::world_advances_one_beat(edit, stepped);
            }
            //   The gate: the key is every input this beat's assembly reads - the edit data the picture stands on, the
            //   view's own picture projection, the canvas the batch is laid out for, and how far the world has moved: a
            //   world that took a step hands over a picture the item does not hold, even when every cell of the view
            //   stands still.
            const long long world_moves = operators::world_account().moves;
            const std::string batch = TextBuilder()
                                          .literal(edit.identity().hex())
                                          .literal("/")
                                          .literal(stepped.picture_key().hex())
                                          .literal("/")
                                          .integer(world_moves)
                                          .take();
            const bool nothing_to_assemble = viewport->holds_batch(batch, site);
            if (nothing_to_assemble) {
                values::phase_note_us(values::Phase::ViewportBeatSkipped, 0.0);
            } else {
                session::SessionSceneRequest request;
                request.width = site.width;
                request.height = site.height;
                request.overlay = stepped.overlay();
                //   The overlay belongs to the model the selection stands on, and the selection names it by its
                //   identity while assembly wants its position: the one door that turns the one into the other.
                const std::size_t selected = operators::index_of_model(edit, stepped.selection().model_identity);
                request.selected_model = selected < edit.models() ? selected : 0;
                stepped.selection().bones.for_each(
                    [&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
                request.selected_controller = stepped.selection().controller;
                request.main_bone = stepped.selection().main_bone();
                request.camera_selected = stepped.selection().on_scene_camera;
                const session::ViewportScene scene = session::assemble_viewport_scene(request, edit, stepped);
                if (!scene.ok) {
                    answer.refuse(TextBuilder()
                                      .literal("beat_viewport: refusing: this beat's batch was not assembled: ")
                                      .literal(scene.error));
                    return answer;
                }
                std::vector<operators::HandleWire> wires;
                if (stepped.display().gizmo) {
                    wires = operators::handle_wires(
                        operators::handles_of(edit, stepped, static_cast<FrameIndex>(scene.frame), site));
                }
                viewport->take_batch(scene, stepped.display(), wires, batch, site);
            }
            BeatFacts facts;
            facts.beat = walked;
            facts.playing = stepped.playing();
            facts.world_advanced = advanced.advanced;
            facts.world_carried = advanced.carried;
            facts.world_moves = world_moves;
            facts.assembled = !nothing_to_assemble;
            facts.frame = viewport->last_frame();
            facts.pixels = TextBuilder().integer(site.width).literal("x").integer(site.height).take();
            facts.picture = viewport->last_picture();
            facts.drawn = viewport->report().ok;
            facts.draws = viewport->report().frames;
            write_beat_data(data, facts);
            return answer;
        }));
}

}
}
