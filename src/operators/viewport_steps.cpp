#include "operators/viewport_steps.h"

#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/gizmo_machine.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/picture.h"
#include "operators/reading_text.h"
#include "operators/registry.h"
#include "operators/rig_family.h"
#include "operators/scene_camera.h"
#include "operators/text_lists.h"
#include "operators/values.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::View;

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
bool selection_turns_around_a_fixed_axis(const EditData &edit, const View &view) {
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    const int selected = view.selection().main_bone();
    if (asset == nullptr || selected < 0 || static_cast<std::size_t>(selected) >= asset->skeleton.bones.size())
        return false;
    return asset->skeleton.bones[static_cast<std::size_t>(selected)].has_fixed_axis;
}

//   One navigation of the camera this view looks through. Free, that is the editor camera: the step is immediate and
//   the camera becomes the one the picture is drawn through. Attached, that is the scene camera: the step is held as
//   that camera's candidate framing, which camera_set_key lands as this frame's key.
void camera_navigated(const EditData &edit, View *view, bool pan, float dx, float dy, int height) {
    if (view->attached()) {
        const FrameIndex frame = frame_this_session_stands_on(edit, *view);
        CameraParameters camera = scene_camera_at(edit, *view, frame).camera;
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
    const FrameIndex frame = frame_this_session_stands_on(edit, *view);
    EditorCamera camera = view->editor_camera().active ? view->editor_camera()
                                                       : editor_camera_from(scene_camera_at(edit, *view, frame).camera);
    if (pan)
        (void)editor_camera_pan(&camera, dx, dy, height);
    else
        (void)editor_camera_orbit(&camera, dx, dy);
    *view = session::write_editor_camera(*view, camera);
}

//   The phases this call takes: a wheel turns the view through the call that owns it, so it is not one of them.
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
    write_joined(values, names, separator);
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

//   The buttons a pointer call may name, in the spelling a declaration lists them.
std::string button_values(std::string_view separator) {
    TextBuilder values;
    write_joined(values, kViewPointerButtonNames, std::size(kViewPointerButtonNames), separator);
    return values.take();
}

//   What one beat of the viewport walked, whether the world moved, and what the batch it handed over holds. The
//   widget's own counters are not in here: a beat reports the session, and the item that draws reports itself.
struct BeatFacts {
    std::string beat;
    bool playing = false;
    bool world_advanced = false;
    bool world_carried = false;
    long long world_moves = 0;
    bool assembled = false;
    long long frame = 0;
    std::string pixels;
    std::string batch_key;
};

void write_beat_data(OperatorData data, const BeatFacts &facts) {
    data.key("beat").text(facts.beat);
    data.key("playing").truth(facts.playing);
    data.key("world_advanced").truth(facts.world_advanced);
    data.key("world_carried").truth(facts.world_carried);
    data.key("world_moves").integer(facts.world_moves);
    data.key("assembled").truth(facts.assembled);
    data.key("frame").integer(facts.frame);
    data.key("pixels").text(facts.pixels);
    data.key("batch_key").text(facts.batch_key);
}

//   What one pointer step left: the phase it was, whether it navigated the camera instead of stepping the gizmo, and
//   the cells of the step the machine answered.
void write_pointer_step_data(OperatorData data, const std::string &phase, bool camera, const GestureStep &step) {
    data.key("phase").text(phase);
    data.key("camera").truth(camera);
    data.key("store_hit").truth(step.store_hit);
    data.key("moved_bones").integer(static_cast<long long>(step.moved_bones));
    data.key("axis").text(step.axis_name);
    data.key("amount").number(step.amount);
    data.key("snapped").truth(step.snapped);
    data.key("controller").text(step.controller);
    data.key("moved_camera").truth(camera || step.moved_camera);
}

//   A g or r press: the drag it opened and whether the machine took it.
void write_drag_key_data(OperatorData data, const std::string &key, const std::string &gesture, bool ok) {
    data.key("key").text(key);
    data.key("gesture").text(gesture);
    data.key("ok").truth(ok);
}

//   The escape key: the candidate the drag held is dropped.
void write_cancel_key_data(OperatorData data) {
    data.key("key").text("escape");
    data.key("cancelled").truth(true);
    data.key("candidate").truth(false);
}

//   The space key: the playback is the other way round from what it was.
void write_play_key_data(OperatorData data, bool playing) {
    data.key("key").text("space");
    data.key("playing").truth(playing);
}

//   A letter that locks the axis of the drag that runs, or one that had no drag to lock.
void write_axis_key_data(OperatorData data, const std::string &key, bool locked, bool rotates, bool ok) {
    data.key("key").text(key);
    data.key("locked").truth(locked);
    if (!locked)
        return;
    data.key("gesture").text(rotates ? "rotate" : "translate");
    data.key("axis").text(key);
    data.key("ok").truth(ok);
}

//   The key every input of one beat's assembly is spelled into: the edit data the picture stands on, the view's own
//   picture projection, how far the world has moved, and the canvas the batch is laid out for. A world that took a step
//   hands over a picture the caller does not hold even when every cell of the view stands still.
std::string batch_key_of(const EditData &edit, const View &view, long long world_moves, const ViewportSite &site) {
    return TextBuilder()
        .literal(edit.identity().hex())
        .literal("/")
        .literal(view.picture_key().hex())
        .literal("/")
        .integer(world_moves)
        .literal("/")
        .integer(site.width)
        .literal("x")
        .integer(site.height)
        .take();
}

//   The batch this beat leaves for the front end that draws it, spelled from the view the beat walked.
BeatBatchSlot a_batch_of(const EditData &edit, const View &stepped, const ViewportSite &site, const std::string &key) {
    session::SessionSceneRequest request;
    request.width = site.width;
    request.height = site.height;
    request.overlay = stepped.overlay();
    //   The overlay belongs to the model the selection stands on, and the selection names it by its identity while
    //   assembly wants its position: the one door that turns the one into the other.
    const std::size_t selected = index_of_model(edit, stepped.selection().model_identity);
    request.selected_model = selected < edit.models() ? selected : 0;
    stepped.selection().bones.for_each([&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
    request.selected_controller = stepped.selection().controller;
    request.main_bone = stepped.selection().main_bone();
    request.camera_selected = stepped.selection().on_scene_camera;
    BeatBatchSlot batch;
    batch.scene = session::assemble_viewport_scene(request, edit, stepped);
    if (!batch.scene.ok)
        return batch;
    batch.holds = true;
    batch.key = key;
    batch.site = site;
    batch.display = stepped.display();
    if (stepped.display().gizmo)
        batch.handles = handle_wires(handles_of(edit, stepped, static_cast<FrameIndex>(batch.scene.frame), site));
    return batch;
}

//   The one beat: the playback walks one frame, a stopped view carries the real-time world one frame on, and the batch
//   this frame stands on is assembled for the canvas the call names - unless the caller's own picture already holds it.
AnswerWith<View> beat_this_call_walks(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                      const session::EditStack &) {
    AnswerWith<View> answer;
    answer.view() = view;
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "beat", &no_canvas);
    if (!site.known()) {
        answer.refuse(no_canvas);
        return answer;
    }
    const View stepped = playback_beat(edit, view);
    const std::string walked = !view.playing() ? "idle" : (stepped.playing() ? "walked" : "stopped");
    answer.view() = stepped;
    //   A stop still runs the world: the real-time preview carries its world one frame on every beat, and the playback
    //   is the only beat that moves the cursor instead.
    WorldBeat advanced;
    if (!stepped.playing()) {
        const values::PhaseTimer advancing(values::Phase::RealTimeWorldAdvance);
        advanced = world_advances_one_beat(edit, stepped);
    }
    const long long world_moves = world_account().moves;
    const std::string batch_key = batch_key_of(edit, stepped, world_moves, site);
    const std::string held{param_text(params, "held")};
    const bool nothing_to_assemble = !held.empty() && held == batch_key;
    if (nothing_to_assemble) {
        values::phase_note_us(values::Phase::ViewportBeatSkipped, 0.0);
    } else {
        BeatBatchSlot batch = a_batch_of(edit, stepped, site, batch_key);
        if (!batch.holds) {
            answer.refuse(TextBuilder()
                              .literal("beat: refusing: this beat's batch was not assembled: ")
                              .literal(batch.scene.error)
                              .take());
            return answer;
        }
        derived_store().beat_batch = std::move(batch);
    }
    BeatFacts facts;
    facts.beat = walked;
    facts.playing = stepped.playing();
    facts.world_advanced = advanced.advanced;
    facts.world_carried = advanced.carried;
    facts.world_moves = world_moves;
    facts.assembled = !nothing_to_assemble;
    facts.frame = static_cast<long long>(frame_this_session_stands_on(edit, stepped));
    facts.pixels = TextBuilder().integer(site.width).literal("x").integer(site.height).take();
    facts.batch_key = batch_key;
    write_beat_data(data, facts);
    return answer;
}

//   One phase of a pointer at one pixel of the canvas the call names: a middle drag navigates the camera this view
//   looks through, and the left or the right button takes one step of the gizmo's own state machine.
AnswerWith<View> pointer_this_call_steps(const Params &params, OperatorData data, const EditData &edit,
                                         const View &view, const session::EditStack &history) {
    AnswerWith<View> answer;
    answer.view() = view;
    const std::string_view spelled_phase{param_text(params, "phase")};
    ViewPointerPhase phase = ViewPointerPhase::Press;
    if (!a_phase_this_call_takes(spelled_phase, &phase)) {
        answer.refuse(TextBuilder()
                          .literal("_pointer_step: refusing: '")
                          .literal(spelled_phase)
                          .literal("' is not a phase of a pointer (")
                          .literal(phase_values(", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    const std::string_view spelled_button{param_text(params, "button")};
    ViewPointerButton button = ViewPointerButton::Left;
    if (!spelled_button.empty() && !view_pointer_button_from(spelled_button, &button)) {
        answer.refuse(TextBuilder()
                          .literal("_pointer_step: refusing: '")
                          .literal(spelled_button)
                          .literal("' is not a button of a mouse (")
                          .literal(button_values(", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    std::string no_canvas;
    const ViewportSite site = canvas_a_call_names(params, "_pointer_step", &no_canvas);
    if (!site.known()) {
        answer.refuse(no_canvas);
        return answer;
    }
    //   A press or a release names the button it carries; a move carries none unless that button is still down, and a
    //   press that names none is the left one.
    const bool held = param_switch(params, "held");
    const double x = param_number(params, "x");
    const double y = param_number(params, "y");
    const bool shift = param_switch(params, "shift");
    std::optional<ViewPointerButton> carried;
    if (!spelled_button.empty())
        carried = button;
    if (phase == ViewPointerPhase::Move && !held)
        carried.reset();
    if (!carried && phase != ViewPointerPhase::Move)
        carried = ViewPointerButton::Left;
    const std::string phase_name{view_pointer_phase_name(phase)};
    if (carried == ViewPointerButton::Middle) {
        const session::GizmoGesture gesture = view.gesture();
        if (phase == ViewPointerPhase::Move && !gesture.pointer_held) {
            write_pointer_step_data(data, phase_name, true, GestureStep{});
            return answer;
        }
        const float dx = static_cast<float>(x) - gesture.pointer_x;
        const float dy = static_cast<float>(y) - gesture.pointer_y;
        //   The anchor the drag stands on lives in the view's gesture cell: a press records it and moves nothing by
        //   itself, a move is the step away from it and advances it, a release lets it go.
        session::GizmoGesture dragged = gesture;
        dragged.pointer_held = phase == ViewPointerPhase::Press || (phase == ViewPointerPhase::Move && held);
        dragged.pointer_x = static_cast<float>(x);
        dragged.pointer_y = static_cast<float>(y);
        View landed = session::write_gesture(view, dragged);
        if (phase == ViewPointerPhase::Move)
            camera_navigated(edit, &landed, shift, dx, dy, site.height);
        answer.view() = landed;
        write_pointer_step_data(data, phase_name, true, GestureStep{});
        return answer;
    }
    if (carried != ViewPointerButton::Left && carried != ViewPointerButton::Right &&
        !(phase == ViewPointerPhase::Move && held)) {
        write_pointer_step_data(data, phase_name, false, GestureStep{});
        return answer;
    }
    GestureAt at;
    at.px = static_cast<float>(x);
    at.py = static_cast<float>(y);
    at.site = site;
    at.mode = param_switch(params, "ctrl") ? values::SelectMode::Add : values::SelectMode::Replace;
    const GizmoMachine &machine = gizmo_machine();
    GestureStep step;
    if (phase == ViewPointerPhase::Press && view.gesture().modal_dragging) {
        //   The drag a g or r key runs is not picked by a press: the left button ends it where the pose stands (the keys
        //   are the only writer) and the right one drops it. Neither picks a bone nor grabs a handle.
        step = carried == ViewPointerButton::Right ? machine.gesture_is_cancelled(edit, view, history)
                                                   : machine.gesture_ends(at, edit, view, history);
    } else if (phase == ViewPointerPhase::Press) {
        //   A press is the one a mouse makes: a gizmo handle under the pointer is grabbed first, and a press that hits
        //   no handle picks. It never arms a drag of its own: the drag of the gizmo is the one a key began, and its
        //   progress comes from moves, not from a held button.
        GestureBegin begin;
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
        answer.refuse(TextBuilder().literal("_pointer_step: ").literal(step.problem));
        return answer;
    }
    write_pointer_step_data(data, phase_name, false, step);
    return answer;
}

//   The pixel and the canvas a drag-opening key stands on, or the sentence a call that leaves one of them out is refused
//   with: a g or r drag begins at the pixel the pointer stood at, and a letter locks the drag that runs around that same
//   pixel, so a call that gives neither places the drag nowhere.
std::string a_drag_stands_on_a_pixel_of_a_canvas(const Params &params, const std::string &key, ViewportSite *site) {
    std::string no_canvas;
    *site = canvas_a_call_names(params, "_drag_key", &no_canvas);
    const bool pixel = param_named(params, "x") && param_named(params, "y");
    if (site->known() && pixel)
        return std::string();
    TextBuilder why;
    why.literal("_drag_key: refusing: the '")
        .literal(key)
        .literal("' drag stands on a pointer pixel of a canvas, and this call gives ");
    if (!pixel && !site->known())
        why.literal("no pixel (--x and --y) and no canvas (--width and --height)");
    else if (!pixel)
        why.literal("no pixel (--x and --y)");
    else
        why.literal("no canvas (--width and --height, a pair both greater than 0)");
    why.literal("; nothing was done");
    return why.take();
}

//   One key of the viewport's own key set: g and r open a drag on the pixel the pointer last stood at, x, y and z lock
//   the axis of the drag that runs, escape lets it go, space plays, and return is refused here because the key pose call
//   writes a candidate and this one never has.
AnswerWith<EditData, View> drag_key_this_call_types(const Params &params, OperatorData data, const EditData &edit,
                                                    const View &view, const session::EditStack &history) {
    AnswerWith<EditData, View> answer;
    answer.edit() = edit;
    answer.view() = view;
    const std::string key{param_text(params, "key")};
    ViewportKey pressed = ViewportKey::Translate;
    if (!a_viewport_key(key, &pressed)) {
        answer.refuse(TextBuilder()
                          .literal("_drag_key: refusing: '")
                          .literal(key)
                          .literal("' is not a key of this viewport (")
                          .literal(viewport_key_values_text(", "))
                          .literal("); nothing was done")
                          .take());
        return answer;
    }
    const GizmoMachine &machine = gizmo_machine();
    if (pressed == ViewportKey::Translate || pressed == ViewportKey::Rotate) {
        ViewportSite site;
        const std::string refusal = a_drag_stands_on_a_pixel_of_a_canvas(params, key, &site);
        if (!refusal.empty()) {
            answer.refuse(refusal);
            return answer;
        }
        if (view.selection().main_bone() < 0 && view.selection().main_morph().empty() &&
            view.selection().controller.empty() && !view.selection().on_scene_camera) {
            answer.refuse(TextBuilder()
                              .literal("_drag_key: refusing: nothing is selected, so the '")
                              .literal(key)
                              .literal("' drag has no subject; nothing was done")
                              .take());
            return answer;
        }
        //   G and R are the two free drags: the subject follows the pointer in the view plane, and the handle is what
        //   says which of the two a drag is (a rotate handle is the only thing that turns it into a rotation). The drag
        //   stands on the pixel the pointer is at, never on the corner of the canvas: the ray it starts from is the one
        //   every later move is measured against.
        ModalDrag drag;
        drag.spec.space = values::GizmoSpace::World;
        drag.spec.constraint = values::GizmoConstraint::View;
        drag.spec.handle =
            pressed == ViewportKey::Translate ? values::GizmoHandle::TranslateXY : values::GizmoHandle::RotateView;
        drag.site = site;
        drag.px = static_cast<float>(param_number(params, "x"));
        drag.py = static_cast<float>(param_number(params, "y"));
        //   A second g or r is the other drag, not a second one on top of the first: the begin takes the running drag
        //   back to the state it started on, so the state the last left press left is kept.
        const GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, view, history);
        answer.view() = step.view;
        write_drag_key_data(data, key, pressed == ViewportKey::Translate ? "translate" : "rotate", step.ok);
        return answer;
    }
    if (pressed == ViewportKey::Cancel) {
        const GestureStep step = machine.gesture_is_cancelled(edit, view, history);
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
        //   A letter locks the axis of the drag a g or r key runs: the drag goes back to the state it started on and
        //   opens again on the same pointer pixel around that one axis. With no such drag there is nothing to lock, so
        //   nothing is done. A bone that turns only around its own fixed axis is no subject of a locked turn, so that
        //   press leaves the drag exactly as it stands.
        const session::GizmoGesture &gesture = view.gesture();
        const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
        if (!gesture.modal_dragging || (rotates && selection_turns_around_a_fixed_axis(edit, view))) {
            write_axis_key_data(data, key, false, rotates, true);
            return answer;
        }
        ViewportSite site;
        const std::string refusal = a_drag_stands_on_a_pixel_of_a_canvas(params, key, &site);
        if (!refusal.empty()) {
            answer.refuse(refusal);
            return answer;
        }
        ModalDrag drag;
        drag.spec.space = values::GizmoSpace::World;
        drag.spec.constraint = values::GizmoConstraint::Axis;
        drag.spec.handle = handle_along_axis(viewport_key_name(pressed)[0], rotates);
        drag.site = site;
        drag.px = static_cast<float>(param_number(params, "x"));
        drag.py = static_cast<float>(param_number(params, "y"));
        const GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, view, history);
        answer.view() = step.view;
        write_axis_key_data(data, key, true, rotates, step.ok);
        return answer;
    }
    if (pressed == ViewportKey::HandOver) {
        answer.refuse("_drag_key: refusing: the candidate pose is written by the key pose"
                      " call (keypose), not by this key: Return hands the key over and"
                      " writes nothing here; nothing was done");
        return answer;
    }
    return answer;
}

template <class Implementation>
Operator a_viewport_step(const char *name, OperatorVisibility visibility, std::vector<OperatorParam> params,
                         std::string summary, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(std::move(run));
    op.summary = std::move(summary);
    op.params = std::move(params);
    return op;
}

}

BeatBatchSlot take_beat_batch() {
    BeatBatchSlot &held = derived_store().beat_batch;
    BeatBatchSlot batch = std::move(held);
    held = BeatBatchSlot{};
    return batch;
}

void register_viewport_steps_family() {
    Operator beat = a_viewport_step(
        "beat", OperatorVisibility::Visible,
        {
            OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
            OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
            OperatorParam{"held", false,
                          "the batch key the caller's own picture holds: the key this call would compute means that"
                          " picture is already the one this beat stands on, so nothing is assembled and the answer says"
                          " assembled = false",
                          "", ParamType::Text, false},
        },
        "hand the session one beat of the picture: walk the playback one frame, or carry the real-time world one frame"
        " on when the playback stands still, and assemble the batch of bytes this frame stands on for the canvas the"
        " call names. The assembled batch waits in this layer's store for the front end that draws it; a caller that"
        " already holds the batch this beat composes says so with held and nothing is assembled. Its data is the"
        " session's own facts: which way the beat went, whether the world advanced or was carried, how far it has"
        " moved, the frame this session stands on, the canvas, whether a batch was assembled, and the key that names"
        " that batch",
        beat_this_call_walks);
    beat.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        BeatFacts assembled;
        assembled.assembled = true;
        write_beat_data(data, assembled);
        write_beat_data(data, BeatFacts{});
    };
    add_operator(beat);

    Operator pointer = a_viewport_step(
        "_pointer_step", OperatorVisibility::Internal,
        {
            OperatorParam{"phase", true, "which phase of the pointer this is", phase_values(","), ParamType::Text,
                          false},
            OperatorParam{"x", true,
                          "the pixel the pointer is at, horizontal, in the canvas's own logical pixels (origin at the"
                          " top left)",
                          "", ParamType::Number, false},
            OperatorParam{"y", true, "the pixel the pointer is at, vertical, y downwards", "", ParamType::Number,
                          false},
            OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
            OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
            OperatorParam{"button", false, "which button this event is about (a move with no button held carries none)",
                          button_values(","), ParamType::Text, false},
            OperatorParam{"held", false, "true = that button stays down during a move", kSwitchValues,
                          ParamType::Switch, false},
            OperatorParam{"ctrl", false, "true = the control key is held with this event", kSwitchValues,
                          ParamType::Switch, false},
            OperatorParam{"shift", false, "true = the shift key is held with this event", kSwitchValues,
                          ParamType::Switch, false},
            OperatorParam{"alt", false, "true = the alt key is held with this event", kSwitchValues, ParamType::Switch,
                          false},
        },
        "one phase of a pointer event at one pixel of the canvas the call names: a middle drag navigates the camera"
        " this view looks through, and the left or the right button takes one step of the gizmo's own state machine."
        " The pixel and the canvas belong to whoever holds the widget, so both arrive as parameters and this call"
        " reads no widget. Its data is the phase it was, whether it was the camera's step instead of the gizmo's,"
        " and the cells of the step the machine answered",
        pointer_this_call_steps);
    pointer.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_pointer_step_data(data, std::string(), true, GestureStep{});
        write_pointer_step_data(data, std::string(), false, GestureStep{});
    };
    add_operator(pointer);

    Operator drag = a_viewport_step(
        "_drag_key", OperatorVisibility::Internal,
        {
            OperatorParam{"key", true, "which key to type (the values cell lists the eight)",
                          viewport_key_values_text(","), ParamType::Text, false},
            OperatorParam{"x", false,
                          "the pixel the pointer last stood at, horizontal, or left out for a key that stands on none:"
                          " space, escape and return need no pixel, and g, r, x, y and z are refused by name without"
                          " one",
                          "", ParamType::Number, false},
            OperatorParam{"y", false, "the pixel the pointer last stood at, vertical, beside --x", "",
                          ParamType::Number, false},
            OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
            OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
        },
        "type one key into the viewport and answer the view it left: g and r open a drag on the pixel the pointer last"
        " stood at, x, y and z lock the axis of the drag that runs, escape lets it go, space plays, and return belongs"
        " to the key pose. The pointer pixel and the canvas arrive as parameters, so this call reads no widget, and the"
        " keys that stand on no pixel name neither: a call that opens or locks a drag without them is refused by name",
        drag_key_this_call_types);
    drag.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_drag_key_data(data, std::string(), std::string(), false);
        write_cancel_key_data(data);
        write_play_key_data(data, false);
        write_axis_key_data(data, std::string(), false, false, false);
        write_axis_key_data(data, std::string(), true, false, false);
    };
    add_operator(drag);
}

}
}
