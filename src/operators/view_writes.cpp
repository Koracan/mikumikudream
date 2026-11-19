#include "operators/view_writes.h"

#include "core/display_options.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/log_line.h"
#include "core/switch.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/picture.h"
#include "operators/registry.h"
#include "operators/row_model.h"
#include "operators/values.h"
#include "session/gizmo.h"
#include "session/gizmo_gesture.h"
#include "session/row_model.h"
#include "operators/scene_camera.h"
#include "io/text_spelling.h"
#include "session/view.h"
#include "session/view_write.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::AppPanel;
using session::AppViewFlags;
using session::GizmoGesture;
using values::SelectMode;
using session::Selection;
using session::View;

//   A refused view write lands the view it was handed: the cells a landing takes are the answer's own, so a refusal
//   that carried no view would have nothing to hand the session it refused to change.
AnswerWith<View> keep_the_view(AnswerWith<View> answer, const View &view, const std::string &why) {
    answer.view() = view;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

AnswerWith<View> the_view_this_call_wrote(AnswerWith<View> answer, View next, const std::string &message) {
    answer.view() = std::move(next);
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

int the_identity_at(const EditData &edit, std::size_t position) {
    const ModelValue *held = edit.model_at(position);
    return held == nullptr ? 0 : held->model_identity();
}

//   A switch is a target when it is named, and a name that is not one of the two is refused by name; no name at all is
//   what turns a cell around.
bool a_named_switch(const Params &params, const char *name, mmdm::Switch *value) {
    const std::string text = param_text(params, name);
    if (text.empty())
        return false;
    return mmdm::parse_switch(text, value);
}

//   What a playback would take away from under the pointer: the drag that is still held open, or the candidate pose a
//   gesture still holds. Both live in the view, so this question is answered off the view and not off a counter.
std::string the_gesture_in_the_way(const EditData &edit, const View &view) {
    bind_the_assets(edit);
    const session::CurrentModel standing = the_current_model(edit, view);
    const ModelAsset *asset = standing.present ? the_asset_of(edit, standing.index) : nullptr;
    const std::vector<std::string> bones = the_candidate_bone_names(view, asset);
    const std::vector<std::string> morphs = the_candidate_morph_names(view);
    std::string what;
    for (const std::string &bone : bones)
        what += (what.empty() ? "bone(s) '" : "', '") + bone;
    if (!bones.empty())
        what += "'";
    for (const std::string &morph : morphs)
        what += (what.empty() ? "morph weight(s) '" : ", '") + morph;
    if (!morphs.empty())
        what += "'";
    const std::string frame = std::to_string(the_display_frame(edit, view));
    const std::string standing_text =
        what.empty() ? "the gesture was opened on frame " + frame : what + " held on frame " + frame;
    if (view.gesture().dragging)
        return "a drag is still held open (the pointer has not let go; " + standing_text + ")";
    if (view.candidate().holds())
        return "a gesture still holds a candidate pose that has not been written to a key (" + standing_text + ")";
    return std::string();
}

//   The selection landed on one model: a selection is one model's, so naming another model's row first puts the
//   selection there and then marks the row itself.
Selection the_selection_on_the_row_model(const EditData &edit, const Selection &old, int the_model) {
    const int identity = the_identity_at(edit, static_cast<std::size_t>(the_model));
    if (old.model_identity == identity)
        return old;
    return session::the_selection_on_the_model(old, identity);
}

std::string the_bone_selected_message(const EditData &edit, const View &written, const ModelAsset *asset,
                                      std::size_t model, int bone, SelectMode mode) {
    const std::vector<std::string> selected = the_selected_bone_names(written, asset);
    const std::string reference = the_model_reference(edit, model);
    return "selected bone #" + std::to_string(bone) + " " + io::quote(the_main_bone_name(written, asset)) + " of " +
           the_model_cell(edit, asset, model) +
           (reference.empty() ? std::string() : (", reference " + io::quote(reference))) + " with mode " +
           values::select_mode_name(mode) + ": the selection holds " + std::to_string(selected.size()) +
           (selected.size() == 1 ? " bone" : " bones") +
           " and its main one (the one the handle is drawn over and the properties panel shows) is the last one"
           " clicked; the cursor, the candidate pose and the playback are the ones this session already had";
}

std::string the_model_selected_message(const EditData &edit, const View &written, std::size_t model,
                                       const ModelAsset *asset) {
    return "the MODEL (not a bone) was selected: " + the_model_cell(edit, asset, model) +
           " is the model the selection stands on and the bone selection is cleared (selected_bone=" +
           std::to_string(written.selection().main_bone()) + ", selected_bones=[" +
           std::to_string(written.selection().bones.size()) +
           " bone(s)]) - the model row of the structure view is the model itself, and the viewport and the structure"
           " view look at that one cell; switching is not an edit, so the edit data and the undo stack did not move";
}

//   The attachment cell: attached, the viewport looks through the scene camera and the gestures write it; detached,
//   the framing is handed back to the editor camera seated on that same framing, so the picture does not jump.
AnswerWith<View> the_view_attachment_this_call_names(const Params &params, const EditData &edit, const View &view,
                                                     const session::EditStack &) {
    AnswerWith<View> answer;
    const std::string text = param_text(params, "attached");
    mmdm::Switch wanted = mmdm::Switch::Off;
    if (!text.empty() && !mmdm::parse_switch(text, &wanted))
        return keep_the_view(std::move(answer), view,
                             "attach_view: refusing: --attached takes " + mmdm::switch_expectation() + " (got '" +
                                 text + "'); nothing was done");
    const bool named = param_named(params, "attached");
    const bool was = view.attached();
    const bool now = named ? wanted == mmdm::Switch::On : !was;
    if (now == was) {
        const std::string message = std::string("attach view: the view is ") +
                                    (now ? "already attached" : "already detached") +
                                    " - nothing changed (attached=" + (now ? "true" : "false") + ")";
        return the_view_this_call_wrote(std::move(answer), view, message);
    }
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const values::SceneCamera scene = the_scene_camera_at(edit, view, frame);
    View next = session::write_the_view_attachment(view, now);
    if (!now)
        next = session::write_the_framing_handed_back(next, editor_camera_from(scene.camera));
    const std::string message =
        std::string("attach view: attached=") + (now ? "true" : "false") + " - the view now looks through " +
        (now ? ("the scene camera's own framing at frame " + std::to_string(frame) + " (source " + scene.source + ")")
             : ("the editor camera, seated on the scene camera's framing at frame " + std::to_string(frame) +
                " (source " + scene.source + ") so the picture does not jump")) +
        "; the mouse gestures write " +
        (now ? "the scene camera (they hold a candidate, Return lands one camera key)"
             : "the editor camera again (immediate, no key)") +
        ". Attaching itself wrote nothing: not one entry of the undo stack, not one byte of a project file";
    return the_view_this_call_wrote(std::move(answer), std::move(next), message);
}

//   The candidate pose thrown away: the candidate cell and the drag cells of the gesture go, and no key is written.
AnswerWith<View> the_candidate_pose_thrown_away(const Params &, const EditData &edit, const View &view,
                                                const session::EditStack &) {
    AnswerWith<View> answer;
    bind_the_assets(edit);
    const session::CurrentModel standing = the_current_model(edit, view);
    const ModelAsset *asset = standing.present ? the_asset_of(edit, standing.index) : nullptr;
    const std::size_t bones = the_candidate_bone_names(view, asset).size();
    const std::size_t morphs = the_candidate_morph_names(view).size();
    const bool camera = view.candidate().camera_at() != nullptr;
    View next = session::write_the_candidate(view, GestureOverride{});
    next = session::write_the_gesture(next, gizmo_detail::the_gesture_after_the_drag_let_go(view.gesture()));
    const std::string message =
        bones + morphs == 0 && !camera
            ? std::string("discard candidate pose: no candidate pose was held, so nothing changed - the frame already"
                          " shows the pose the keys put there")
            : ("discard candidate pose: the candidate pose of " + std::to_string(bones) + " bone(s) and " +
               std::to_string(morphs) + " morph weight(s)" +
               (camera ? std::string(" and the scene camera's candidate framing") : std::string()) +
               " was thrown away - nothing was written to the edit data, the undo stack did not move, and the picture"
               " is back on what the keys put there");
    return the_view_this_call_wrote(std::move(answer), std::move(next), message);
}

//   One navigation of the camera the view is looking through: free, that is the editor camera and the step is
//   immediate; attached, that is the scene camera and the step is held as a candidate until Return lands one key.
//   Neither branch writes a byte of the edit data.
AnswerWith<View> the_camera_this_call_moves(const Params &params, const EditData &edit, const View &view,
                                            const session::EditStack &) {
    AnswerWith<View> answer;
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    const std::string asked = param_text(params, "gesture");
    if (!mmdm::editor_camera_gesture_from(asked, &gesture))
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --gesture '" + asked + "' is not one of " +
                                 mmdm::editor_camera_gesture_names_text(" / ") + "; nothing was done");
    const std::string which = mmdm::editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = mmdm::editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_named(params, "dx");
    const bool has_dy = param_named(params, "dy");
    const bool has_steps = param_named(params, "steps");
    if (!wanted.dx && has_dx)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --dx belongs to orbit and to pan, and this is " + which +
                                 "; nothing was done");
    if (!wanted.dy && has_dy)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --dy belongs to orbit and to pan, and this is " + which +
                                 "; nothing was done");
    if (!wanted.steps && has_steps)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --steps belongs to zoom, and this is " + which +
                                 "; nothing was done");
    if (wanted.dx && !has_dx)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --gesture " + which +
                                 " needs --dx and --dy (the pixel delta that was dragged); nothing was done");
    if (wanted.dy && !has_dy)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --gesture " + which +
                                 " needs --dx and --dy (the pixel delta that was dragged); nothing was done");
    if (wanted.steps && !has_steps)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --gesture zoom needs --steps (the wheel notch count); nothing was"
                             " done");
    double dx = 0.0;
    double dy = 0.0;
    int steps = 0;
    std::string no_canvas;
    const ViewportSite canvas = the_canvas_a_call_names(params, "move_view", &no_canvas);
    if (!no_canvas.empty())
        return keep_the_view(std::move(answer), view, no_canvas);
    const int height = canvas.height;
    if (const std::string bad = param_number(params, "move_view", "dx", &dx); !bad.empty())
        return keep_the_view(std::move(answer), view, bad);
    if (const std::string bad = param_number(params, "move_view", "dy", &dy); !bad.empty())
        return keep_the_view(std::move(answer), view, bad);
    if (const std::string bad = param_integer(params, "move_view", "steps", &steps); !bad.empty())
        return keep_the_view(std::move(answer), view, bad);
    if (wanted.steps && steps == 0)
        return keep_the_view(std::move(answer), view,
                             "move_view: refusing: --steps 0 scrolls nowhere (a zero notch count is not a dolly);"
                             " nothing was done");
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const float the_dx = static_cast<float>(dx);
    const float the_dy = static_cast<float>(dy);
    if (view.attached()) {
        const CameraParameters before = the_scene_camera_at(edit, view, frame).camera;
        CameraParameters next = before;
        float world_per_pixel = 0.0f;
        switch (gesture) {
        case EditorCameraGesture::Orbit:
            next = values::scene_camera_orbit(before, the_dx, the_dy);
            break;
        case EditorCameraGesture::Pan: {
            const values::SceneCameraPan panned = values::scene_camera_pan(before, the_dx, the_dy, height);
            next = panned.camera;
            world_per_pixel = panned.world_per_pixel;
            break;
        }
        case EditorCameraGesture::Zoom:
            next = values::scene_camera_zoom(before, steps);
            break;
        }
        GestureOverride candidate = view.candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = next;
        candidate.put_camera(entry);
        const std::string message =
            std::string("view navigation (") + which + ", the view is attached to the scene camera): " +
            (gesture == EditorCameraGesture::Orbit
                 ? ("angle (" + io::vec3_text(before.angle) + ") -> (" + io::vec3_text(next.angle) + ") (" +
                    io::number_text(dx) + ", " + io::number_text(dy) +
                    " pixels; the eye turns about the camera's own look-at)")
             : gesture == EditorCameraGesture::Pan
                 ? ("look-at (" + io::vec3_text(before.look_at) + ") -> (" + io::vec3_text(next.look_at) + ") (" +
                    io::number_text(dx) + ", " + io::number_text(dy) +
                    " pixels; one pixel = " + io::number_text(world_per_pixel) + " MMD units)")
                 : ("distance " + io::number_text(before.distance) + " -> " + io::number_text(next.distance) +
                    " (scrolled " + std::to_string(steps) + " notches)")) +
            "; it is held as the gesture override on the scene camera (no key, no undo entry, nothing in a project"
            " file); Return lands this frame's framing as one camera key";
        return the_view_this_call_wrote(std::move(answer), session::write_the_candidate(view, candidate), message);
    }
    const bool was_active = view.editor_camera().active;
    EditorCamera editor =
        was_active ? view.editor_camera() : editor_camera_from(the_scene_camera_at(edit, view, frame).camera);
    EditorCameraStep step;
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        step = editor_camera_orbit(&editor, the_dx, the_dy);
        break;
    case EditorCameraGesture::Pan:
        step = editor_camera_pan(&editor, the_dx, the_dy, height);
        break;
    case EditorCameraGesture::Zoom:
        step = editor_camera_zoom(&editor, steps);
        break;
    }
    const std::string man = gesture == EditorCameraGesture::Pan    ? std::string("Shift+middle button")
                            : gesture == EditorCameraGesture::Zoom ? std::string("wheel")
                                                                   : std::string("middle button");
    const std::string message =
        std::string("view navigation (") + which + ", " + man + "): " +
        (gesture == EditorCameraGesture::Orbit
             ? ("yaw " + io::number_text(step.yaw_before) + " -> " + io::number_text(step.yaw_after) + ", pitch " +
                io::number_text(step.pitch_before) + " -> " + io::number_text(step.pitch_after) + " (" +
                io::number_text(dx) + ", " + io::number_text(dy) + " pixels)")
         : gesture == EditorCameraGesture::Pan
             ? ("pivot (" + io::vec3_text(step.pivot_before) + ") -> (" + io::vec3_text(step.pivot_after) + ") (" +
                io::number_text(dx) + ", " + io::number_text(dy) +
                " pixels; one pixel = " + io::number_text(step.world_per_pixel) + " MMD units)")
             : ("distance " + io::number_text(step.distance_before) + " -> " + io::number_text(step.distance_after) +
                " (scrolled " + std::to_string(steps) + " notches)")) +
        "; the free view's camera is the editor camera (" +
        (was_active ? std::string("the one this view already held")
                    : std::string("seated on the scene camera's "
                                  "framing of this frame")) +
        ") - the scene camera did not move by a single byte, and the export still uses it";
    return the_view_this_call_wrote(std::move(answer), session::write_the_editor_camera(view, editor), message);
}

//   The play cell: starting is refused while a gesture is still held, because the first beat walks the cursor off the
//   frame that gesture was started on and takes the drag away under the pointer. Stopping asks nothing.
AnswerWith<View> the_playback_this_call_turns(const Params &, const EditData &edit, const View &view,
                                              const session::EditStack &) {
    AnswerWith<View> answer;
    const bool was = view.playing();
    if (!was) {
        const std::string in_the_way = the_gesture_in_the_way(edit, view);
        if (!in_the_way.empty())
            return keep_the_view(std::move(answer), view,
                                 "play_pause: the playback cannot start: " + in_the_way +
                                     " - a beat walks the cursor off the frame the gesture was started on, so the"
                                     " gesture would be taken away under the pointer; finish the drag (Return writes"
                                     " it, Esc drops it) or let go of the pointer first; nothing was done and the"
                                     " playback is still stopped");
    }
    const std::string message =
        std::string("play_pause: the playback ") + (was ? "is stopped" : "runs") + " (it was " +
        (was ? "running" : "stopped") + "; the cursor stands on frame " +
        std::to_string(the_display_frame(edit, view)) +
        "). The beat that walks it is the window's own fact and not this call; what this call wrote is the view's one"
        " cell, so it is not an undo entry and not a byte of a project file";
    return the_view_this_call_wrote(std::move(answer), session::write_the_playback(view, !was), message);
}

//   One bone by index: the selection is one model's, so a call that names another model first puts the selection there
//   and then clicks the bone in it.
AnswerWith<View> the_bone_this_call_names(const Params &params, const EditData &edit, const View &view,
                                          const session::EditStack &) {
    AnswerWith<View> answer;
    int index = 0;
    if (const std::string bad = param_integer(params, "select_bone", "index", &index); !bad.empty())
        return keep_the_view(std::move(answer), view, bad);
    if (index < 0)
        return keep_the_view(std::move(answer), view,
                             "operator 'select_bone': refusing: --index must be a non-negative integer (got '" +
                                 param_text(params, "index") + "'); nothing was done");
    if (edit.models() == 0)
        return keep_the_view(std::move(answer), view,
                             "selected bone #" + std::to_string(index) +
                                 ": this scene holds no model (a selection is a bone index of one model), so there is"
                                 " nothing here to select a bone of - add a model first");
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal))
        return keep_the_view(std::move(answer), view, "select_bone: refusing: " + refusal + "; nothing was done");
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr)
        return keep_the_view(std::move(answer), view,
                             "selected bone #" + std::to_string(index) + ": the model at position " +
                                 std::to_string(model) +
                                 " names no file this session parsed, so there is no skeleton to select a bone of;"
                                 " nothing was done");
    const int bones = static_cast<int>(asset->skeleton.bones.size());
    if (index >= bones)
        return keep_the_view(std::move(answer), view,
                             "selected bone #" + std::to_string(index) + ": this model has only " +
                                 std::to_string(bones) + " bones (legal indices 0.." + std::to_string(bones - 1) +
                                 ") - an out of range index must not be silently clamped");
    Selection next = the_selection_on_the_row_model(edit, view.selection(), static_cast<int>(model));
    next = session::the_selection_after_a_bone_click(next, static_cast<BoneIndex>(index), SelectMode::Replace);
    const View written = session::write_the_selection(view, next);
    return the_view_this_call_wrote(std::move(answer), written,
                                    the_bone_selected_message(edit, written, asset, model, index, SelectMode::Replace));
}

//   One key by row and frame: the key set takes it in, which is what the key-writing calls act on, and the cursor
//   stays where it stands - a pick is not a move, the same as a press on a diamond in the time view. The mode says how
//   this one key changes the set; a block of keys is the caller's own business, added key by key.
AnswerWith<View> the_key_this_call_names(const Params &params, const EditData &edit, const View &view,
                                         const session::EditStack &) {
    AnswerWith<View> answer;
    values::RowIdentity identity;
    const std::string text = param_text(params, "row");
    if (!values::parse_row_identity(text, &identity))
        return keep_the_view(std::move(answer), view,
                             "select_key: refusing: '" + text + "' is not a row identity (" +
                                 values::row_identity_syntax_text() + "); nothing was done");
    int frame = 0;
    if (const std::string bad = param_integer(params, "select_key", "frame", &frame); !bad.empty())
        return keep_the_view(std::move(answer), view, bad);
    const std::string asked = identity.text();
    const values::RowModel &rows = the_rows_of(edit);
    const values::Row *found = values::find_row(rows, identity);
    if (found == nullptr)
        return keep_the_view(std::move(answer), view,
                             "select_key: refusing: there is no row '" + asked +
                                 "' in this session's row model;"
                                 " nothing was done");
    if (identity.kind == values::RowKind::Model || identity.kind == values::RowKind::Group)
        return keep_the_view(std::move(answer), view,
                             "select_key: refusing: the row '" + asked +
                                 "' is an aggregate row (the model row and the display-frame groups stand for every"
                                 " key below them), so a diamond on it means 'this frame has keys', not 'this key':"
                                 " it stands for no key of its own, so none is selected here; nothing was done");
    if (!values::row_holds_a_key(*found, frame))
        return keep_the_view(std::move(answer), view,
                             "select_key: refusing: the row '" + asked + "' has no key at frame " +
                                 std::to_string(frame) + " (its keys are on " +
                                 std::to_string(found->key_frames.size()) + " frame(s)); nothing was done");
    values::SelectMode mode = values::SelectMode::Replace;
    const std::string mode_text = param_text(params, "mode");
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_the_view(std::move(answer), view,
                             "select_key: refusing: --mode must be one of " + values::select_mode_list() + " (got '" +
                                 mode_text + "'); nothing was done");
    const session::SelectedKey clicked{asked, static_cast<FrameIndex>(frame)};
    const std::vector<session::SelectedKey> one(1, clicked);
    const Selection next = session::the_selection_after_a_key_click(view.selection(), clicked, one, mode, false);
    const View written = session::write_the_selection(view, next);
    const std::string message =
        "select_key: the key the row '" + asked + "' holds at frame " + std::to_string(frame) +
        " was selected with mode " + values::select_mode_name(mode) + ": the key selection holds " +
        std::to_string(next.keys.keys.size()) +
        (next.keys.keys.size() == 1 ? " key, and it is the main one" : " keys, and the last clicked is the main one") +
        "; the cursor stays on frame " + std::to_string(the_display_frame(edit, view)) +
        " because picking a key is not moving the frame (the frame moves on the calls that name a frame: the ruler,"
        " the frame box, the playback); the selection is the view's own: no undo entry, not a byte of a project"
        " file; the edit data and the history are the ones this session already had";
    return the_view_this_call_wrote(std::move(answer), written, message);
}

//   The key set and the anchor it extends from, gone in one write: a key set is a set, so emptying it is one call and
//   not one remove per key. Every other mark of the selection stays, and so does the cursor, because a pick is not a
//   move.
AnswerWith<View> the_key_set_this_call_empties(const Params &, const EditData &edit, const View &view,
                                               const session::EditStack &) {
    AnswerWith<View> answer;
    const std::size_t held = view.selection().keys.keys.size();
    const Selection next = session::the_keys_cleared(view.selection());
    const View written = session::write_the_selection(view, next);
    const std::string message =
        "clear_key_selection: the key selection went from " + std::to_string(held) +
        " key(s) to none, and the anchor a"
        " shift click extends from went with it; the cursor stays on frame " +
        std::to_string(the_display_frame(edit, view)) +
        ", and the bones, the controller, the morphs, the scene camera and the model the selection stands on are the"
        " ones this session already had. A key set is not an edit: no undo entry, not a byte of a project file";
    return the_view_this_call_wrote(std::move(answer), written, message);
}

//   The model itself and no bone: the selection keeps the model it stands on and every mark goes.
AnswerWith<View> the_model_the_selection_stands_on(const Params &, const EditData &edit, const View &view,
                                                   const session::EditStack &) {
    AnswerWith<View> answer;
    if (edit.models() == 0)
        return keep_the_view(std::move(answer), view,
                             "select model: this scene holds no model, so there is no model row to select");
    const session::CurrentModel standing = the_current_model(edit, view);
    if (!standing.present)
        return keep_the_view(std::move(answer), view,
                             "select model: the selection stands on no model of this scene (the scene holds " +
                                 std::to_string(edit.models()) +
                                 " model instance(s)), so there is no model row under it to select; nothing was"
                                 " done");
    bind_the_assets(edit);
    const View written = session::write_the_selection(view, session::the_selection_cleared(view.selection()));
    return the_view_this_call_wrote(
        std::move(answer), written,
        the_model_selected_message(edit, written, standing.index, the_asset_of(edit, standing.index)));
}

//   One row of the row model: a model row selects the model itself, a bone or an ik row selects that bone, a morph, a
//   controller and the camera row select themselves, and a group row stands for no selection at all.
AnswerWith<View> the_row_this_call_names(const Params &params, const EditData &edit, const View &view,
                                         const session::EditStack &) {
    AnswerWith<View> answer;
    values::RowIdentity identity;
    const std::string text = param_text(params, "row");
    if (!values::parse_row_identity(text, &identity))
        return keep_the_view(std::move(answer), view,
                             "select_row: refusing: --row '" + text + "' is not a row identity (" +
                                 values::row_identity_syntax_text() + "); nothing was done");
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text = param_text(params, "mode");
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_the_view(std::move(answer), view,
                             "select_row: refusing: --mode must be one of " + values::select_mode_list() + " (got '" +
                                 mode_text + "'); nothing was done");
    const std::string asked = identity.text();
    const values::RowModel &rows = the_rows_of(edit);
    const values::Row *found = values::find_row(rows, identity);
    if (found == nullptr)
        return keep_the_view(std::move(answer), view,
                             "select_row: refusing: there is no row '" + asked +
                                 "' in this session's row model (it has " + std::to_string(rows.rows.size()) +
                                 " row(s): the camera lane's row, one root row per model, one row per display-frame"
                                 " group, one ungrouped group, the morph categories, one row per ik bone, plus the"
                                 " bones and morphs under those groups); nothing was done");
    bind_the_assets(edit);
    const values::RowKind kind = found->identity.kind;
    const session::CurrentModel standing = the_current_model(edit, view);
    const bool a_model_object = kind == values::RowKind::Bone || kind == values::RowKind::Ik ||
                                kind == values::RowKind::Morph || kind == values::RowKind::Controller;
    const int row_model = found->identity.model;
    if (a_model_object && standing.present && row_model != static_cast<int>(standing.index) &&
        mode != SelectMode::Replace)
        return keep_the_view(std::move(answer), view,
                             "select_row: refusing: the row '" + asked + "' belongs to model " +
                                 std::to_string(row_model) + " and the selection stands on model " +
                                 std::to_string(standing.index) +
                                 ": Ctrl (add) and Shift (extend) across models are refused because the selection is"
                                 " one model's; neither the selection nor the current model moved; nothing was done");
    switch (kind) {
    case values::RowKind::Model: {
        if (row_model < 0 || static_cast<std::size_t>(row_model) >= edit.models())
            return keep_the_view(std::move(answer), view,
                                 "select_row: refusing: this scene holds no model at position " +
                                     std::to_string(row_model) + "; nothing was done");
        const std::size_t model = static_cast<std::size_t>(row_model);
        const View written =
            session::write_the_selection(view, the_selection_on_the_row_model(edit, view.selection(), row_model));
        return the_view_this_call_wrote(std::move(answer), written,
                                        the_model_selected_message(edit, written, model, the_asset_of(edit, model)));
    }
    case values::RowKind::Group:
        return keep_the_view(std::move(answer), view,
                             "select_row: the row '" + asked +
                                 "' is a group: a group row only expands or collapses in the structure view and the"
                                 " selection is unchanged; nothing was done");
    case values::RowKind::Bone:
    case values::RowKind::Ik: {
        const std::size_t model = static_cast<std::size_t>(row_model);
        Selection next = the_selection_on_the_row_model(edit, view.selection(), row_model);
        next = session::the_selection_after_a_bone_click(next, static_cast<BoneIndex>(found->identity.index), mode);
        const View written = session::write_the_selection(view, next);
        return the_view_this_call_wrote(
            std::move(answer), written,
            the_bone_selected_message(edit, written, the_asset_of(edit, model), model, found->identity.index, mode));
    }
    case values::RowKind::Morph: {
        Selection next = the_selection_on_the_row_model(edit, view.selection(), row_model);
        next = session::the_selection_after_a_morph_click(next, found->name, mode);
        const View written = session::write_the_selection(view, next);
        const std::string message =
            "select_row: the row '" + asked + "' is the morph '" + found->name + "' (mode " +
            values::select_mode_name(mode) + "): the selection holds " +
            std::to_string(written.selection().morphs.size()) +
            " morph(s), and its main one (the one the properties panel shows the weight of) is '" +
            written.selection().main_morph() +
            "'. A morph is not a bone: the bone group and the model are not selected, and the weight this morph has on"
            " this frame is the number that panel shows; nothing was written to the edit data";
        return the_view_this_call_wrote(std::move(answer), written, message);
    }
    case values::RowKind::Controller: {
        Selection next = the_selection_on_the_row_model(edit, view.selection(), row_model);
        next = session::the_selection_after_a_controller_click(next, found->name, mode);
        const View written = session::write_the_selection(view, next);
        const std::string message =
            "select_row: the row '" + asked + "' is the controller '" + found->name +
            "' (a name, not a bone): it is the selection and the chain it drives is solved by the evaluator, so the"
            " picture shows where that controller puts the chain; nothing was written to the edit data";
        return the_view_this_call_wrote(std::move(answer), written, message);
    }
    case values::RowKind::Camera: {
        const View written =
            session::write_the_selection(view, session::the_selection_after_a_camera_click(view.selection(), mode));
        const std::string message =
            "select_row: the row '" + asked + "' is the scene camera (mode " + values::select_mode_name(mode) +
            "): the selection is the camera (selected_camera=" +
            (written.selection().on_the_scene_camera ? "true" : "false") +
            ", selected_bone=" + std::to_string(written.selection().main_bone()) + ", selected_bones=[" +
            std::to_string(written.selection().bones.size()) +
            " bone(s)]) - the camera is one per scene, it is not a bone of any model and not a member of the model"
            " pool, so the bone group, the controller and the morph group are all empty while it is the selection;"
            " nothing was written to the edit data";
        return the_view_this_call_wrote(std::move(answer), written, message);
    }
    }
    return keep_the_view(std::move(answer), view,
                         "select_row: refusing: the row '" + asked +
                             "' stands for no selection of this session;"
                             " nothing was done");
}

//   Which preview this session is in: one cell of the view. The world's start point is derived from that cell by the
//   layer that walks a world, so this call answers the cell and no world.
AnswerWith<View> the_preview_this_call_names(const Params &params, const EditData &, const View &view,
                                             const session::EditStack &) {
    AnswerWith<View> answer;
    const std::string name = param_text(params, "name");
    if (name != session::kPreviewExport && name != session::kPreviewRealTime)
        return keep_the_view(std::move(answer), view,
                             "set_preview: '" + name + "' is not one of the two previews ('" + session::kPreviewExport +
                                 "' / '" + session::kPreviewRealTime +
                                 "') (an unknown name is refused by name; it never falls back to the default) -"
                                 " nothing was done and the cell is STILL '" +
                                 view.preview() +
                                 "' (the two must agree: a cell that says one thing while the world"
                                 " is the other is exactly what must not happen).");
    const std::string before = view.preview();
    const std::string message =
        "set_preview: this session is now in the '" + name + "' preview (was '" + before +
        "') - it is NOT an edit: no undo-stack entry, no dirty flag, and the cell does not travel with a project"
        " file; the world's start point follows this cell ('" +
        session::kPreviewExport +
        "' replays from the start"
        " frame, '" +
        session::kPreviewRealTime +
        "' carries on from where it stands), and a world is the walking"
        " layer's and not this one's";
    return the_view_this_call_wrote(std::move(answer), session::write_the_preview(view, name), message);
}

//   One panel shown or hidden: the target is the target, so asking for the state a panel already has changes nothing
//   and is not an error, and a name outside the closed set is refused by name instead of guessed.
AnswerWith<View> the_panel_this_call_puts_in_place(const Params &params, const EditData &, const View &view,
                                                   const session::EditStack &) {
    AnswerWith<View> answer;
    AppPanel panel = AppPanel::Viewport;
    const std::string which = param_text(params, "panel");
    if (!session::app_panel_from_name(which, &panel))
        return keep_the_view(std::move(answer), view,
                             "switch_panel: refusing: --panel '" + which + "' is not one of " +
                                 session::app_panel_names_text(" / ") + "; nothing was done");
    mmdm::Switch value = mmdm::Switch::Off;
    if (!mmdm::parse_switch(param_text(params, "on"), &value))
        return keep_the_view(std::move(answer), view,
                             "switch_panel: refusing: --on takes " + mmdm::switch_expectation() + " (got '" +
                                 param_text(params, "on") + "'); nothing was done");
    AppViewFlags panels = view.panels();
    bool *flag = session::the_panel_cell(&panels, panel);
    if (flag == nullptr)
        return keep_the_view(std::move(answer), view,
                             "view " + io::quote(session::app_panel_name(panel)) +
                                 " has no cell in this session (that is a defect, not a typo)");
    *flag = value == mmdm::Switch::On;
    const bool on = *flag;
    const std::string message = "view " + io::quote(session::app_panel_name(panel)) + " -> " + (on ? "on" : "off") +
                                " (the panel is " + (on ? "shown" : "hidden") + "); the panel cells are " +
                                session::the_view_flags_text(view.panels()) + " before this call and " +
                                session::the_view_flags_text(panels) + " now";
    return the_view_this_call_wrote(std::move(answer), session::write_the_panels(view, panels), message);
}

//   The four display switches: the handles over the selected bone, the world grid, the three world axes and the overlay
//   layer (the selected model's bone markers together with the scene camera's gizmo). They are one cell of the view, so
//   they are written through that cell's door; the answer says all four as they now stand, and a call that names none of
//   them is refused rather than counted as a press.
AnswerWith<View> the_display_this_call_shows(const Params &params, const EditData &, const View &view,
                                             const session::EditStack &) {
    AnswerWith<View> answer;
    cpu_render::DisplayOptions wanted = view.display();
    bool overlay = view.overlay();
    bool named = false;
    mmdm::Switch value = mmdm::Switch::On;
    if (a_named_switch(params, "gizmo", &value)) {
        wanted.gizmo = value == mmdm::Switch::On;
        named = true;
    }
    if (a_named_switch(params, "grid", &value)) {
        wanted.grid = value == mmdm::Switch::On;
        named = true;
    }
    if (a_named_switch(params, "axes", &value)) {
        wanted.axes = value == mmdm::Switch::On;
        named = true;
    }
    if (a_named_switch(params, "overlay", &value)) {
        overlay = value == mmdm::Switch::On;
        named = true;
    }
    if (!named)
        return keep_the_view(std::move(answer), view,
                             "render_display: refusing: it has to name at least one of --gizmo / --grid / --axes /"
                             " --overlay (a call that changes nothing is refused rather than counted as a press);"
                             " nothing was done");
    const auto on_off = [](bool cell) { return std::string(cell ? "on" : "off"); };
    const std::string message = "display: gizmo=" + on_off(wanted.gizmo) + " grid=" + on_off(wanted.grid) +
                                " axes=" + on_off(wanted.axes) + " overlay=" + on_off(overlay) +
                                "; this call wrote the view and nothing else: not one entry of the undo stack, not one"
                                " byte of a project file";
    return the_view_this_call_wrote(std::move(answer), session::write_the_display(view, wanted, overlay), message);
}

using AttachViewWrite = decltype(&the_view_attachment_this_call_names);
using DiscardCandidateWrite = decltype(&the_candidate_pose_thrown_away);
using MoveViewWrite = decltype(&the_camera_this_call_moves);
using PlayPauseWrite = decltype(&the_playback_this_call_turns);
using SelectBoneWrite = decltype(&the_bone_this_call_names);
using ClearKeySelectionWrite = decltype(&the_key_set_this_call_empties);
using SelectKeyWrite = decltype(&the_key_this_call_names);
using SelectModelWrite = decltype(&the_model_the_selection_stands_on);
using SelectRowWrite = decltype(&the_row_this_call_names);
using SetPreviewWrite = decltype(&the_preview_this_call_names);
using SwitchPanelWrite = decltype(&the_panel_this_call_puts_in_place);
using RenderDisplayWrite = decltype(&the_display_this_call_shows);

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of the ten writes the view alone, and none of them touches a cell of this layer's state.
static_assert(writes_of_the_implementation<AttachViewWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<DiscardCandidateWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<MoveViewWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<PlayPauseWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SelectBoneWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<ClearKeySelectionWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SelectKeyWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SelectModelWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SelectRowWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SetPreviewWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<SwitchPanelWrite> == Writes{false, true, false});
static_assert(writes_of_the_implementation<RenderDisplayWrite> == Writes{false, true, false});

static_assert(!touches_the_state_of_the_implementation<AttachViewWrite>);
static_assert(!touches_the_state_of_the_implementation<DiscardCandidateWrite>);
static_assert(!touches_the_state_of_the_implementation<MoveViewWrite>);
static_assert(!touches_the_state_of_the_implementation<PlayPauseWrite>);
static_assert(!touches_the_state_of_the_implementation<SelectBoneWrite>);
static_assert(!touches_the_state_of_the_implementation<ClearKeySelectionWrite>);
static_assert(!touches_the_state_of_the_implementation<SelectKeyWrite>);
static_assert(!touches_the_state_of_the_implementation<SelectModelWrite>);
static_assert(!touches_the_state_of_the_implementation<SelectRowWrite>);
static_assert(!touches_the_state_of_the_implementation<SetPreviewWrite>);
static_assert(!touches_the_state_of_the_implementation<SwitchPanelWrite>);
static_assert(!touches_the_state_of_the_implementation<RenderDisplayWrite>);

template <class Implementation>
Operator a_view_write(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_view_writes() {
    Operator preview = a_view_write("set_preview", OperatorVisibility::Visible, the_preview_this_call_names);
    preview.summary =
        "set which preview this session is in: set_preview(name). Export is bit-for-bit reproducible and is what"
        " delivery and criteria read; real-time is the one you look at, it keeps going and is not reproducible. It is"
        " one cell of the view and not an edit: no undo-stack entry, no dirty flag, and the cell does not travel with a"
        " project file; the world's start point is derived from this cell by the layer that walks a world";
    preview.params = {OperatorParam{"name", true,
                                    "which preview this session is in: export (bit-for-bit reproducible, what delivery"
                                    " and criteria read) or real-time (the one you look at, it keeps going and is not"
                                    " reproducible); a name outside the two is refused by name instead of guessed",
                                    std::string(session::kPreviewExport) + "," + session::kPreviewRealTime,
                                    ParamType::Text, false}};
    add_operator(preview);

    Operator attach = a_view_write("attach_view", OperatorVisibility::Visible, the_view_attachment_this_call_names);
    attach.summary =
        "attach the preview view to the scene camera, or let it go: attach_view(attached). Attached, the viewport draws"
        " what the scene camera frames at this frame and the three mouse gestures write that camera - holding a"
        " candidate until Return lands one camera key; detached, the framing is handed back to the editor camera"
        " without a jump. Attaching itself is not an edit: not one entry of the undo stack, not one byte of a project"
        " file; what it changes is which camera those gestures write";
    attach.params = {OperatorParam{"attached", false,
                                   "on = the viewport looks through the scene camera's framing of this frame and the"
                                   " mouse gestures write it, off = it goes back to the editor camera seated on that"
                                   " same framing; not naming it turns the cell around",
                                   "", ParamType::Switch, false}};
    add_operator(attach);

    Operator discard =
        a_view_write("discard_candidate_pose", OperatorVisibility::Internal, the_candidate_pose_thrown_away);
    discard.summary =
        "throw away the candidate pose a drag or a numeric field is holding: no key is written, the undo stack does not"
        " move, and the frame goes back to the pose the keys put there. With no candidate pose held it says so and"
        " changes nothing";
    add_operator(discard);

    Operator move = a_view_write("move_view", OperatorVisibility::Visible, the_camera_this_call_moves);
    move.summary =
        "move the camera the view is looking through by one navigation and say what it did: move_view(width, height,"
        " gesture, dx, dy, steps). The canvas is the pair the caller names, because a pan is measured in pixels. Free, that is the editor camera and the gesture is a way of looking, immediate - not one entry of the"
        " undo stack, not one byte of a project file; attached, that is the scene camera and the gesture is held as a"
        " candidate until Return lands that frame's whole camera key. Both turn the same way and neither stops at a"
        " bound; a dolly passes through the look-at";
    move.params = {
        OperatorParam{"width", false, the_width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, the_height_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"gesture", true,
                      "which navigation this is (the values cell lists the three); the pixel delta belongs to orbit and"
                      " to pan and the wheel notches belong to zoom",
                      mmdm::editor_camera_gesture_names_text(","), ParamType::Text, false},
        OperatorParam{"dx", false,
                      "the horizontal pixel delta of an orbit or a pan (those two gestures only: it is refused by name"
                      " for zoom)",
                      "", ParamType::Number, false},
        OperatorParam{
            "dy", false,
            "the vertical pixel delta of an orbit or a pan (those two gestures only: it is refused by name for"
            " zoom)",
            "", ParamType::Number, false},
        OperatorParam{"steps", false,
                      "the wheel notch count of a zoom (that gesture only, and it may be negative: down scrolled ="
                      " further away; it is refused by name for orbit and pan)",
                      "", ParamType::Integer, false},
    };
    add_operator(move);

    Operator playback = a_view_write("play_pause", OperatorVisibility::Visible, the_playback_this_call_turns);
    playback.summary =
        "start or stop the playback: one cell of the view, written here. The View menu row, the P key and the"
        " timeline's play button all land on this one operator, and so does a script. It writes no edit data, so it is"
        " not an undo entry and not one byte of a project file; a beat is the window's own fact and is not this call."
        " Starting is refused by name while a gesture is still held: a beat would walk the cursor off the frame the"
        " gesture was started on and take the drag away under the pointer";
    add_operator(playback);

    Operator bone = a_view_write("select_bone", OperatorVisibility::Visible, the_bone_this_call_names);
    bone.summary =
        "select a bone by index: select_bone(index, model). The selection is a set of bones in the order they were"
        " clicked, and the last one is the main selection (the one the handle is drawn over and the properties panel"
        " shows). It is the view's own: no undo entry, not a byte of a project file, and an index the skeleton does not"
        " carry is refused by name instead of clamped";
    bone.params = {
        OperatorParam{"index", true, "the bone index to select, as a whole number (0 is the first bone in the model)",
                      "", ParamType::Integer, false},
        OperatorParam{"model", false,
                      "which model the bone belongs to, by the identity the readings report (#3); left out means the"
                      " model the selection stands on. A position is not an identity, so a number without the #, or one"
                      " no model of this scene carries, is refused by name",
                      "", ParamType::Text, false}};
    add_operator(bone);

    Operator key = a_view_write("select_key", OperatorVisibility::Visible, the_key_this_call_names);
    key.summary =
        "select the key that row holds at that frame and leave the cursor where it stands: select_key(row, frame,"
        " mode). A pick is one rule whichever door asks for it - what a gesture answers is what it saw, a script"
        " decides which keys that makes selected, and this is the one call that writes the decision: a click on a"
        " diamond in the time view ends here, and none of them moves the playhead, because the frame moves on the calls"
        " that name a frame. The selected keys are the view's own (no undo entry, not a byte of a project file), and"
        " they are what the key-writing calls act on. The mode says how this one key changes the set: replace clears"
        " it and selects this key, add puts it in (an existing copy moves to the main place and is not doubled), remove"
        " takes it out. One key a call, and no block: a range of keys is the caller's own set to work out and add key"
        " by key, so a hundred keys are a hundred calls";
    key.params = {
        OperatorParam{"row", true,
                      "the row the key belongs to, by the identity the row model gives it (bone:<bone index>,"
                      " ik:<bone index>, morph:<index>, camera:0). The model row and the display-frame groups are"
                      " aggregates: a diamond on them says 'this frame has keys' and is refused here",
                      "", ParamType::Text, false},
        OperatorParam{"frame", true,
                      "the frame the key stands on, as a whole number; the row has to have a key on exactly that frame."
                      " The number says which key this is, not where the cursor goes",
                      "", ParamType::Integer, false},
        OperatorParam{"mode", false,
                      "how this one key changes the key set: replace clears the set and selects this key, add puts it"
                      " into the set (an existing copy moves to the main place and is not doubled), remove takes it"
                      " out. The default is replace",
                      values::select_mode_list(), ParamType::Text, false}};
    add_operator(key);

    Operator clear = a_view_write("clear_key_selection", OperatorVisibility::Visible, the_key_set_this_call_empties);
    clear.summary =
        "empty the time view's key selection: clear_key_selection(). A key set is a set, so emptying it is one call and"
        " not one remove per key: the set goes and the anchor a shift click extends from goes with it. The bones, the"
        " controller, the morphs, the scene camera and the model the selection stands on do not move, and neither does"
        " the cursor; a selection is not an edit, so no undo entry is written and not one byte of a project file";
    add_operator(clear);

    Operator model = a_view_write("select_model", OperatorVisibility::Visible, the_model_the_selection_stands_on);
    model.summary =
        "select the model itself (no bone): select_model. The bone items are cleared and the current model stays where"
        " it is (cancelling a selection never changes the model you stand on). It is the view's own: no undo entry, not"
        " a byte of a project file";
    add_operator(model);

    Operator row = a_view_write("select_row", OperatorVisibility::Visible, the_row_this_call_names);
    row.summary =
        "select what one row of the row model stands for: the bone, the morph, the controller, the model or the scene"
        " camera: select_row(row, mode). The selection is a set of bones in the order they were clicked, and the last"
        " one is the main selection. It is the view's own (no undo entry, not a byte of a project file); a row that"
        " stands for no selection - a group row - is refused by name instead of clearing it";
    row.params = {
        OperatorParam{
            "row", true,
            "the row to select, by the identity the row model gives it (bone:<bone index>, ik:<bone index>,"
            " morph:<index>, camera:0, model:<model>). A group row stands for no selection in this session and"
            " is refused by name",
            "", ParamType::Text, false},
        OperatorParam{
            "mode", false,
            "how this click changes the selection: replace clears the set and selects this one, add puts it"
            " into the set (the last one clicked becomes the main selection), remove takes it out. The default"
            " is replace",
            values::select_mode_list(), ParamType::Text, false}};
    add_operator(row);

    Operator panel = a_view_write("switch_panel", OperatorVisibility::Visible, the_panel_this_call_puts_in_place);
    panel.summary =
        "show or hide one panel by its name: switch_panel(panel, on). The second argument is the state the panel ends"
        " in and not a change: on shows it, off hides it, and asking for the state it already has changes nothing and"
        " is not an error; a panel name outside the closed set is refused by name instead of guessed. It changes a way"
        " of looking and not the edit data: not one entry of the undo stack, not one byte of a project file";
    panel.params = {
        OperatorParam{"panel", true, "which panel this is about (the values cell lists the cells a panel can be)",
                      session::app_panel_names_text(","), ParamType::Text, false},
        OperatorParam{"on", true,
                      "on = show that panel, off = hide it - the target, not a change: asking for the state it already"
                      " has is not an error",
                      "", ParamType::Switch, false}};
    add_operator(panel);

    Operator display = a_view_write("render_display", OperatorVisibility::Visible, the_display_this_call_shows);
    display.summary =
        "switch the four display switches a drawn frame goes through: the handles over the selected bone, the world"
        " grid, the world axes and the overlay layer (the bone markers of the selected model and the scene camera's"
        " gizmo; the gpu renderer draws that one): render_display(gizmo, grid, axes, overlay), where naming none of"
        " them is refused. It changes a way of looking, not the edit data: not one entry of the undo stack, not one"
        " byte of the project file";
    display.params = {
        OperatorParam{"gizmo", false,
                      "on = draw the handles over the selected bone, off = leave them out, and not naming it leaves the"
                      " switch as it is; name at least one of the four",
                      "", ParamType::Switch},
        OperatorParam{"grid", false,
                      "on = draw the world grid, off = leave it out, and not naming it leaves the switch as it is; name"
                      " at least one of the four",
                      "", ParamType::Switch},
        OperatorParam{"axes", false,
                      "on = draw the three world axes (red x, green y, blue z), off = leave them out, and not naming it"
                      " leaves the switch as it is; name at least one of the four",
                      "", ParamType::Switch},
        OperatorParam{
            "overlay", false,
            "on = draw the overlay layer of the selected model (one bone marker per bone - a circle for a bone"
            " that cannot translate, a square for one that can, both facing the camera - a line to each child"
            " and the IK bone's gap filled - together with the scene camera's gizmo, the frustum at its eye"
            " and the gaze dot at its look-at), off = leave both out (it is off unless somebody names it), and"
            " not naming it leaves the switch as it is; the gpu renderer draws it, the cpu renderer does not;"
            " name at least one of the four",
            "", ParamType::Switch}};
    add_operator(display);
}

}
}
