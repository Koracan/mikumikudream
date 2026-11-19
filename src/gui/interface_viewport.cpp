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
#include "io/json_writer.h"
#include "operators/gizmo_machine.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/derived_store.h"
#include "operators/picture.h"
#include "operators/rig_family.h"
#include "operators/viewport_scene.h"
#include "operators/world.h"
#include "session/phase_ledger.h"
#include "session/view_write.h"
#include "io/text_spelling.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QString>
#include <QtGui/QImage>
#include <QtGui/QMouseEvent>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <algorithm>
#include <cmath>
#include <string>

namespace mmdm {
namespace gui {
namespace {

using operators::add_operator;
using operators::Answer;
using operators::AnswerData;
using operators::AnswerWith;
using operators::DataType;
using operators::Params;

double a_number_of(const std::string &text, double fallback) {
    if (text.empty())
        return fallback;
    return std::strtod(text.c_str(), nullptr);
}

//   The three handles of each drag, one per letter: the axis a key locks a drag to is the handle of that drag that
//   stands on it.
values::GizmoHandle the_handle_along_the_axis(char axis, bool rotate) {
    if (axis == 'y')
        return rotate ? values::GizmoHandle::RotateY : values::GizmoHandle::TranslateY;
    if (axis == 'z')
        return rotate ? values::GizmoHandle::RotateZ : values::GizmoHandle::TranslateZ;
    return rotate ? values::GizmoHandle::RotateX : values::GizmoHandle::TranslateX;
}

//   Whether the bone the drag stands on turns around its own fixed axis: such a bone answers a turn in no other
//   direction, so a letter cannot lock a rotation of it to one.
bool the_selection_turns_around_a_fixed_axis(const EditData &edit, const session::View &view) {
    const ModelAsset *asset = operators::gizmo_detail::the_standing_asset(edit, view);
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

//   One navigation of the camera this view looks through. Free, that is the editor camera: the step is immediate and the
//   camera becomes the one the picture is drawn through, so what the pointer does is what the window shows. Attached,
//   that is the scene camera: the step is held as that camera's candidate framing, which the picture and the camera row
//   both read, and camera_set_key is the door that lands it as this frame's key.
AnswerWith<session::View> the_navigation_answered(AnswerWith<session::View> answer, const EditData &edit,
                                                  const session::View &view, EditorCameraGesture gesture, float dx,
                                                  float dy, int steps, int height = 0) {
    const std::string which = mmdm::editor_camera_gesture_name(gesture);
    answer.reading.shape = operators::AnswerShape::Text;
    if (view.attached()) {
        const FrameIndex frame = operators::the_frame_this_session_stands_on(edit, view);
        CameraParameters camera = operators::the_scene_camera_at(edit, view, frame).camera;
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
        answer.reading.text = std::string("{\"gesture\":") + a_quoted(which) +
                              ",\"camera\":\"scene\",\"ok\":true,\"look_at\":[" + json::number(camera.look_at.x) + "," +
                              json::number(camera.look_at.y) + "," + json::number(camera.look_at.z) + "],\"angle\":[" +
                              json::number(camera.angle.x) + "," + json::number(camera.angle.y) + "," +
                              json::number(camera.angle.z) + "],\"distance\":" + json::number(camera.distance) +
                              ",\"candidate\":true,\"landed_by\":\"camera_set_key\"}";
        return answer;
    }
    //   The first gesture seats the editor camera on the framing the picture already had (this frame's scene camera),
    //   so the step is the gesture's own and the eye does not jump.
    const FrameIndex frame = operators::the_frame_this_session_stands_on(edit, view);
    EditorCamera camera = view.editor_camera().active
                              ? view.editor_camera()
                              : editor_camera_from(operators::the_scene_camera_at(edit, view, frame).camera);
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
    answer.reading.text = std::string("{\"gesture\":") + a_quoted(step.gesture) +
                          ",\"camera\":\"editor\",\"ok\":" + (step.ok ? "true" : "false") + ",\"active\":true" +
                          ",\"yaw\":" + a_quoted(std::to_string(step.yaw_after)) +
                          ",\"pitch\":" + a_quoted(std::to_string(step.pitch_after)) +
                          ",\"distance\":" + a_quoted(std::to_string(step.distance_after)) + "}";
    return answer;
}

//   The picture this viewport draws is the part of the window it fills: the target it draws into lives on the thread
//   the scene graph draws on and hands nothing back, so the window's own grab is taken once and cropped to the item.
//   That is the same picture a person sees, and it asks the drawing thread for nothing.
QImage the_picture_of_the_viewport(const Viewport &viewport) {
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
        AnswerData{"the PNG of this viewport's own framebuffer, and how big it is",
                   {{"path", DataType::Text}, {"width", DataType::Integer}, {"height", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_or_nothing("viewport_picture_shot", answer);
            Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
            if (viewport == nullptr) {
                answer.refuse("viewport_picture_shot: this window has no viewport widget; nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const std::string path = operators::param_text(params, "path");
            const QImage picture = the_picture_of_the_viewport(*viewport);
            const bool written =
                !picture.isNull() && !path.empty() && picture.save(QString::fromStdString(path), "PNG");
            if (!written) {
                answer.refuse("viewport_picture_shot: refusing: the viewport's own framebuffer is not a picture this"
                              " run can write (the path is " +
                              (path.empty() ? std::string("empty") : path) + "); nothing was written");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text = std::string("{\"path\":") + a_quoted(path) +
                                  ",\"width\":" + an_integer(picture.width()) +
                                  ",\"height\":" + an_integer(picture.height()) + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "viewport_ledger", "the devices and the batches this run handed to the picture", {},
        AnswerData{"the devices and the batches this run handed to the picture, and what the beat cost",
                   {{"handovers", DataType::Integer},
                    {"pointer_events", DataType::Integer},
                    {"beats", DataType::Integer},
                    {"beats_due", DataType::Integer},
                    {"beat_lag_ms", DataType::Integer},
                    {"beats_dropped", DataType::Integer},
                    {"picture", DataType::Text},
                    {"frame", DataType::Integer},
                    {"instances", DataType::Integer},
                    {"picture_pixels", DataType::Text},
                    {"draws", DataType::Integer},
                    {"drawn", DataType::Boolean},
                    {"draw_failure", DataType::Text},
                    {"marker_segments",
                     DataType::Integer,
                     true,
                     {},
                     "how many material segments the last staged batch drew with the 1x1 magenta marker, which is"
                     " what a material whose texture cannot be decoded looks like; the lines saying which file and"
                     " why ride along with this answer"},
                    {"cost_rounds", DataType::Integer},
                    {"round_us", DataType::Number, true, {}, "the last drawing round as a whole, in microseconds"},
                    {"hand_over_us",
                     DataType::Number,
                     true,
                     {},
                     "the batch handed to the core and committed there, in microseconds"},
                    {"upload_us", DataType::Number, true, {}, "the bytes staged for that round, in microseconds"},
                    {"draw_us", DataType::Number, true, {}, "the frame recorded into the target, in microseconds"},
                    {"device_pixel_ratio", DataType::Number},
                    {"last_phase", DataType::Text},
                    {"mouse_tracking", DataType::Boolean},
                    {"cursor", DataType::Integer}}},
        [](const Params &, const EditData &, const session::View &view, const session::EditStack &) {
            Answer answer;
            MainWindow *window = the_window_or_nothing("viewport_ledger", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            const Viewport *viewport = window->viewport();
            if (viewport == nullptr) {
                answer.refuse("viewport_ledger: this window has no viewport widget; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const PointerEvent &pointer = viewport->last_pointer();
            const Viewport::Report report = viewport->report();
            const Viewport::BeatCost cost = viewport->beat_cost();
            const QQuickWindow *the_window = viewport->window();
            const double ratio = the_window != nullptr ? the_window->devicePixelRatio() : 1.0;
            answer.reading.text =
                std::string("{\"handovers\":") + an_integer(viewport->handovers()) +
                ",\"pointer_events\":" + an_integer(viewport->pointer_events()) +
                ",\"beats\":" + an_integer(window->beats()) + ",\"beats_due\":" + an_integer(window->beats_due()) +
                ",\"beat_lag_ms\":" + an_integer(window->beat_lag_ms()) +
                ",\"beats_dropped\":" + an_integer(window->beats_dropped()) +
                ",\"picture\":" + a_quoted(viewport->last_picture()) +
                ",\"frame\":" + an_integer(viewport->last_frame()) +
                ",\"instances\":" + an_integer(viewport->last_instances()) + ",\"picture_pixels\":" +
                a_quoted(std::to_string(report.pixels.width()) + "x" + std::to_string(report.pixels.height())) +
                ",\"draws\":" + an_integer(report.frames) + ",\"drawn\":" + (report.ok ? "true" : "false") +
                ",\"draw_failure\":" + a_quoted(report.failure) +
                ",\"marker_segments\":" + an_integer(static_cast<long long>(report.marker_segments)) +
                ",\"cost_rounds\":" + an_integer(viewport->beat_rounds()) +
                ",\"round_us\":" + json::number(cost.round_us) +
                ",\"hand_over_us\":" + json::number(cost.hand_over_us) +
                ",\"upload_us\":" + json::number(cost.upload_us) + ",\"draw_us\":" + json::number(cost.draw_us) +
                ",\"device_pixel_ratio\":" + json::number(ratio) + ",\"last_phase\":" + a_quoted(pointer.phase) +
                ",\"mouse_tracking\":" + (viewport->acceptHoverEvents() ? "true" : "false") +
                ",\"cursor\":" + an_integer(view.cursor()) + "}";
            for (const std::string &note : report.notes)
                answer.log.push_back(note);
            return answer;
        }));

    add_operator(a_call_with_data(
        "camera_gizmo",
        "the camera handles this viewport draws: where they stand, what they look like and which one the pointer is over",
        {},
        AnswerData{"the camera gizmo's own cells, copied out of the handles reading that drew it",
                   {{"camera_gizmo_selected", DataType::Boolean},
                    {"camera_gizmo_drawn", DataType::Boolean},
                    {"camera_gizmo_frame", DataType::Integer},
                    {"camera_gizmo_ok", DataType::Boolean},
                    {"camera_gizmo_problem", DataType::Text}}},
        [](const Params &, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer = a_reading(std::string());
            MainWindow *window = the_window_or_nothing("camera_gizmo", answer);
            if (window == nullptr)
                return answer;
            std::string no_canvas;
            const ViewportSite canvas = the_canvas_of_the_window(&no_canvas);
            if (!canvas.known()) {
                answer.refuse("camera_gizmo: refusing: " + no_canvas + "; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            Params the_canvas;
            the_canvas["width"] = std::to_string(canvas.width);
            the_canvas["height"] = std::to_string(canvas.height);
            operators::OperatorResult handles;
            window->call("handles", the_canvas, handles);
            answer.reading.shape = operators::AnswerShape::Text;
            std::string cells;
            for (const char *name : {"camera_gizmo_selected", "camera_gizmo_drawn", "camera_gizmo_frame",
                                     "camera_gizmo_ok", "camera_gizmo_problem"}) {
                cells +=
                    (cells.empty() ? "" : ",") + a_quoted(name) + ":" + reading_value_cell(handles.reading.text, name);
            }
            answer.reading.text = "{" + cells + "}";
            return answer;
        }));

    add_operator(a_call_with_data(
        "pixel_of", "the pixel one bone stands on in this viewport at the frame the session stands on",
        {
            {"bone", true, "which bone, by the index the session's own bone list gives it", "",
             operators::ParamType::Integer},
        },
        AnswerData{"the pixel one bone stands on in this viewport, and the world position it was drawn at",
                   {{"model", DataType::Text},
                    {"bone", DataType::Integer},
                    {"bone_name", DataType::Text},
                    {"frame", DataType::Integer},
                    {"size", DataType::Text},
                    {"pixel_x", DataType::Number},
                    {"pixel_y", DataType::Number},
                    {"world", DataType::List, false, {}, "three numbers: the world position of the bone"}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            Answer answer = a_reading(std::string());
            MainWindow *window = the_window_or_nothing("pixel_of", answer);
            if (window == nullptr)
                return answer;
            answer.reading.shape = operators::AnswerShape::Text;
            int bone = 0;
            const std::string bad = operators::param_integer(params, "pixel_of", "bone", &bone);
            if (!bad.empty()) {
                answer.refuse(bad + "; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = the_canvas_of_the_window(&no_canvas);
            if (!site.known()) {
                answer.refuse("pixel_of: refusing: " + no_canvas + "; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const operators::BonePixel where = operators::the_pixel_of_a_bone(edit, view, site, bone);
            if (!where.ok) {
                answer.refuse("pixel_of: refusing: " + where.refusal + "; nothing was read");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.reading.text =
                std::string("{\"model\":") + a_quoted(where.model_cell) + ",\"bone\":" + std::to_string(where.bone) +
                ",\"bone_name\":" + a_quoted(where.bone_name) + ",\"frame\":" + std::to_string(where.frame) +
                ",\"size\":" + a_quoted(std::to_string(where.width) + "x" + std::to_string(where.height)) +
                ",\"pixel_x\":" + json::number(where.pixel_x) + ",\"pixel_y\":" + json::number(where.pixel_y) +
                ",\"world\":[" + json::number(where.world.x) + "," + json::number(where.world.y) + "," +
                json::number(where.world.z) + "]}";
            answer.log.assign(
                1, log_line(LogLevel::Ok,
                            "pixel_of: bone " + std::to_string(where.bone) + " '" + where.bone_name + "' of " +
                                where.model_cell + " stands on pixel (" + json::number(where.pixel_x) + ", " +
                                json::number(where.pixel_y) + ") of a " + std::to_string(where.width) + "x" +
                                std::to_string(where.height) + " viewport on frame " + std::to_string(where.frame) +
                                "; this is a reading: it wrote no cell and moved no selection"));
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
        AnswerData{"one phase of a pointer event: the camera the event leaves behind, or the phase it answered with",
                   {{"gesture", DataType::Text, true},
                    {"camera", DataType::Text, true},
                    {"ok", DataType::Boolean, true},
                    {"active", DataType::Boolean, true},
                    {"look_at", DataType::List, true, {}, "three numbers: the scene camera's own look at"},
                    {"angle", DataType::List, true, {}, "three numbers: the scene camera's own angle"},
                    {"distance", DataType::Number, true},
                    {"yaw", DataType::Text, true},
                    {"pitch", DataType::Text, true},
                    {"candidate", DataType::Boolean, true},
                    {"landed_by", DataType::Text, true},
                    {"phase", DataType::Text, true},
                    {"button", DataType::Text, true},
                    {"moved", DataType::Boolean, true},
                    {"note", DataType::Text, true},
                    {"anchor", DataType::List, true, {}, "two numbers: the pixel the drag stands on"}},
                   "",
                   "the editor camera writes the three numbers it turned as text and the scene camera writes the same"
                   " key as a number, so one key of this answer really is two kinds"},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string phase = operators::param_text(params, "phase");
            if (phase != "press" && phase != "move" && phase != "release" && phase != "wheel") {
                answer.refuse("view_mouse: refusing: '" + phase +
                              "' is not a phase of the pointer"
                              " (press, move, release, wheel); nothing"
                              " was done");
                answer.reading.text = answer.refusal;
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
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                return the_navigation_answered(answer, edit, view, EditorCameraGesture::Zoom, 0.0f, 0.0f, steps);
            }
            if (button != "middle") {
                answer.view() = view;
                answer.reading.text = std::string("{\"phase\":") + a_quoted(phase) + ",\"button\":" + a_quoted(button) +
                                      ",\"moved\":false,\"note\":\"a left or right button is the"
                                      " gizmo's; this call navigates the camera only\"}";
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
                answer.reading.text = std::string("{\"phase\":") + a_quoted(phase) +
                                      ",\"gesture\":\"none\",\"moved\":false,\"anchor\":[\"" + std::to_string(x) +
                                      "\",\"" + std::to_string(y) + "\"]}";
                return answer;
            }
            if (!gesture.pointer_held) {
                answer.reading.text = std::string("{\"phase\":") + a_quoted(phase) +
                                      ",\"gesture\":\"none\",\"moved\":false,\"note\":\"no navigation drag is"
                                      " held (a move between a press and a release is the one that turns the"
                                      " camera)\"}";
                return answer;
            }
            const float dx = x - gesture.pointer_x;
            const float dy = y - gesture.pointer_y;
            int height = 0;
            if (shift) {
                std::string no_canvas;
                const ViewportSite canvas = the_canvas_of_the_window(&no_canvas);
                if (!canvas.known()) {
                    answer.refuse("view_mouse: refusing: a pan is measured in pixels and " + no_canvas +
                                  "; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                height = canvas.height;
            }
            gesture.pointer_x = x;
            gesture.pointer_y = y;
            return the_navigation_answered(answer, edit, session::write_the_gesture(view, gesture),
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
        AnswerData{"one phase of a pointer event on the gizmo, and the step the state machine took",
                   {{"phase", DataType::Text},
                    {"ok", DataType::Boolean},
                    {"problem", DataType::Text},
                    {"moved_bones", DataType::Integer},
                    {"axis", DataType::Text},
                    {"store_hit", DataType::Boolean},
                    {"wrote_the_document", DataType::Boolean}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &history) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string phase = operators::param_text(params, "phase");
            if (phase != "press" && phase != "move" && phase != "release") {
                answer.refuse("gizmo_mouse: refusing: '" + phase +
                              "' is not a phase of a gesture"
                              " (press, move, release); nothing was"
                              " done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            std::string no_canvas;
            const ViewportSite site = the_canvas_of_the_window(&no_canvas);
            if (!site.known()) {
                answer.refuse("gizmo_mouse: refusing: " + no_canvas +
                              ", so a pointer stands nowhere; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            operators::GestureAt at;
            at.px = static_cast<float>(a_number_of(operators::param_text(params, "x"), 0.0));
            at.py = static_cast<float>(a_number_of(operators::param_text(params, "y"), 0.0));
            at.site = site;
            at.mode =
                operators::param_text(params, "ctrl") == "on" ? values::SelectMode::Add : values::SelectMode::Replace;
            const operators::GizmoMachine &machine = operators::the_gizmo_machine();
            operators::GestureStep step;
            if (phase == "press" && view.gesture().modal_dragging) {
                //   The drag a g or r key runs is not picked by a press: the left button ends it where the pose stands
                //   (the keys are the only writer) and the right one drops it. Neither picks a bone nor grabs a handle.
                step = operators::param_text(params, "button") == "right"
                           ? machine.the_gesture_is_cancelled(edit, view, history)
                           : machine.the_gesture_ends(at, edit, view, history);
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
                    const values::GizmoHandleHit hit = machine.the_handle_under_the_pointer(at, edit, view);
                    return hit.ok && hit.hit;
                }();
                begin.drag_armed = false;
                step = machine.the_gesture_begins(begin, edit, view, history);
            } else if (phase == "move") {
                step = machine.the_gesture_moves(at, edit, view, history);
            } else {
                step = machine.the_gesture_ends(at, edit, view, history);
            }
            answer.view() = step.view;
            answer.reading.text = std::string("{\"phase\":") + a_quoted(phase) +
                                  ",\"ok\":" + (step.ok ? "true" : "false") + ",\"problem\":" + a_quoted(step.problem) +
                                  ",\"moved_bones\":" + an_integer(static_cast<long long>(step.moved_bones)) +
                                  ",\"axis\":" + a_quoted(step.axis_name) +
                                  ",\"store_hit\":" + (step.store_hit ? "true" : "false") +
                                  ",\"wrote_the_document\":false}";
            if (!step.ok && !step.problem.empty())
                answer.refuse("gizmo_mouse: " + step.problem);
            answer.reading.text = answer.refusal.empty() ? answer.reading.text : answer.refusal;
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
        AnswerData{"the pointer event the viewport widget received, as that widget recorded it",
                   {{"phase", DataType::Text},
                    {"button", DataType::Text},
                    {"pointer_x", DataType::Number},
                    {"pointer_y", DataType::Number},
                    {"pointer_events", DataType::Integer}}},
        [](const Params &params, const EditData &, const session::View &, const session::EditStack &) {
            Answer answer;
            answer.reading.shape = operators::AnswerShape::Text;
            MainWindow *window = the_window_or_nothing("viewport_pointer", answer);
            Viewport *widget = window != nullptr ? window->viewport() : nullptr;
            if (widget == nullptr) {
                answer.refuse("viewport_pointer: this window has no viewport widget, so a pointer stands nowhere;"
                              " nothing was done");
                answer.reading.text = answer.refusal;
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
                answer.reading.text = answer.refusal;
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
                answer.reading.text = answer.refusal;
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
            const PointerEvent &pointer = widget->last_pointer();
            answer.reading.text =
                std::string("{\"phase\":") + a_quoted(pointer.phase) + ",\"button\":" + a_quoted(pointer.button) +
                ",\"pointer_x\":" + std::to_string(pointer.x) + ",\"pointer_y\":" + std::to_string(pointer.y) +
                ",\"pointer_events\":" + an_integer(widget->pointer_events()) + "}";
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
        AnswerData{"the key this call typed into the viewport and the drag or the switch it left behind",
                   {{"key", DataType::Text},
                    {"gesture", DataType::Text, true},
                    {"ok", DataType::Boolean, true},
                    {"cancelled", DataType::Boolean, true},
                    {"candidate", DataType::Boolean, true},
                    {"playing", DataType::Boolean, true},
                    {"locked", DataType::Boolean, true, {}, "whether this letter locked the drag that runs"},
                    {"axis", DataType::Text, true}}},
        [](const Params &params, const EditData &edit, const session::View &view, const session::EditStack &history) {
            AnswerWith<EditData, session::View> answer;
            answer.edit() = edit;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            const std::string key = operators::param_text(params, "key");
            std::string no_canvas;
            const ViewportSite site = the_canvas_of_the_window(&no_canvas);
            const operators::GizmoMachine &machine = operators::the_gizmo_machine();
            if (key == "g" || key == "r") {
                if (!site.known()) {
                    answer.refuse("viewport_key: refusing: " + no_canvas +
                                  ", so a keyboard drag stands nowhere; nothing was done");
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                if (view.selection().main_bone() < 0 && view.selection().main_morph().empty() &&
                    view.selection().controller.empty() && !view.selection().on_the_scene_camera) {
                    answer.refuse("viewport_key: refusing: nothing is selected, so the '" + key +
                                  "' drag has no subject; nothing was done");
                    answer.reading.text = answer.refusal;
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
                const MainWindow *window = the_window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                //   A second g or r is the other drag, not a second one on top of the first: the one that runs is
                //   dropped, with the candidate pose it holds, before this one begins.
                const session::View standing =
                    view.gesture().dragging ? machine.the_gesture_is_cancelled(edit, view, history).view : view;
                const operators::GestureStep step =
                    machine.the_gesture_begins_a_modal_drag(drag, edit, standing, history);
                answer.view() = step.view;
                answer.reading.text = std::string("{\"key\":") + a_quoted(key) +
                                      ",\"gesture\":" + a_quoted(key == "g" ? "translate" : "rotate") +
                                      ",\"ok\":" + (step.ok ? "true" : "false") + "}";
                return answer;
            }
            if (key == "escape") {
                const operators::GestureStep step = machine.the_gesture_is_cancelled(edit, view, history);
                answer.view() = step.view;
                answer.reading.text = std::string("{\"key\":\"escape\",\"cancelled\":true,\"candidate\":"
                                                  "false}");
                return answer;
            }
            if (key == "space") {
                answer.view() = session::write_the_playback(view, !view.playing());
                answer.reading.text =
                    std::string("{\"key\":\"space\",\"playing\":") + (view.playing() ? "false" : "true") + "}";
                return answer;
            }
            if (key == "x" || key == "y" || key == "z") {
                //   A letter locks the axis of the drag a g or r key runs: the drag is dropped with the candidate it
                //   holds and opened again on the same pointer pixel around that one axis. With no such drag there is
                //   nothing to lock, so nothing is done and nothing is said. A bone that turns only around its own
                //   fixed axis is no subject of a locked turn, so that press leaves the drag exactly as it stands.
                const session::GizmoGesture &gesture = view.gesture();
                const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
                const bool locks = gesture.modal_dragging && site.known() &&
                                   !(rotates && the_selection_turns_around_a_fixed_axis(edit, view));
                if (!locks) {
                    answer.reading.text = std::string("{\"key\":") + a_quoted(key) + ",\"locked\":false}";
                    return answer;
                }
                const session::View dropped = machine.the_gesture_is_cancelled(edit, view, history).view;
                operators::ModalDrag drag;
                drag.spec.space = values::GizmoSpace::World;
                drag.spec.constraint = values::GizmoConstraint::Axis;
                drag.spec.handle = the_handle_along_the_axis(static_cast<char>(key[0]), rotates);
                drag.site = site;
                const MainWindow *window = the_window_of_this_run();
                if (window != nullptr && window->viewport() != nullptr) {
                    drag.px = window->viewport()->last_pointer().x;
                    drag.py = window->viewport()->last_pointer().y;
                }
                const operators::GestureStep step =
                    machine.the_gesture_begins_a_modal_drag(drag, edit, dropped, history);
                answer.view() = step.view;
                answer.reading.text = std::string("{\"key\":") + a_quoted(key) +
                                      ",\"locked\":true,\"gesture\":" + a_quoted(rotates ? "rotate" : "translate") +
                                      ",\"axis\":" + a_quoted(key) + ",\"ok\":" + (step.ok ? "true" : "false") + "}";
                return answer;
            }
            if (key == "return") {
                answer.refuse("viewport_key: refusing: the candidate pose is written by the key pose"
                              " call (keypose), not by this key: Return hands the key over and"
                              " writes nothing here; nothing was done");
                answer.reading.text = answer.refusal;
                return answer;
            }
            answer.refuse("viewport_key: refusing: '" + key +
                          "' is not a key of this viewport (g, r,"
                          " x, y, z, escape, return, space); nothing"
                          " was done");
            answer.reading.text = answer.refusal;
            return answer;
        }));

    //   The clock's one call: it assembles the batch of bytes this frame stands on and hands it to the item that draws.
    //   The pair comes from that item - the canvas a run named for its file, and otherwise the pair the item draws at -
    //   because a batch is laid out for a pair of pixels and 0x0 is not an aspect.
    add_operator(a_call_with_data(
        "beat_viewport",
        "hand the viewport one beat: assemble the batch of bytes this frame stands on and let the picture catch up", {},
        AnswerData{"what one beat of the viewport walked, whether the world moved, and the batch it handed over",
                   {{"beat", DataType::Text},
                    {"playing", DataType::Boolean},
                    {"world_advanced", DataType::Boolean},
                    {"world_carried", DataType::Boolean},
                    {"world_moves", DataType::Integer},
                    {"assembled", DataType::Boolean},
                    {"frame", DataType::Integer},
                    {"pixels", DataType::Text},
                    {"picture", DataType::Text},
                    {"drawn", DataType::Boolean},
                    {"draws", DataType::Integer}}},
        [](const Params &, const EditData &edit, const session::View &view, const session::EditStack &) {
            AnswerWith<session::View> answer;
            answer.view() = view;
            answer.reading.shape = operators::AnswerShape::Text;
            session::View stepped = view;
            std::string walked = "idle";
            if (view.playing()) {
                const int start = static_cast<int>(edit.start_frame());
                const int end = static_cast<int>(operators::the_end_of_the_timeline(edit));
                int frame = static_cast<int>(view.cursor()) + 1;
                if (frame > end)
                    frame = start;
                stepped = session::write_the_cursor(view, frame);
                walked = "walked";
            }
            answer.view() = stepped;
            MainWindow *window = the_window_of_this_run();
            Viewport *viewport = window != nullptr ? window->viewport() : nullptr;
            if (viewport == nullptr) {
                answer.refuse("beat_viewport: refusing: this window has no viewport widget, so the batch of this"
                              " beat has nowhere to be drawn; nothing was drawn");
                answer.reading.text = answer.refusal;
                return answer;
            }
            const QSize pixels = viewport->the_canvas();
            ViewportSite site;
            site.width = pixels.width();
            site.height = pixels.height();
            if (!site.known()) {
                answer.refuse("beat_viewport: refusing: this window's viewport carries no pixel pair yet (" +
                              std::to_string(site.width) + "x" + std::to_string(site.height) +
                              "), and a batch is assembled for a pair of pixels; nothing was drawn");
                answer.reading.text = answer.refusal;
                return answer;
            }
            //   A stop still runs the world: the real-time preview carries its world one frame on every beat, and the
            //   playback is the only beat that moves the cursor instead.
            operators::WorldBeat advanced;
            if (!stepped.playing()) {
                const values::PhaseTimer advancing(values::Phase::RealTimeWorldAdvance);
                advanced = operators::the_world_advances_one_beat(edit, stepped);
            }
            //   The gate: the key is every input this beat's assembly reads - the edit data the picture stands on, the
            //   view's own picture projection, the canvas the batch is laid out for, and how far the world has moved: a
            //   world that took a step hands over a picture the item does not hold, even when every cell of the view
            //   stands still.
            const long long world_moves = operators::the_world_account().moves;
            const std::string batch =
                edit.identity().hex() + "/" + stepped.picture_key().hex() + "/" + an_integer(world_moves);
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
                const std::size_t selected =
                    operators::the_index_of_the_model(edit, stepped.selection().model_identity);
                request.selected_model = selected < edit.models() ? selected : 0;
                stepped.selection().bones.for_each(
                    [&](const BoneIndex bone) { request.selected_bones.push_back(bone); });
                request.selected_controller = stepped.selection().controller;
                request.main_bone = stepped.selection().main_bone();
                request.camera_selected = stepped.selection().on_the_scene_camera;
                const session::ViewportScene scene = session::assemble_viewport_scene(request, edit, stepped);
                if (!scene.ok) {
                    answer.refuse("beat_viewport: refusing: this beat's batch was not assembled: " + scene.error);
                    answer.reading.text = answer.refusal;
                    return answer;
                }
                std::vector<operators::HandleWire> wires;
                if (stepped.display().gizmo) {
                    wires = operators::the_handle_wires(
                        operators::the_handles_of(edit, stepped, static_cast<FrameIndex>(scene.frame), site));
                }
                viewport->take_the_batch(scene, stepped.display(), wires, batch, site);
            }
            answer.reading.text = std::string("{\"beat\":") + a_quoted(walked) +
                                  ",\"playing\":" + (stepped.playing() ? "true" : "false") +
                                  ",\"world_advanced\":" + (advanced.advanced ? "true" : "false") +
                                  ",\"world_carried\":" + (advanced.carried ? "true" : "false") +
                                  ",\"world_moves\":" + an_integer(world_moves) +
                                  ",\"assembled\":" + (nothing_to_assemble ? "false" : "true") +
                                  ",\"frame\":" + an_integer(viewport->last_frame()) + ",\"pixels\":" +
                                  a_quoted(std::to_string(site.width) + "x" + std::to_string(site.height)) +
                                  ",\"picture\":" + a_quoted(viewport->last_picture()) +
                                  ",\"drawn\":" + (viewport->report().ok ? "true" : "false") +
                                  ",\"draws\":" + an_integer(viewport->report().frames) + "}";
            return answer;
        }));
}

}
}
