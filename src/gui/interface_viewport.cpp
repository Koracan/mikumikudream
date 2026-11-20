#include "gui/interface_support.h"

#include "gui/language.h"
#include "gui/properties_panel.h"
#include "gui/viewport.h"
#include "gui/window.h"

#include "session/selection.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/view_orbit.h"
#include "operators/scene_camera.h"
#include "operators/values.h"
#include "operators/gizmo_machine.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/derived_store.h"
#include "operators/picture.h"
#include "operators/rig_family.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "session/phase_ledger.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QString>
#include <QtGui/QImage>
#include <QtGui/QMouseEvent>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <algorithm>
#include <cmath>
#include <string>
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

double a_number_of(const std::string &text, double fallback) {
    if (text.empty())
        return fallback;
    return std::strtod(text.c_str(), nullptr);
}

//   The three handles of each drag, one per letter: the axis a key locks a drag to is the handle of that drag that
//   stands on it.
values::GizmoHandle handle_along_the_axis(char axis, bool rotate) {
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

bool a_component_of_the_pose(const std::string &component, int *axis, bool *rotation) {
    static const std::pair<const char *, int> kTheCells[] = {
        {"px", 0}, {"py", 1}, {"pz", 2}, {"rx", 0}, {"ry", 1}, {"rz", 2}, {"rw", 3},
    };
    for (const auto &one : kTheCells) {
        if (component != one.first)
            continue;
        *axis = one.second;
        *rotation = one.first[0] == 'r';
        return true;
    }
    return false;
}

//   One navigation of the camera this view looks through, written as the cells it left. Free, that is the editor
//   camera: the step is immediate and the camera becomes the one the picture is drawn through. Attached, that is the
//   scene camera: the step is held as that camera's candidate framing, which camera_set_key lands as this frame's key.
void write_the_scene_navigation_data(OperatorData &data, const std::string &gesture, const CameraParameters &camera) {
    data.key("gesture").text(gesture);
    data.key("camera").text("scene");
    data.key("ok").truth(true);
    data.key("look_at").begin_array();
    data.number(camera.look_at.x);
    data.number(camera.look_at.y);
    data.number(camera.look_at.z);
    data.end_array();
    data.key("angle").begin_array();
    data.number(camera.angle.x);
    data.number(camera.angle.y);
    data.number(camera.angle.z);
    data.end_array();
    data.key("distance").number(camera.distance);
    data.key("candidate").truth(true);
    data.key("landed_by").text("camera_set_key");
}

void write_the_editor_navigation_data(OperatorData &data, const std::string &gesture, const EditorCameraStep &step) {
    data.key("gesture").text(gesture);
    data.key("camera").text("editor");
    data.key("ok").truth(step.ok);
    data.key("active").truth(true);
    data.key("yaw").number(step.yaw_after);
    data.key("pitch").number(step.pitch_after);
    data.key("distance").number(step.distance_after);
}

AnswerWith<session::View> navigation_answered(AnswerWith<session::View> answer, OperatorData data, const EditData &edit,
                                              const session::View &view, EditorCameraGesture gesture, float dx,
                                              float dy, int steps, int height = 0) {
    const std::string which = mmdm::editor_camera_gesture_name(gesture);
    if (view.attached()) {
        const FrameIndex frame = operators::frame_this_session_stands_on(edit, view);
        CameraParameters camera = operators::scene_camera_at(edit, view, frame).camera;
        switch (gesture) {
        case EditorCameraGesture::Orbit:
            camera = values::scene_camera_orbit(camera, dx, dy);
            break;
        case EditorCameraGesture::Pan:
            camera = values::scene_camera_pan(camera, dx, dy, height).camera;
            break;
        case EditorCameraGesture::Zoom:
            camera = values::scene_camera_zoom(camera, steps);
            break;
        }
        GestureOverride candidate = view.candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = camera;
        candidate.put_camera(entry);
        answer.view() = session::write_the_candidate(view, candidate);
        write_the_scene_navigation_data(data, which, camera);
        return answer;
    }
    //   The first gesture seats the editor camera on the framing the picture already had (this frame's scene camera),
    //   so the step is the gesture's own and the eye does not jump.
    const FrameIndex frame = operators::frame_this_session_stands_on(edit, view);
    EditorCamera camera = view.editor_camera().active
                              ? view.editor_camera()
                              : editor_camera_from(operators::scene_camera_at(edit, view, frame).camera);
    EditorCameraStep step;
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        step = editor_camera_orbit(&camera, dx, dy);
        break;
    case EditorCameraGesture::Pan:
        step = editor_camera_pan(&camera, dx, dy, height);
        break;
    case EditorCameraGesture::Zoom:
        step = editor_camera_zoom(&camera, steps);
        break;
    }
    answer.view() = session::write_the_editor_camera(view, camera);
    write_the_editor_navigation_data(data, step.gesture, step);
    return answer;
}

//   A pointer phase that navigated nothing: the phase it was, the button it carried and that the camera did not move.
void write_the_pointer_phase_data(OperatorData &data, const std::string &phase, const std::string &button) {
    data.key("phase").text(phase);
    data.key("button").text(button);
    data.key("moved").truth(false);
}

//   A press or a release: the anchor the drag stands on is the pixel it recorded, and nothing moved by itself.
void write_the_anchor_data(OperatorData &data, const std::string &phase, double x, double y) {
    data.key("phase").text(phase);
    data.key("gesture").text("none");
    data.key("moved").truth(false);
    data.key("anchor").begin_array();
    data.number(x);
    data.number(y);
    data.end_array();
}

//   A move with no navigation drag held: the phase, the gesture it answered with and that nothing moved.
void write_the_idle_move_data(OperatorData &data, const std::string &phase) {
    data.key("phase").text(phase);
    data.key("gesture").text("none");
    data.key("moved").truth(false);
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

void write_the_beat_data(OperatorData &data, const BeatFacts &facts) {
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
    std::string last_phase;
    bool mouse_tracking = false;
    long long cursor = 0;
    std::vector<std::string> notes;
};

void write_the_ledger_data(OperatorData &data, const LedgerFacts &facts) {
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
    data.key("last_phase").text(facts.last_phase);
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

//   The scene camera as the picture drew it: whether it is selected, whether it is drawn, the frame it was laid out on
//   and the pixel its gaze dot stands on.
void write_the_camera_gizmo_data(OperatorData &data, const operators::CameraGizmoReading &gizmo) {
    data.key("camera_gizmo_selected").truth(gizmo.selected);
    data.key("camera_gizmo_drawn").truth(gizmo.drawn);
    data.key("camera_gizmo_frame").integer(gizmo.frame);
    data.key("camera_gizmo_ok").truth(gizmo.ok);
    data.key("camera_gizmo_problem").text(gizmo.problem);
}

//   The pixel one bone stands on: which bone of which model, the frame, the pair of pixels it was laid out on and the
//   world position it was drawn at.
void write_the_pixel_of_data(OperatorData &data, const operators::BonePixel &where) {
    data.key("model").text(where.model_cell);
    data.key("bone").integer(where.bone);
    data.key("bone_name").text(where.bone_name);
    data.key("frame").integer(where.frame);
    data.key("size").text(std::to_string(where.width) + "x" + std::to_string(where.height));
    data.key("pixel_x").number(where.pixel_x);
    data.key("pixel_y").number(where.pixel_y);
    data.key("world").begin_array();
    data.number(where.world.x);
    data.number(where.world.y);
    data.number(where.world.z);
    data.end_array();
}

//   The pointer the viewport widget's own handlers last received, as that widget recorded it.
void write_the_viewport_pointer_data(OperatorData &data, const PointerEvent &pointer, long long pointer_events) {
    data.key("phase").text(pointer.phase);
    data.key("button").text(pointer.button);
    data.key("pointer_x").number(pointer.x);
    data.key("pointer_y").number(pointer.y);
    data.key("pointer_events").integer(pointer_events);
}

//   The step the gizmo's state machine took, and that this call wrote no document.
void write_the_gizmo_mouse_data(OperatorData &data, const std::string &phase, const operators::GestureStep &step) {
    data.key("phase").text(phase);
    data.key("ok").truth(step.ok);
    data.key("moved_bones").integer(static_cast<long long>(step.moved_bones));
    data.key("axis").text(step.axis_name);
    data.key("store_hit").truth(step.store_hit);
    data.key("wrote_the_document").truth(false);
}

//   A g or r press: the drag it opened and whether the machine took it.
void write_the_drag_key_data(OperatorData &data, const std::string &key, const std::string &gesture, bool ok) {
    data.key("key").text(key);
    data.key("gesture").text(gesture);
    data.key("ok").truth(ok);
}

//   The escape key: the candidate the drag held is dropped.
void write_the_cancel_key_data(OperatorData &data) {
    data.key("key").text("escape");
    data.key("cancelled").truth(true);
    data.key("candidate").truth(false);
}

//   The space key: the playback is the other way round from what it was.
void write_the_play_key_data(OperatorData &data, bool playing) {
    data.key("key").text("space");
    data.key("playing").truth(playing);
}

//   A letter that locks the axis of the drag that runs, or one that had no drag to lock.
void write_the_axis_key_data(OperatorData &data, const std::string &key, bool locked, bool rotates, bool ok) {
    data.key("key").text(key);
    data.key("locked").truth(locked);
    if (!locked)
        return;
    data.key("gesture").text(rotates ? "rotate" : "translate");
    data.key("axis").text(key);
    data.key("ok").truth(ok);
}

//   The picture this viewport draws is the part of the window it fills: the target it draws into lives on the thread
//   the scene graph draws on and hands nothing back, so the window's own grab is taken once and cropped to the item.
//   That is the same picture a person sees, and it asks the drawing thread for nothing.
QImage picture_of_the_viewport(const Viewport &viewport) {
    QQuickWindow *the_window = viewport.window();
    if (the_window == nullptr)
        return QImage();
    const QImage shot = the_window->grabWindow();
    if (shot.isNull() || the_window->width() <= 0 || the_window->height() <= 0)
        return QImage();
    const qreal ratio = static_cast<qreal>(shot.width()) / static_cast<qreal>(the_window->width());
    const QPointF corner = viewport.mapToScene(QPointF(0.0, 0.0));
    const QRect rect(static_cast<int>(corner.x() * ratio), static_cast<int>(corner.y() * ratio),
                     static_cast<int>(viewport.width() * ratio), static_cast<int>(viewport.height() * ratio));
    return shot.copy(rect.intersected(shot.rect()));
}

}

void register_the_viewport_calls() {

    //   The window grab carries the item's own pixels, so a run that wants to look at the viewport asks the window for
    //   one grab and keeps the part the item fills.
    add_operator(a_call_with_data(
        "viewport_picture_shot", "write the picture the viewport drew into a PNG and answer its size",
        {
            {"path", true, "where the PNG is written", "", operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_picture_file_data(data, ManifestEntry{"viewport_picture", std::string(), std::string(), 0}, 0, 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("viewport_picture_shot", answer);
            Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
            if (viewport == nullptr) {
                answer.refuse("viewport_picture_shot: this window has no viewport widget; nothing was written");
                return answer;
            }
            const std::string path = operators::param_text(params, "path");
            const QImage picture = picture_of_the_viewport(*viewport);
            const bool written =
                !picture.isNull() && !path.empty() && picture.save(QString::fromStdString(path), "PNG");
            if (!written) {
                answer.refuse("viewport_picture_shot: refusing: the viewport's own framebuffer is not a picture this"
                              " run can write (the path is " +
                              (path.empty() ? std::string("empty") : path) + "); nothing was written");
                return answer;
            }
            ManifestEntry file;
            std::string why;
            if (!make_entry("viewport_picture", path, &file, &why)) {
                answer.refuse("viewport_picture_shot: refusing: the PNG on disk cannot be read back (" + path + ": " +
                              why + "); nothing was read");
                return answer;
            }
            write_the_picture_file_data(data, file, picture.width(), picture.height());
            return answer;
        }));

    add_operator(a_call_with_data(
        "viewport_ledger", "the devices and the batches this run handed to the picture", {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            LedgerFacts facts;
            facts.notes.push_back(std::string());
            write_the_ledger_data(data, facts);
        },
        [](const Params &, OperatorData data, const EditData &, const session::View &view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("viewport_ledger", answer);
            if (window == nullptr)
                return answer;
            const Viewport *viewport = window->viewport();
            if (viewport == nullptr) {
                answer.refuse("viewport_ledger: this window has no viewport widget; nothing was read");
                return answer;
            }
            const PointerEvent &pointer = viewport->last_pointer();
            const Viewport::Report report = viewport->report();
            const Viewport::BeatCost cost = viewport->beat_cost();
            const QQuickWindow *the_window = viewport->window();
            LedgerFacts facts;
            facts.handovers = viewport->handovers();
            facts.pointer_events = viewport->pointer_events();
            facts.beats = window->beats();
            facts.beats_due = window->beats_due();
            facts.beat_lag_ms = window->beat_lag_ms();
            facts.beats_dropped = window->beats_dropped();
            facts.picture = viewport->last_picture();
            facts.frame = viewport->last_frame();
            facts.instances = viewport->last_instances();
            facts.pixels = std::to_string(report.pixels.width()) + "x" + std::to_string(report.pixels.height());
            facts.draws = report.frames;
            facts.drawn = report.ok;
            facts.draw_failure = report.failure;
            facts.marker_segments = static_cast<long long>(report.marker_segments);
            facts.cost_rounds = viewport->beat_rounds();
            facts.round_us = cost.round_us;
            facts.hand_over_us = cost.hand_over_us;
            facts.upload_us = cost.upload_us;
            facts.draw_us = cost.draw_us;
            facts.device_pixel_ratio = the_window != nullptr ? the_window->devicePixelRatio() : 1.0;
            facts.last_phase = pointer.phase;
            facts.mouse_tracking = viewport->acceptHoverEvents();
            facts.cursor = view.cursor();
            facts.notes = report.notes;
            write_the_ledger_data(data, facts);
            return answer;
        }));

    add_operator(a_call_with_data(
        "camera_gizmo",
        "the camera handles this viewport draws: where they stand, what they look like and which one the pointer is over",
        {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_camera_gizmo_data(data, operators::CameraGizmoReading{});
        },
        [](const Params &, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("camera_gizmo", answer);
            if (window == nullptr)
                return answer;
            std::string no_canvas;
            const ViewportSite canvas = canvas_of_the_window(&no_canvas);
            if (!canvas.known()) {
                answer.refuse("camera_gizmo: refusing: " + no_canvas + "; nothing was read");
                return answer;
            }
            const FrameIndex frame = operators::frame_this_session_stands_on(edit, view);
            const operators::HandlesReading handles = operators::handles_of(edit, view, frame, canvas);
            write_the_camera_gizmo_data(data, handles.camera);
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
            write_the_pixel_of_data(data, operators::BonePixel{});
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("pixel_of", answer);
            if (window == nullptr)
                return answer;
            int bone = 0;
            const std::string bad = operators::param_integer(params, "pixel_of", "bone", &bone);
            if (!bad.empty()) {
                answer.refuse(bad + "; nothing was read");
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = canvas_of_the_window(&no_canvas);
            if (!site.known()) {
                answer.refuse("pixel_of: refusing: " + no_canvas + "; nothing was read");
                return answer;
            }
            const operators::BonePixel where = operators::pixel_of_a_bone(edit, view, site, bone);
            if (!where.ok) {
                answer.refuse("pixel_of: refusing: " + where.refusal + "; nothing was read");
                return answer;
            }
            write_the_pixel_of_data(data, where);
            return answer;
        }));

    add_operator(a_call_with_data(
        "view_mouse", "one phase of a pointer event on the viewport: the camera the event leaves behind",
        {
            {"phase", true, "which phase of the pointer this is (the values cell lists the four)",
             "press,move,release,wheel", operators::ParamType::Text},
            {"button", false, "which button is held down (a wheel event carries none of them)", "left,middle,right",
             operators::ParamType::Text},
            {"x", false, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", false, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"steps", false, "how many wheel notches this event is (the wheel phase only; it may be negative)", "",
             operators::ParamType::Integer},
            {"shift", false,
             "on = the shift key is held down with this event (shift + middle pans, plain middle"
             " orbits)",
             "", operators::ParamType::Switch},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_scene_navigation_data(data, std::string(), CameraParameters{});
            write_the_editor_navigation_data(data, std::string(), EditorCameraStep{});
            write_the_pointer_phase_data(data, std::string(), std::string());
            write_the_anchor_data(data, std::string(), 0.0, 0.0);
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            const std::string phase = operators::param_text(params, "phase");
            if (phase != "press" && phase != "move" && phase != "release" && phase != "wheel") {
                answer.refuse("view_mouse: refusing: '" + phase +
                              "' is not a phase of the pointer"
                              " (press, move, release, wheel); nothing"
                              " was done");
                return answer;
            }
            const std::string button = operators::param_text(params, "button");
            const bool shift = operators::param_text(params, "shift") == "on";
            if (phase == "wheel") {
                int steps = 0;
                const std::string bad = operators::param_integer(params, "view_mouse", "steps", &steps);
                if (!bad.empty() || steps == 0) {
                    answer.refuse(bad.empty() ? "view_mouse: refusing: a wheel event of 0 notches moves"
                                                " nothing; nothing was done"
                                              : bad + "; nothing was done");
                    return answer;
                }
                return navigation_answered(answer, data, edit, view, EditorCameraGesture::Zoom, 0.0f, 0.0f, steps);
            }
            if (button != "middle") {
                write_the_pointer_phase_data(data, phase, button);
                return answer;
            }
            //   The anchor the drag stands on lives in the view's gesture cell: a press records it and moves nothing by
            //   itself, a move is the step away from it and advances it, a release clears it. An item's own last
            //   pointer is not that anchor: the same four phases then answer the same way for a script and for a window.
            session::GizmoGesture gesture = view.gesture();
            const float x = static_cast<float>(a_number_of(operators::param_text(params, "x"), 0.0));
            const float y = static_cast<float>(a_number_of(operators::param_text(params, "y"), 0.0));
            if (phase != "move") {
                gesture.pointer_held = phase == "press";
                gesture.pointer_x = x;
                gesture.pointer_y = y;
                answer.view() = session::write_the_gesture(view, gesture);
                write_the_anchor_data(data, phase, x, y);
                return answer;
            }
            if (!gesture.pointer_held) {
                write_the_idle_move_data(data, phase);
                return answer;
            }
            const float dx = x - gesture.pointer_x;
            const float dy = y - gesture.pointer_y;
            int height = 0;
            if (shift) {
                std::string no_canvas;
                const ViewportSite canvas = canvas_of_the_window(&no_canvas);
                if (!canvas.known()) {
                    answer.refuse("view_mouse: refusing: a pan is measured in pixels and " + no_canvas +
                                  "; nothing was done");
                    return answer;
                }
                height = canvas.height;
            }
            gesture.pointer_x = x;
            gesture.pointer_y = y;
            return navigation_answered(answer, data, edit, session::write_the_gesture(view, gesture),
                                       shift ? EditorCameraGesture::Pan : EditorCameraGesture::Orbit, dx, dy, 0,
                                       height);
        }));

    add_operator(a_call_with_data(
        "gizmo_mouse", "one phase of a pointer event on the gizmo: a press, a move or a release",
        {
            {"phase", true, "which phase of the pointer this is (the values cell lists the three)",
             "press,move,release", operators::ParamType::Text},
            {"x", true, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", true, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"ctrl", false,
             "on = the control key is held down with this event (a press on a bone then adds it to"
             " the selection instead of replacing the selection with it)",
             "", operators::ParamType::Switch},
            {"button", false,
             "which button this press is about: left ends the drag a g or r key runs and keeps its pose,"
             " right cancels it. A press with neither is the left one; the button is read only while such"
             " a drag runs",
             "left,right", operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_gizmo_mouse_data(data, std::string(), operators::GestureStep{});
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &history) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            const std::string phase = operators::param_text(params, "phase");
            if (phase != "press" && phase != "move" && phase != "release") {
                answer.refuse("gizmo_mouse: refusing: '" + phase +
                              "' is not a phase of a gesture"
                              " (press, move, release); nothing was"
                              " done");
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = canvas_of_the_window(&no_canvas);
            if (!site.known()) {
                answer.refuse("gizmo_mouse: refusing: " + no_canvas +
                              ", so a pointer stands nowhere; nothing was done");
                return answer;
            }
            operators::GestureAt at;
            at.px = static_cast<float>(a_number_of(operators::param_text(params, "x"), 0.0));
            at.py = static_cast<float>(a_number_of(operators::param_text(params, "y"), 0.0));
            at.site = site;
            at.mode =
                operators::param_text(params, "ctrl") == "on" ? values::SelectMode::Add : values::SelectMode::Replace;
            const operators::GizmoMachine &machine = operators::gizmo_machine();
            operators::GestureStep step;
            if (phase == "press" && view.gesture().modal_dragging) {
                //   The drag a g or r key runs is not picked by a press: the left button ends it where the pose stands
                //   (the keys are the only writer) and the right one drops it. Neither picks a bone nor grabs a handle.
                step = operators::param_text(params, "button") == "right"
                           ? machine.gesture_is_cancelled(edit, view, history)
                           : machine.gesture_ends(at, edit, view, history);
            } else if (phase == "press") {
                //   A press is the one a mouse makes: a gizmo handle under the pointer is grabbed first, and a press
                //   that hits no handle picks. It never arms a drag of its own: the drag of the gizmo is the one a key
                //   began, and its progress comes from moves, not from a held button.
                operators::GestureBegin begin;
                begin.at = at;
                begin.grab_mode = view.gesture().grab_mode;
                begin.grab_spec = view.gesture().grab_spec;
                begin.drag_spec = view.gesture().drag_spec;
                begin.grab_armed = !view.selection().empty() && [&machine, &at, &edit, &view] {
                    const values::GizmoHandleHit hit = machine.handle_under_the_pointer(at, edit, view);
                    return hit.ok && hit.hit;
                }();
                begin.drag_armed = false;
                step = machine.gesture_begins(begin, edit, view, history);
            } else if (phase == "move") {
                step = machine.gesture_moves(at, edit, view, history);
            } else {
                step = machine.gesture_ends(at, edit, view, history);
            }
            answer.view() = step.view;
            if (!step.ok && !step.problem.empty()) {
                answer.refuse("gizmo_mouse: " + step.problem);
                return answer;
            }
            write_the_gizmo_mouse_data(data, phase, step);
            return answer;
        }));

    //   The one door a script has to a pointer: it builds a real mouse event at a pixel and sends it to the viewport
    //   item, so an unattended run presses, drags and lets go exactly where a hand would (the item's own handlers
    //   turn it into the same calls the window makes).
    add_operator(a_call_with_data(
        "viewport_pointer", "send one real mouse event at one pixel of the viewport widget",
        {
            {"phase", true, "which phase of the pointer this is", "press,move,release", operators::ParamType::Text},
            {"x", true, "the pixel the pointer is at, horizontal", "", operators::ParamType::Number},
            {"y", true, "the pixel the pointer is at, vertical", "", operators::ParamType::Number},
            {"button", false, "which button this event is about (a move with no button held carries none)",
             "left,middle,right", operators::ParamType::Text},
            {"held", false, "on = that button stays down during a move", "", operators::ParamType::Switch},
            {"ctrl", false, "on = the control key is held with this event", "", operators::ParamType::Switch},
            {"shift", false, "on = the shift key is held with this event", "", operators::ParamType::Switch},
            {"alt", false, "on = the alt key is held with this event", "", operators::ParamType::Switch},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_viewport_pointer_data(data, PointerEvent{}, 0);
        },
        [](const Params &params, OperatorData data, const EditData &, const session::View &,
           const session::EditStack &) {
            Answer answer;
            MainWindow *window = window_or_nothing("viewport_pointer", answer);
            Viewport *widget = window != nullptr ? window->viewport() : nullptr;
            if (widget == nullptr) {
                answer.refuse("viewport_pointer: this window has no viewport widget, so a pointer stands nowhere;"
                              " nothing was done");
                return answer;
            }
            const std::string phase = operators::param_text(params, "phase");
            Qt::MouseButton button = Qt::LeftButton;
            const std::string named = operators::param_text(params, "button");
            if (named == "middle")
                button = Qt::MiddleButton;
            else if (named == "right")
                button = Qt::RightButton;
            else if (!named.empty() && named != "left") {
                answer.refuse("viewport_pointer: refusing: '" + named +
                              "' is not a button of a mouse (left, middle, right); nothing was done");
                return answer;
            }
            QEvent::Type type = QEvent::MouseMove;
            Qt::MouseButton the_button = Qt::NoButton;
            Qt::MouseButtons held = Qt::NoButton;
            if (phase == "press") {
                type = QEvent::MouseButtonPress;
                the_button = button;
                held = button;
            } else if (phase == "release") {
                type = QEvent::MouseButtonRelease;
                the_button = button;
            } else if (phase == "move") {
                if (operators::param_text(params, "held") == "on")
                    held = button;
            } else {
                answer.refuse("viewport_pointer: refusing: '" + phase +
                              "' is not a phase of a pointer (press, move, release); nothing was done");
                return answer;
            }
            Qt::KeyboardModifiers modifiers;
            if (operators::param_text(params, "ctrl") == "on")
                modifiers |= Qt::ControlModifier;
            if (operators::param_text(params, "shift") == "on")
                modifiers |= Qt::ShiftModifier;
            if (operators::param_text(params, "alt") == "on")
                modifiers |= Qt::AltModifier;
            const QPointF at(a_number_of(operators::param_text(params, "x"), 0.0),
                             a_number_of(operators::param_text(params, "y"), 0.0));
            const QPointF global = widget->mapToGlobal(at);
            QMouseEvent event(type, at, global, the_button, held, modifiers);
            QCoreApplication::sendEvent(widget, &event);
            write_the_viewport_pointer_data(data, widget->last_pointer(), widget->pointer_events());
            return answer;
        }));

    add_operator(a_call_with_data(
        "viewport_key",
        "type one key into the viewport and answer the view it left: g and r open a drag, x, y and z lock the axis"
        " of the drag that runs, escape lets it go, space plays, and return belongs to the key pose",
        {
            {"key", true, "which key to type (the values cell lists the eight)", "g,r,x,y,z,escape,return,space",
             operators::ParamType::Text},
        },
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_drag_key_data(data, std::string(), std::string(), false);
            write_the_cancel_key_data(data);
            write_the_play_key_data(data, false);
            write_the_axis_key_data(data, std::string(), false, false, false);
            write_the_axis_key_data(data, std::string(), true, false, false);
        },
        [](const Params &params, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &history) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            const std::string key = operators::param_text(params, "key");
            std::string no_canvas;
            const ViewportSite site = canvas_of_the_window(&no_canvas);
            const operators::GizmoMachine &machine = operators::gizmo_machine();
            if (key == "g" || key == "r") {
                if (!site.known()) {
                    answer.refuse("viewport_key: refusing: " + no_canvas +
                                  ", so a keyboard drag stands nowhere; nothing was done");
                    return answer;
                }
                if (view.selection().main_bone() < 0 && view.selection().main_morph().empty() &&
                    view.selection().controller.empty() && !view.selection().on_the_scene_camera) {
                    answer.refuse("viewport_key: refusing: nothing is selected, so the '" + key +
                                  "' drag has no subject; nothing was done");
                    return answer;
                }
                //   G and R are the two free drags: the subject follows the pointer in the view plane, and the
                //   handle is what says which of the two a drag is (a rotate handle is the only thing that turns it
                //   into a rotation). The drag stands on the pixel the pointer is at, never on the corner of the
                //   canvas: the ray it starts from is the one every later move is measured against.
                operators::ModalDrag drag;
                drag.spec.space = values::GizmoSpace::World;
                drag.spec.constraint = values::GizmoConstraint::View;
                drag.spec.handle = key == "g" ? values::GizmoHandle::TranslateXY : values::GizmoHandle::RotateView;
                drag.site = site;
                const MainWindow *window = window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                //   A second g or r is the other drag, not a second one on top of the first: the one that runs is
                //   dropped, with the candidate pose it holds, before this one begins.
                const session::View standing =
                    view.gesture().dragging ? machine.gesture_is_cancelled(edit, view, history).view : view;
                const operators::GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, standing, history);
                answer.view() = step.view;
                write_the_drag_key_data(data, key, key == "g" ? "translate" : "rotate", step.ok);
                return answer;
            }
            if (key == "escape") {
                const operators::GestureStep step = machine.gesture_is_cancelled(edit, view, history);
                answer.view() = step.view;
                write_the_cancel_key_data(data);
                return answer;
            }
            if (key == "space") {
                answer.view() = session::write_the_playback(view, !view.playing());
                write_the_play_key_data(data, !view.playing());
                return answer;
            }
            if (key == "x" || key == "y" || key == "z") {
                //   A letter locks the axis of the drag a g or r key runs: the drag is dropped with the candidate it
                //   holds and opened again on the same pointer pixel around that one axis. With no such drag there is
                //   nothing to lock, so nothing is done. A bone that turns only around its own fixed axis is no subject
                //   of a locked turn, so that press leaves the drag exactly as it stands.
                const session::GizmoGesture &gesture = view.gesture();
                const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
                const bool locks = gesture.modal_dragging && site.known() &&
                                   !(rotates && selection_turns_around_a_fixed_axis(edit, view));
                if (!locks) {
                    write_the_axis_key_data(data, key, false, rotates, true);
                    return answer;
                }
                const session::View dropped = machine.gesture_is_cancelled(edit, view, history).view;
                operators::ModalDrag drag;
                drag.spec.space = values::GizmoSpace::World;
                drag.spec.constraint = values::GizmoConstraint::Axis;
                drag.spec.handle = handle_along_the_axis(static_cast<char>(key[0]), rotates);
                drag.site = site;
                const MainWindow *window = window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                const operators::GestureStep step = machine.gesture_begins_a_modal_drag(drag, edit, dropped, history);
                answer.view() = step.view;
                write_the_axis_key_data(data, key, true, rotates, step.ok);
                return answer;
            }
            if (key == "return") {
                answer.refuse("viewport_key: refusing: the candidate pose is written by the key pose"
                              " call (keypose), not by this key: Return hands the key over and"
                              " writes nothing here; nothing was done");
                return answer;
            }
            answer.refuse("viewport_key: refusing: '" + key +
                          "' is not a key of this viewport (g, r,"
                          " x, y, z, escape, return, space); nothing"
                          " was done");
            return answer;
        }));

    //   The clock's one call: it assembles the batch of bytes this frame stands on and hands it to the item that draws.
    //   The pair comes from that item - the canvas a run named for its file, and otherwise the pair the item draws at -
    //   because a batch is laid out for a pair of pixels and 0x0 is not an aspect.
    add_operator(a_call_with_data(
        "beat_viewport",
        "hand the viewport one beat: assemble the batch of bytes this frame stands on and let the picture catch up", {},
        [](io::DataSink &sink) {
            OperatorData data(sink);
            write_the_beat_data(data, BeatFacts{});
        },
        [](const Params &, OperatorData data, const EditData &edit, const session::View &view,
           const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            session::View stepped = view;
            std::string walked = "idle";
            if (view.playing()) {
                const int start = static_cast<int>(edit.start_frame());
                const int end = static_cast<int>(operators::end_of_the_timeline(edit));
                int frame = static_cast<int>(view.cursor()) + 1;
                if (frame > end)
                    frame = start;
                stepped = session::write_the_cursor(view, frame);
                walked = "walked";
            }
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
                answer.refuse("beat_viewport: refusing: this window's viewport carries no pixel pair yet (" +
                              std::to_string(site.width) + "x" + std::to_string(site.height) +
                              "), and a batch is assembled for a pair of pixels; nothing was drawn");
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
            const std::string batch =
                edit.identity().hex() + "/" + stepped.picture_key().hex() + "/" + std::to_string(world_moves);
            const bool nothing_to_assemble = viewport->holds_the_batch(batch, site);
            if (nothing_to_assemble) {
                values::phase_note_us(values::Phase::ViewportBeatSkipped, 0.0);
            } else {
                session::SessionSceneRequest request;
                request.width = site.width;
                request.height = site.height;
                request.overlay = stepped.overlay();
                //   The overlay belongs to the model the selection stands on, and the selection names it by its
                //   identity while assembly wants its position: the one door that turns the one into the other.
                const std::size_t selected = operators::index_of_the_model(edit, stepped.selection().model_identity);
                request.selected_model = selected < edit.models() ? selected : 0;
                stepped.selection().bones.for_each(
                    [&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
                request.selected_controller = stepped.selection().controller;
                request.main_bone = stepped.selection().main_bone();
                request.camera_selected = stepped.selection().on_the_scene_camera;
                const session::ViewportScene scene = session::assemble_viewport_scene(request, edit, stepped);
                if (!scene.ok) {
                    answer.refuse("beat_viewport: refusing: this beat's batch was not assembled: " + scene.error);
                    return answer;
                }
                std::vector<operators::HandleWire> wires;
                if (stepped.display().gizmo) {
                    wires = operators::handle_wires(
                        operators::handles_of(edit, stepped, static_cast<FrameIndex>(scene.frame), site));
                }
                viewport->take_the_batch(scene, stepped.display(), wires, batch, site);
            }
            BeatFacts facts;
            facts.beat = walked;
            facts.playing = stepped.playing();
            facts.world_advanced = advanced.advanced;
            facts.world_carried = advanced.carried;
            facts.world_moves = world_moves;
            facts.assembled = !nothing_to_assemble;
            facts.frame = viewport->last_frame();
            facts.pixels = std::to_string(site.width) + "x" + std::to_string(site.height);
            facts.picture = viewport->last_picture();
            facts.drawn = viewport->report().ok;
            facts.draws = viewport->report().frames;
            write_the_beat_data(data, facts);
            return answer;
        }));
}

}
}
