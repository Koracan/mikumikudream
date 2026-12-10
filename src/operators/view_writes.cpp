#include "operators/view_writes.h"

#include "core/display_options.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/switch.h"
#include "cpu_render/renderer_registry.h"
#include "operators/answer.h"
#include "operators/camera_family.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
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
#include "core/text_builder.h"
#include "session/view.h"
#include "session/view_write.h"

#include <cstddef>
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
AnswerWith<View> keep_view(AnswerWith<View> answer, const View &view, const TextBuilder &why) {
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

AnswerWith<View> view_this_call_wrote(AnswerWith<View> answer, View next) {
    answer.view() = std::move(next);
    return answer;
}

//   What a playback would take away from under the pointer: the drag that is still held open, or the candidate pose a
//   gesture still holds. Both live in the view, so this question is answered off the view and not off a counter.
bool gesture_in_way(const EditData &edit, const View &view, TextBuilder *what) {
    const bool dragging = view.gesture().dragging;
    const bool holds = view.candidate().holds();
    if (!dragging && !holds)
        return false;
    what->literal(dragging ? "a drag is still held open (the pointer has not let go; "
                           : "a gesture still holds a candidate pose that has not been written to a key (");
    bind_assets(edit);
    const session::CurrentModel standing = current_model(edit, view);
    const ModelAsset *asset = standing.present ? asset_of(edit, standing.index) : nullptr;
    const std::vector<std::string> bones = candidate_bone_names(view, asset);
    const std::vector<std::string> morphs = candidate_morph_names(view);
    bool named = false;
    if (!bones.empty()) {
        what->literal("bone(s) '");
        for (std::size_t i = 0; i < bones.size(); i++) {
            if (i != 0)
                what->literal("', '");
            what->literal(bones[i]);
        }
        what->literal("'");
        named = true;
    }
    if (!morphs.empty()) {
        what->literal(named ? ", '" : "morph weight(s) '");
        for (std::size_t i = 0; i < morphs.size(); i++) {
            if (i != 0)
                what->literal("', '");
            what->literal(morphs[i]);
        }
        what->literal("'");
        named = true;
    }
    if (named)
        what->literal(" held on frame ").integer(display_frame(edit, view));
    else
        what->literal("the gesture was opened on frame ").integer(display_frame(edit, view));
    what->literal(")");
    return true;
}

//   The selection landed on one model: a selection is one model's, so naming another model's row first puts the
//   selection there and then marks the row itself.
Selection selection_on_row_model(const EditData &edit, const Selection &old, int model) {
    const int identity = model_identity_at(edit, static_cast<std::size_t>(model));
    if (old.model_identity == identity)
        return old;
    return session::selection_on_model(old, identity);
}

//   Whether this call moved the view it was handed: a call that lands the value it came in with wrote nothing, and the
//   view's own identity is what says so.
void write_view_change(OperatorData data, bool changed) { data.key(changed ? "written" : "no_op").truth(true); }

//   The selection's own cells: the model it stands on, the bones and the morphs it holds (by their names, with the
//   counts beside them), the controller, the scene camera and the keys a pick put in. The names are the asset's, so a
//   selection read against no asset writes the cells empty rather than guessing.
void write_selection_data(OperatorData data, const View &written, const ModelAsset *asset) {
    const Selection &selection = written.selection();
    data.key("model").text(selection.model_identity == 0 ? std::string()
                                                         : model_identity_text(selection.model_identity));
    const std::vector<std::string> bones = selected_bone_names(written, asset);
    data.key("bones").begin_array();
    for (const std::string &name : bones)
        data.text(name);
    data.end_array();
    data.key("bone_count").integer(static_cast<long long>(bones.size()));
    data.key("main_bone").integer(selection.main_bone());
    data.key("main_bone_name").text(main_bone_name(written, asset));
    data.key("morphs").begin_array();
    selection.morphs.for_each([&data](const std::string &name) { data.text(name); });
    data.end_array();
    data.key("morph_count").integer(static_cast<long long>(selection.morphs.size()));
    data.key("main_morph").text(selection.main_morph());
    data.key("controller").text(selection.controller);
    data.key("camera").truth(selection.on_scene_camera);
    data.key("keys").integer(static_cast<long long>(selection.keys.keys.size()));
}

//   The attachment cell: which camera the viewport looks through, and the framing it was handed when it let go of the
//   scene camera. A view that already stood where the call asks it to stand writes no_op and no frame.
void write_attachment_data(OperatorData data, bool attached, FrameIndex frame, const std::string &source,
                           bool changed) {
    data.key("attached").truth(attached);
    if (!changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("source").text(source);
}

//   What a discard threw away: the bones, the morph weights and the scene camera's candidate framing it held. A view
//   that held none of them is the one branch that wrote nothing.
void write_candidate_discarded_data(OperatorData data, std::size_t bones, std::size_t morphs, bool camera) {
    data.key("bones").integer(static_cast<long long>(bones));
    data.key("morphs").integer(static_cast<long long>(morphs));
    data.key("camera").truth(camera);
    write_view_change(data, bones + morphs != 0 || camera);
}

//   One navigation of the view's camera: which gesture it was, whether it went to the scene camera (held as a candidate)
//   or to the editor camera (immediate), and the numbers that were typed.
void write_view_movement_data(OperatorData data, const std::string &gesture, bool attached, double dx, double dy,
                              int steps, bool changed) {
    data.key("gesture").text(gesture);
    data.key("attached").truth(attached);
    data.key("dx").number(dx);
    data.key("dy").number(dy);
    data.key("steps").integer(steps);
    write_view_change(data, changed);
}

//   The framing the camera this call wrote now reads: which camera took it and the five numbers as they now stand. A view
//   that already stood there writes no_op and names no number.
void write_view_framing_data(OperatorData data, bool attached, const CameraParameters &framing, bool changed) {
    data.key("attached").truth(attached);
    if (!changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("look_at")
        .begin_array()
        .number(framing.look_at.x)
        .number(framing.look_at.y)
        .number(framing.look_at.z)
        .end_array();
    data.key("rotation")
        .begin_array()
        .number(framing.rotation.x)
        .number(framing.rotation.y)
        .number(framing.rotation.z)
        .number(framing.rotation.w)
        .end_array();
    data.key("distance").number(framing.distance);
    data.key("fov").number(framing.fov_degrees);
    data.key("perspective").truth(framing.perspective);
}

//   The playback cell as the call leaves it, and the frame the cursor stood on: asking for the state it already stands
//   in writes nothing, and the answer says so.
void write_playback_data(OperatorData data, bool playing, FrameIndex frame, bool changed) {
    data.key("playing").truth(playing);
    if (!changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("written").truth(true);
}

//   What one click on a row selected: the row's identity and kind, the mode it landed with, the bone it stands for (its
//   name and its index; an empty name and -1 on a row that is not a bone) and the morph it names. Then every cell of the
//   selection the click left behind, which is where the controller and the scene camera stand.
void write_row_selected_data(OperatorData data, const std::string &row, values::RowKind kind, SelectMode mode,
                             const std::string &bone, int bone_index, const std::string &morph, const View &written,
                             const ModelAsset *asset, bool changed) {
    data.key("row").text(row);
    data.key("kind").text(values::row_kind_name(kind));
    data.key("mode").text(values::select_mode_name(mode));
    data.key("bone").text(bone);
    data.key("bone_index").integer(bone_index);
    data.key("morph").text(morph);
    write_selection_data(data, written, asset);
    write_view_change(data, changed);
}

//   One key of one row: the row's identity, the frame it stands on, the mode the pick landed with and how many keys the
//   key selection holds afterwards.
void write_key_selected_data(OperatorData data, const std::string &row, FrameIndex frame, SelectMode mode,
                             const View &written, bool changed) {
    data.key("row").text(row);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("mode").text(values::select_mode_name(mode));
    data.key("keys").integer(static_cast<long long>(written.selection().keys.keys.size()));
    write_view_change(data, changed);
}

void write_key_selection_emptied_data(OperatorData data, std::size_t held, const View &written) {
    data.key("keys").integer(static_cast<long long>(written.selection().keys.keys.size()));
    data.key("keys_cleared").integer(static_cast<long long>(held));
    write_view_change(data, held != 0);
}

//   A block of one row's keys: the row, the mode, how many keys the frame window held and how many the key selection
//   holds afterwards.
void write_key_block_selected_data(OperatorData data, const std::string &row, SelectMode mode, std::size_t frames,
                                   std::size_t keys, bool changed) {
    data.key("row").text(row);
    data.key("mode").text(values::select_mode_name(mode));
    data.key("frames").integer(static_cast<long long>(frames));
    data.key("keys").integer(static_cast<long long>(keys));
    write_view_change(data, changed);
}

void write_preview_data(OperatorData data, const std::string &preview, bool changed) {
    data.key("preview").text(preview);
    write_view_change(data, changed);
}

//   The six panel cells as they stand after the call, and which one this call turned.
void write_panel_data(OperatorData data, AppPanel panel, const AppViewFlags &panels, bool changed) {
    data.key("panel").text(session::app_panel_name(panel));
    data.key("viewport").truth(panels.viewport);
    data.key("timeline").truth(panels.timeline);
    data.key("structure").truth(panels.structure);
    data.key("properties").truth(panels.properties);
    data.key("console").truth(panels.console);
    data.key("help").truth(panels.help);
    write_view_change(data, changed);
}

void write_display_data(OperatorData data, bool gizmo, bool grid, bool axes, bool overlay, bool changed) {
    data.key("gizmo").truth(gizmo);
    data.key("grid").truth(grid);
    data.key("axes").truth(axes);
    data.key("overlay").truth(overlay);
    write_view_change(data, changed);
}

//   The attachment cell: attached, the viewport looks through the scene camera and the gestures write it; detached,
//   the framing is handed back to the editor camera seated on that same framing, so the picture does not jump.
AnswerWith<View> view_attachment_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                                 const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    const bool was = view.attached();
    const bool now = param_switch(params, "attached");
    if (now == was) {
        write_attachment_data(data, now, display_frame(edit, view), std::string(), false);
        return view_this_call_wrote(std::move(answer), view);
    }
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    View next = session::write_view_attachment(view, now);
    if (!now)
        next = session::write_framing_handed_back(next, editor_camera_from(scene.camera));
    write_attachment_data(data, now, frame, values::scene_camera_source_name(scene.source), true);
    return view_this_call_wrote(std::move(answer), std::move(next));
}

//   The candidate pose thrown away: the candidate cell and the drag cells of the gesture go, and no key is written.
AnswerWith<View> candidate_pose_thrown_away(const Params &, OperatorData data, const EditData &edit, const View &view,
                                            const session::EditStack &) {
    AnswerWith<View> answer;
    bind_assets(edit);
    const session::CurrentModel standing = current_model(edit, view);
    const ModelAsset *asset = standing.present ? asset_of(edit, standing.index) : nullptr;
    const std::size_t bones = candidate_bone_names(view, asset).size();
    const std::size_t morphs = candidate_morph_names(view).size();
    const bool camera = view.candidate().camera_at() != nullptr;
    View next = session::write_candidate(view, GestureOverride{});
    next = session::write_gesture(next, gizmo_detail::gesture_after_drag_let_go(view.gesture()));
    write_candidate_discarded_data(data, bones, morphs, camera);
    return view_this_call_wrote(std::move(answer), std::move(next));
}

//   One navigation of the camera the view is looking through: free, that is the editor camera and the step is
//   immediate; attached, that is the scene camera and the step is held as a candidate until Return lands one key.
//   Neither branch writes a byte of the edit data.
AnswerWith<View> camera_this_call_moves(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                        const session::EditStack &) {
    AnswerWith<View> answer;
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    const std::string asked{param_text(params, "gesture")};
    if (!mmdm::editor_camera_gesture_from(asked, &gesture))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_move_view: refusing: gesture '")
                             .literal(asked)
                             .literal("' is not one of ")
                             .literal(mmdm::editor_camera_gesture_names_text(" / "))
                             .literal("; nothing was done"));
    const std::string which = mmdm::editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = mmdm::editor_camera_gesture_numbers(gesture);
    const bool has_dx = param_named(params, "dx");
    const bool has_dy = param_named(params, "dy");
    const bool has_steps = param_named(params, "steps");
    if (!wanted.dx && has_dx)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_move_view: refusing: dx belongs to orbit and to pan, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if (!wanted.dy && has_dy)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_move_view: refusing: dy belongs to orbit and to pan, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if (!wanted.steps && has_steps)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_move_view: refusing: steps belongs to zoom, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if ((wanted.dx && !has_dx) || (wanted.dy && !has_dy))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_move_view: refusing: gesture ")
                             .literal(which)
                             .literal(" needs dx and dy (the pixel delta that was dragged); nothing was done"));
    if (wanted.steps && !has_steps)
        return keep_view(std::move(answer), view,
                         TextBuilder().literal("_move_view: refusing: gesture zoom needs steps (the wheel notch count);"
                                               " nothing was done"));
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, "_move_view", &no_canvas);
    if (!no_canvas.empty())
        return keep_view(std::move(answer), view, TextBuilder().literal(no_canvas));
    const int height = canvas.height;
    const float dx = static_cast<float>(param_number(params, "dx"));
    const float dy = static_cast<float>(param_number(params, "dy"));
    const long long steps = param_integer(params, "steps");
    if (wanted.steps && steps == 0)
        return keep_view(
            std::move(answer), view,
            TextBuilder().literal("_move_view: refusing: steps 0 scrolls nowhere (a zero notch count is not a"
                                  " dolly); nothing was done"));
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    if (view.attached()) {
        const CameraParameters before = scene_camera_at(edit, view, frame).camera;
        CameraParameters next = before;
        switch (gesture) {
        case EditorCameraGesture::Orbit:
            next = values::scene_camera_orbit(before, dx, dy);
            break;
        case EditorCameraGesture::Pan: {
            const values::SceneCameraPan panned = values::scene_camera_pan(before, dx, dy, height);
            next = panned.camera;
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
        const View written = session::write_candidate(view, candidate);
        write_view_movement_data(data, which, true, dx, dy, steps, written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    const bool was_active = view.editor_camera().active;
    EditorCamera editor =
        was_active ? view.editor_camera() : editor_camera_from(scene_camera_at(edit, view, frame).camera);
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        (void)editor_camera_orbit(&editor, dx, dy);
        break;
    case EditorCameraGesture::Pan:
        (void)editor_camera_pan(&editor, dx, dy, height);
        break;
    case EditorCameraGesture::Zoom:
        (void)editor_camera_zoom(&editor, steps);
        break;
    }
    const View written = session::write_editor_camera(view, editor);
    write_view_movement_data(data, which, false, dx, dy, steps, written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The framing this call seats the camera the viewport looks through on: the numbers of a camera key in the place of the
//   ones the frame the session stands on already reads. Free, the editor camera takes it and the picture jumps there at
//   once; attached, the scene camera holds it as that frame's candidate, which keypose lands as the frame's key. Neither
//   branch writes a byte of the edit data.
AnswerWith<View> view_framing_this_call_sets(const Params &params, OperatorData data, const EditData &edit,
                                             const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    const FrameIndex at = frame_this_session_stands_on(edit, view);
    const CameraParameters shown = camera_viewport_looks_through(edit, view, at).camera;
    CameraParameters framing = shown;
    std::string refusal;
    if (!camera_framing_of_a_call("set_view", params, shown, &framing, &refusal))
        return keep_view(std::move(answer), view, TextBuilder().literal(refusal));
    if (view.attached()) {
        GestureOverride candidate = view.candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = framing;
        candidate.put_camera(entry);
        const View written = session::write_candidate(view, candidate);
        write_view_framing_data(data, true, framing, written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    const View written = session::write_editor_camera(view, editor_camera_from(framing));
    write_view_framing_data(data, false, framing, written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The play cell: starting is refused while a gesture is still held, because the first beat walks the cursor off the
//   frame that gesture was started on and takes the drag away under the pointer. Stopping asks nothing.
//   The playback cell this call names: the target is the target, so asking for the state the cell already stands in
//   changes nothing and is not an error. Starting is refused by name while a gesture is still held: a beat would walk
//   the cursor off the frame the gesture was started on and take the drag away under the pointer.
AnswerWith<View> playback_this_call_turns(const Params &params, OperatorData data, const EditData &edit,
                                          const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    const bool wanted = param_switch(params, "playing");
    const bool was = view.playing();
    if (wanted == was) {
        write_playback_data(data, was, display_frame(edit, view), false);
        return view_this_call_wrote(std::move(answer), view);
    }
    if (wanted) {
        TextBuilder why;
        why.literal("play_pause: the playback cannot start: ");
        if (gesture_in_way(edit, view, &why))
            return keep_view(std::move(answer), view,
                             why.literal(" - a beat walks the cursor off the frame the gesture was started on, so"
                                         " the gesture would be taken away under the pointer; finish the drag"
                                         " (Return writes it, Esc drops it) or let go of the pointer first; nothing"
                                         " was done and the playback is still stopped"));
    }
    write_playback_data(data, wanted, display_frame(edit, view), true);
    return view_this_call_wrote(std::move(answer), session::write_playback(view, wanted));
}

//   One bone by index: the selection is one model's, so a call that names another model first puts the selection there
//   and then clicks the bone in it.
AnswerWith<View> bone_this_call_names(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                      const session::EditStack &) {
    AnswerWith<View> answer;
    const long long index = param_integer(params, "index");
    if (index < 0)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("operator '_select_bone': refusing: index must be a non-negative integer (got '")
                             .integer(index)
                             .literal("'); nothing was done"));
    if (edit.models() == 0)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("selected bone #")
                             .integer(index)
                             .literal(": this scene holds no model (a selection is a bone index of one model), so"
                                      " there is nothing here to select a bone of - add a model first"));
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal))
        return keep_view(
            std::move(answer), view,
            TextBuilder().literal("_select_bone: refusing: ").literal(refusal).literal("; nothing was done"));
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("selected bone #")
                             .integer(index)
                             .literal(": the model at position ")
                             .integer(static_cast<long long>(model))
                             .literal(" names no file this session parsed, so there is no skeleton to select a bone"
                                      " of; nothing was done"));
    const int bones = static_cast<int>(asset->skeleton.bones.size());
    if (index >= bones)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("selected bone #")
                             .integer(index)
                             .literal(": this model has only ")
                             .integer(bones)
                             .literal(" bones (legal indices 0..")
                             .integer(bones - 1)
                             .literal(") - an out of range index must not be silently clamped"));
    Selection next = selection_on_row_model(edit, view.selection(), static_cast<int>(model));
    next = session::selection_after_a_bone_click(next, static_cast<BoneIndex>(index), SelectMode::Replace);
    const View written = session::write_selection(view, next);
    write_row_selected_data(data, std::string(), values::RowKind::Bone, SelectMode::Replace,
                            main_bone_name(written, asset), index, std::string(), written, asset,
                            written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The row a key call names, with the three refusals both key calls share: a text that is not a row identity, a row
//   this session's row model does not carry, and an aggregate row, whose diamond stands for every key beneath it.
const values::Row *a_row_a_key_call_names(const char *name, const Params &params, const EditData &edit,
                                          values::RowIdentity *identity, TextBuilder *why) {
    const std::string text{param_text(params, "row")};
    if (!values::parse_row_identity(text, identity)) {
        why->literal(name)
            .literal(": refusing: '")
            .literal(text)
            .literal("' is not a row identity (")
            .literal(values::row_identity_syntax_text())
            .literal("); nothing was done");
        return nullptr;
    }
    const values::Row *found = values::find_row(rows_of(edit), *identity);
    if (found == nullptr) {
        why->literal(name)
            .literal(": refusing: there is no row '")
            .literal(identity->text())
            .literal("' in this session's row model; nothing was done");
        return nullptr;
    }
    if (identity->kind == values::RowKind::Model || identity->kind == values::RowKind::Group) {
        why->literal(name)
            .literal(": refusing: the row '")
            .literal(identity->text())
            .literal("' is an aggregate row (the model row and the display-frame groups stand for every key below"
                     " them), so a diamond on it means 'this frame has keys', not 'this key': it stands for no key of"
                     " its own, so none is selected here; nothing was done");
        return nullptr;
    }
    return found;
}

//   One key by row and frame: the key set takes it in, which is what the key-writing calls act on, and the cursor
//   stays where it stands - a pick is not a move, the same as a press on a diamond in the time view. The mode says how
//   this one key changes the set; a block of one row's keys is key_block_this_call_names.
AnswerWith<View> key_this_call_names(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                     const session::EditStack &) {
    AnswerWith<View> answer;
    values::RowIdentity identity;
    TextBuilder why;
    const values::Row *found = a_row_a_key_call_names("_select_key", params, edit, &identity, &why);
    if (found == nullptr)
        return keep_view(std::move(answer), view, why);
    const long long frame = param_integer(params, "frame");
    const std::string asked = identity.text();
    if (!values::row_holds_a_key(*found, frame))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_select_key: refusing: the row '")
                             .literal(asked)
                             .literal("' has no key at frame ")
                             .integer(frame)
                             .literal(" (its keys are on ")
                             .integer(static_cast<long long>(found->key_frames.size()))
                             .literal(" frame(s)); nothing was done"));
    values::SelectMode mode = values::SelectMode::Replace;
    const std::string mode_text{param_text(params, "mode")};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_select_key: refusing: mode must be one of ")
                             .literal(values::select_mode_list())
                             .literal(" (got '")
                             .literal(mode_text)
                             .literal("'); nothing was done"));
    const session::SelectedKey clicked{identity, static_cast<FrameIndex>(frame)};
    const std::vector<session::SelectedKey> one(1, clicked);
    const Selection next = session::selection_after_a_key_click(view.selection(), clicked, one, mode, false);
    const View written = session::write_selection(view, next);
    write_key_selected_data(data, asked, static_cast<FrameIndex>(frame), mode, written,
                            written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   A block of one row's keys: every key the row holds inside one frame window, taken in one write and in frame order,
//   so the set it leaves is the one the same clicks leave. A dense motion is what says it has to be one call: a key at a
//   time is a set scanned and a value rebuilt per key, which is seconds where the write is a moment.
AnswerWith<View> key_block_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                           const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    values::RowIdentity identity;
    TextBuilder why;
    const values::Row *found = a_row_a_key_call_names("_select_keys", params, edit, &identity, &why);
    if (found == nullptr)
        return keep_view(std::move(answer), view, why);
    const long long first = param_integer(params, "first_frame");
    const bool bounded = param_named(params, "last_frame");
    const long long last = bounded ? param_integer(params, "last_frame") : 0;
    if (bounded && last < first)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_select_keys: refusing: the window cannot end at frame ")
                             .integer(last)
                             .literal(", which is before the frame it begins at (")
                             .integer(first)
                             .literal("); nothing was done"));
    values::SelectMode mode = values::SelectMode::Replace;
    const std::string mode_text{param_text(params, "mode")};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("_select_keys: refusing: mode must be one of ")
                             .literal(values::select_mode_list())
                             .literal(" (got '")
                             .literal(mode_text)
                             .literal("'); nothing was done"));
    std::vector<FrameIndex> frames;
    for (FrameIndex frame : found->key_frames) {
        if (static_cast<long long>(frame) < first)
            continue;
        if (bounded && static_cast<long long>(frame) > last)
            break;
        frames.push_back(frame);
    }
    const Selection next = session::selection_after_a_key_block(view.selection(), identity, frames, mode);
    const View written = session::write_selection(view, next);
    write_key_block_selected_data(data, identity.text(), mode, frames.size(), written.selection().keys.keys.size(),
                                  written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The key set and the anchor it extends from, gone in one write: a key set is a set, so emptying it is one call and
//   not one remove per key. Every other mark of the selection stays, and so does the cursor, because a pick is not a
//   move.
AnswerWith<View> key_set_this_call_empties(const Params &, OperatorData data, const EditData &, const View &view,
                                           const session::EditStack &) {
    AnswerWith<View> answer;
    const std::size_t held = view.selection().keys.keys.size();
    const Selection next = session::keys_cleared(view.selection());
    const View written = session::write_selection(view, next);
    write_key_selection_emptied_data(data, held, written);
    return view_this_call_wrote(std::move(answer), written);
}

//   The model itself and no bone: the selection keeps the model it stands on and every mark goes.
AnswerWith<View> model_selection_stands_on(const Params &, OperatorData data, const EditData &edit, const View &view,
                                           const session::EditStack &) {
    AnswerWith<View> answer;
    if (edit.models() == 0)
        return keep_view(std::move(answer), view,
                         TextBuilder().literal("select model: this scene holds no model, so there is no model row"
                                               " to select"));
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select model: the selection stands on no model of this scene (the scene holds ")
                             .integer(static_cast<long long>(edit.models()))
                             .literal(" model instance(s)), so there is no model row under it to select; nothing was"
                                      " done"));
    bind_assets(edit);
    const View written = session::write_selection(view, session::selection_cleared(view.selection()));
    write_selection_data(data, written, asset_of(edit, standing.index));
    write_view_change(data, written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   One row of the row model: a model row selects the model itself, a bone row selects that bone, a morph, a
//   controller and the camera row select themselves, and a group row stands for no selection at all.
AnswerWith<View> row_this_call_names(const Params &params, OperatorData data, const EditData &edit, const View &view,
                                     const session::EditStack &) {
    AnswerWith<View> answer;
    values::RowIdentity identity;
    const std::string text{param_text(params, "row")};
    if (!values::parse_row_identity(text, &identity)) {
        //   A model's identity names a model and not a row: the row that stands on the model it names is the way out,
        //   and it is read off this scene rather than guessed.
        int by_identity = 0;
        if (model_identity_in_text(text, &by_identity)) {
            const std::size_t at = index_of_model(edit, by_identity);
            if (at < edit.models())
                return keep_view(std::move(answer), view,
                                 TextBuilder()
                                     .literal("select_row: refusing: row '")
                                     .literal(text)
                                     .literal("' is a model's identity, and a row is addressed by its structure: the"
                                              " model '")
                                     .literal(text)
                                     .literal("' stands at position ")
                                     .integer(static_cast<long long>(at))
                                     .literal(", so the row that stands on it is 'model:")
                                     .integer(static_cast<long long>(at))
                                     .literal("' (")
                                     .literal(values::row_identity_syntax_text())
                                     .literal("); nothing was done"));
        }
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select_row: refusing: row '")
                             .literal(text)
                             .literal("' is not a row identity (")
                             .literal(values::row_identity_syntax_text())
                             .literal("); nothing was done"));
    }
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text{param_text(params, "mode")};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select_row: refusing: mode must be one of ")
                             .literal(values::select_mode_list())
                             .literal(" (got '")
                             .literal(mode_text)
                             .literal("'); nothing was done"));
    const std::string asked = identity.text();
    const values::RowModel &rows = rows_of(edit);
    const values::Row *found = values::find_row(rows, identity);
    if (found == nullptr)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select_row: refusing: there is no row '")
                             .literal(asked)
                             .literal("' in this session's row model (it has ")
                             .integer(static_cast<long long>(rows.rows.size()))
                             .literal(" row(s): the camera lane's row, one root row per model, one row per"
                                      " display-frame group, one ungrouped group, the morph categories, the"
                                      " controllers group - a group only where it folds two rows or more - plus the"
                                      " bones, morphs and controllers under those groups); nothing was done"));
    bind_assets(edit);
    const values::RowKind kind = found->identity.kind;
    const session::CurrentModel standing = current_model(edit, view);
    const bool a_model_object =
        kind == values::RowKind::Bone || kind == values::RowKind::Morph || kind == values::RowKind::Controller;
    const int row_model = found->identity.model;
    if (a_model_object && standing.present && row_model != static_cast<int>(standing.index) &&
        mode != SelectMode::Replace)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select_row: refusing: the row '")
                             .literal(asked)
                             .literal("' belongs to model ")
                             .integer(row_model)
                             .literal(" and the selection stands on model ")
                             .integer(static_cast<long long>(standing.index))
                             .literal(": Ctrl (add) and Shift (extend) across models are refused because the"
                                      " selection is one model's; neither the selection nor the current model moved;"
                                      " nothing was done"));
    switch (kind) {
    case values::RowKind::Model: {
        if (row_model < 0 || static_cast<std::size_t>(row_model) >= edit.models())
            return keep_view(std::move(answer), view,
                             TextBuilder()
                                 .literal("select_row: refusing: this scene holds no model at position ")
                                 .integer(row_model)
                                 .literal("; nothing was done"));
        const std::size_t model = static_cast<std::size_t>(row_model);
        const View written = session::write_selection(view, selection_on_row_model(edit, view.selection(), row_model));
        write_row_selected_data(data, asked, kind, mode, std::string(), -1, std::string(), written,
                                asset_of(edit, model), written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Group:
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("select_row: the row '")
                             .literal(asked)
                             .literal("' is a group: a group row only expands or collapses in the structure view and"
                                      " the selection is unchanged; nothing was done"));
    case values::RowKind::Bone: {
        const std::size_t model = static_cast<std::size_t>(row_model);
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_bone_click(next, static_cast<BoneIndex>(found->identity.index), mode);
        const View written = session::write_selection(view, next);
        write_row_selected_data(data, asked, kind, mode, main_bone_name(written, asset_of(edit, model)),
                                found->identity.index, std::string(), written, asset_of(edit, model),
                                written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Morph: {
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_morph_click(next, found->name, mode);
        const View written = session::write_selection(view, next);
        write_row_selected_data(data, asked, kind, mode, std::string(), -1, found->name, written,
                                row_model < 0 ? nullptr : asset_of(edit, static_cast<std::size_t>(row_model)),
                                written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Controller: {
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_controller_click(next, found->name, mode);
        const View written = session::write_selection(view, next);
        write_row_selected_data(data, asked, kind, mode, std::string(), -1, std::string(), written,
                                row_model < 0 ? nullptr : asset_of(edit, static_cast<std::size_t>(row_model)),
                                written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Camera: {
        const View written =
            session::write_selection(view, session::selection_after_a_camera_click(view.selection(), mode));
        write_row_selected_data(data, asked, kind, mode, std::string(), -1, std::string(), written, nullptr,
                                written.identity() != view.identity());
        return view_this_call_wrote(std::move(answer), written);
    }
    }
    return keep_view(std::move(answer), view,
                     TextBuilder()
                         .literal("select_row: refusing: the row '")
                         .literal(asked)
                         .literal("' stands for no selection of this session; nothing was done"));
}

//   Which preview this session is in: one cell of the view. The world's start point is derived from that cell by the
//   layer that walks a world, so this call answers the cell and no world.
AnswerWith<View> preview_this_call_names(const Params &params, OperatorData data, const EditData &, const View &view,
                                         const session::EditStack &) {
    AnswerWith<View> answer;
    const std::string name{param_text(params, "name")};
    if (name != session::kPreviewExport && name != session::kPreviewRealTime)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("set_preview: '")
                             .literal(name)
                             .literal("' is not one of the two previews ('")
                             .literal(session::kPreviewExport)
                             .literal("' / '")
                             .literal(session::kPreviewRealTime)
                             .literal("') (an unknown name is refused by name; it never falls back to the default)"
                                      " - nothing was done and the cell is STILL '")
                             .literal(view.preview())
                             .literal("' (the two must agree: a cell that says one thing while the world is the other"
                                      " is exactly what must not happen)."));
    write_preview_data(data, name, name != view.preview());
    return view_this_call_wrote(std::move(answer), session::write_preview(view, name));
}

//   The renderer the frames of this run are drawn with: one cell of the view, so a call that chooses another one
//   writes the view and nothing else. Which names exist and which of them can be brought up right now is the renderer
//   table's answer, and it is asked once, here.
AnswerWith<View> render_device_this_call_names(const Params &params, OperatorData data, const EditData &,
                                               const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    const std::string device{param_text(params, "device")};
    const std::string why = cpu_render::RendererRegistry::instance().why_not_available(device);
    if (!why.empty())
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("set_render_device: refusing: choosing '")
                             .literal(device)
                             .literal("' would not be honoured - ")
                             .literal(why)
                             .literal(" - nothing was done, and the cell is STILL '")
                             .literal(view.render_device())
                             .literal("'"));
    const View written = session::write_render_device(view, device);
    data.key("device").text(written.render_device());
    write_view_change(data, written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   One panel shown or hidden: the target is the target, so asking for the state a panel already has changes nothing
//   and is not an error, and a name outside the closed set is refused by name instead of guessed.
AnswerWith<View> panel_this_call_puts_in_place(const Params &params, OperatorData data, const EditData &,
                                               const View &view, const session::EditStack &) {
    AnswerWith<View> answer;
    AppPanel panel = AppPanel::Viewport;
    const std::string which{param_text(params, "panel")};
    if (!session::app_panel_from_name(which, &panel))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("switch_panel: refusing: panel '")
                             .literal(which)
                             .literal("' is not one of ")
                             .literal(session::app_panel_names_text(" / "))
                             .literal("; nothing was done"));
    const bool value = param_switch(params, "on");
    AppViewFlags panels = view.panels();
    bool *flag = session::panel_cell(&panels, panel);
    if (flag == nullptr)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("view '")
                             .literal(session::app_panel_name(panel))
                             .literal("' has no cell in this session (that is a defect, not a typo)"));
    const bool was = *flag;
    *flag = value;
    write_panel_data(data, panel, panels, *flag != was);
    return view_this_call_wrote(std::move(answer), session::write_panels(view, panels));
}

//   The four display switches: the handles over the selected bone, the world grid, the three world axes and the overlay
//   layer (the selected model's bone markers together with the scene camera's gizmo). They are one cell of the view, so
//   they are written through that cell's door; the answer writes all four as they now stand, and a call that names none of
//   them is refused rather than counted as a press.
AnswerWith<View> display_this_call_shows(const Params &params, OperatorData data, const EditData &, const View &view,
                                         const session::EditStack &) {
    AnswerWith<View> answer;
    cpu_render::DisplayOptions wanted = view.display();
    bool overlay = view.overlay();
    if (param_named(params, "gizmo"))
        wanted.gizmo = param_switch(params, "gizmo");
    if (param_named(params, "grid"))
        wanted.grid = param_switch(params, "grid");
    if (param_named(params, "axes"))
        wanted.axes = param_switch(params, "axes");
    if (param_named(params, "overlay"))
        overlay = param_switch(params, "overlay");
    const bool named = param_named(params, "gizmo") || param_named(params, "grid") || param_named(params, "axes") ||
                       param_named(params, "overlay");
    if (!named)
        return keep_view(std::move(answer), view,
                         TextBuilder().literal("render_display: refusing: it has to name at least one of gizmo / grid /"
                                               " axes / overlay (a call that changes nothing is refused rather than"
                                               " counted as a press); nothing was done"));
    const View written = session::write_display(view, wanted, overlay);
    write_display_data(data, wanted.gizmo, wanted.grid, wanted.axes, overlay, written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

using AttachViewWrite = decltype(&view_attachment_this_call_names);
using DiscardCandidateWrite = decltype(&candidate_pose_thrown_away);
using MoveViewWrite = decltype(&camera_this_call_moves);
using PlayPauseWrite = decltype(&playback_this_call_turns);
using SelectBoneWrite = decltype(&bone_this_call_names);
using ClearKeySelectionWrite = decltype(&key_set_this_call_empties);
using SelectKeyWrite = decltype(&key_this_call_names);
using SelectKeysWrite = decltype(&key_block_this_call_names);
using SelectModelWrite = decltype(&model_selection_stands_on);
using SelectRowWrite = decltype(&row_this_call_names);
using SetPreviewWrite = decltype(&preview_this_call_names);
using SetRenderDeviceWrite = decltype(&render_device_this_call_names);
using SetViewWrite = decltype(&view_framing_this_call_sets);
using SwitchPanelWrite = decltype(&panel_this_call_puts_in_place);
using RenderDisplayWrite = decltype(&display_this_call_shows);

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of these writes the view alone, and none of them touches a cell of this layer's state.
static_assert(writes_of_implementation<AttachViewWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<DiscardCandidateWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<MoveViewWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<PlayPauseWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SelectBoneWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<ClearKeySelectionWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SelectKeyWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SelectKeysWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SelectModelWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SelectRowWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SetPreviewWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SetRenderDeviceWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SetViewWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<SwitchPanelWrite> == Writes{false, true, false});
static_assert(writes_of_implementation<RenderDisplayWrite> == Writes{false, true, false});

static_assert(!touches_state_of_implementation<AttachViewWrite>);
static_assert(!touches_state_of_implementation<DiscardCandidateWrite>);
static_assert(!touches_state_of_implementation<MoveViewWrite>);
static_assert(!touches_state_of_implementation<PlayPauseWrite>);
static_assert(!touches_state_of_implementation<SelectBoneWrite>);
static_assert(!touches_state_of_implementation<ClearKeySelectionWrite>);
static_assert(!touches_state_of_implementation<SelectKeyWrite>);
static_assert(!touches_state_of_implementation<SelectKeysWrite>);
static_assert(!touches_state_of_implementation<SelectModelWrite>);
static_assert(!touches_state_of_implementation<SelectRowWrite>);
static_assert(!touches_state_of_implementation<SetPreviewWrite>);
static_assert(!touches_state_of_implementation<SetRenderDeviceWrite>);
static_assert(!touches_state_of_implementation<SetViewWrite>);
static_assert(!touches_state_of_implementation<SwitchPanelWrite>);
static_assert(!touches_state_of_implementation<RenderDisplayWrite>);

template <class Implementation>
Operator a_view_write(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_view_writes() {
    Operator preview = a_view_write("set_preview", OperatorVisibility::Visible, preview_this_call_names);
    preview.summary =
        "set which preview this session is in. Export is bit-for-bit reproducible and is what"
        " delivery and criteria read; real-time is the one you look at, it keeps going and is not reproducible. It is"
        " one cell of the view and not an edit: no dirty flag, and the cell does not travel with a"
        " project file; the world's start point is derived from this cell by the layer that walks a world. Its data is"
        " preview and whether this call moved the cell at all (written / no_op)";
    preview.params = {OperatorParam{
        "name", true,
        "which preview this session is in: export (bit-for-bit reproducible, what delivery"
        " and criteria read) or real-time (the one you look at, it keeps going and is not"
        " reproducible); a name outside the two is refused by name instead of guessed",
        TextBuilder().literal(session::kPreviewExport).literal(",").literal(session::kPreviewRealTime).take(),
        ParamType::Text, false}};
    preview.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_preview_data(data, std::string(), true);
        write_preview_data(data, std::string(), false);
    };
    add_operator(preview);

    Operator device = a_view_write("set_render_device", OperatorVisibility::Visible, render_device_this_call_names);
    device.summary =
        "choose the renderer this run draws its frames with. It is one cell of the view and"
        " not an edit: no dirty flag, and the cell does not travel with a project file. The cell is born with the run -"
        " a front end with a real window draws with the gpu renderer, one with no window with the cpu raster - and what"
        " it decides is which renderer render_frame draws with when that call names none. Its data is the device the"
        " cell holds now and whether this call moved it (written / no_op)";
    device.params = {OperatorParam{
        "device", true,
        TextBuilder()
            .literal("the renderer this run draws its frames with, one of ")
            .literal(session::render_device_names_text(", "))
            .literal("; a name this build of the program does not carry, or cannot bring up right now, is refused by"
                     " name")
            .take(),
        session::render_device_names_text(","), ParamType::Text, false}};
    device.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("device").text(std::string());
        write_view_change(data, true);
        write_view_change(data, false);
    };
    add_operator(device);

    Operator attach = a_view_write("attach_view", OperatorVisibility::Visible, view_attachment_this_call_names);
    attach.summary =
        "attach the preview view to the scene camera, or let it go. Attached, the viewport draws"
        " what the scene camera frames at this frame and the three mouse gestures write that camera - holding a"
        " candidate until Return lands one camera key; detached, the framing is handed back to the editor camera"
        " without a jump. Attaching itself is not an edit: not one byte of a project file; what it changes is which"
        " camera those gestures write. Its data is attached, the frame and the scene"
        " camera's source when it moved, and no_op when the view already stood where the call asks it to; written says"
        " the attachment turned";
    attach.params = {OperatorParam{"attached", true,
                                   "true = the viewport looks through the scene camera's framing of this frame and the"
                                   " mouse gestures write it, false = it goes back to the editor camera seated on that"
                                   " same framing; it is the state the call asks for, never a turn",
                                   kSwitchValues, ParamType::Switch}};
    attach.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_attachment_data(data, false, 0, std::string(), true);
        write_attachment_data(data, false, 0, std::string(), false);
    };
    add_operator(attach);

    Operator discard = a_view_write("discard_candidate_pose", OperatorVisibility::Visible, candidate_pose_thrown_away);
    discard.summary =
        "throw away the candidate pose a drag or a numeric field is holding: no key is written and the frame goes back"
        " to the pose the keys put there. With no candidate pose held it changes nothing"
        " and says no_op; its data counts the bones, the morph weights and the camera framing that went";
    discard.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_candidate_discarded_data(data, 1, 1, true);
        write_candidate_discarded_data(data, 0, 0, false);
    };
    add_operator(discard);

    Operator set_view = a_view_write("set_view", OperatorVisibility::Visible, view_framing_this_call_sets);
    set_view.summary =
        "seat the camera the viewport looks through on the framing this call names. The numbers are the five of a camera"
        " key, so a script hands this call what camera_set_key writes; the ones it leaves out keep what is already there."
        " Free, the editor camera takes them and the picture jumps there at once; attached, the scene camera holds them as"
        " the candidate that keypose lands as its key. It writes no edit data and not one byte of a project file: a framing"
        " is a way of looking, the same as a gesture. Its data is attached (which camera took it) and the five numbers as"
        " they now read, written when the view moved and no_op when it already stood there";
    set_view.params = camera_framing_params();
    set_view.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_view_framing_data(data, true, CameraParameters{}, true);
        write_view_framing_data(data, false, CameraParameters{}, false);
    };
    add_operator(set_view);

    Operator move = a_view_write("_move_view", OperatorVisibility::Internal, camera_this_call_moves);
    move.summary =
        "move the camera the view is looking through by one navigation and say what it did. The canvas is the pair the"
        " caller names, because a pan is measured in pixels. Free, that is the editor camera and the gesture is a way of"
        " looking, immediate - not one byte of a"
        " project file; attached, that is the scene camera and the gesture is held as a"
        " candidate until Return lands that frame's whole camera key. Both turn the same way and neither stops at a"
        " bound; a dolly passes through the look-at. Its data is the gesture, whether the view is attached, the dx /"
        " dy / steps it was given and whether the view moved, written when it did";
    move.params = {
        OperatorParam{"width", false, width_parameter_summary(), "", ParamType::Integer, false},
        OperatorParam{"height", false, height_parameter_summary(), "", ParamType::Integer, false},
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
    move.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_view_movement_data(data, std::string(), true, 0.0, 0.0, 0, true);
    };
    add_operator(move);

    Operator playback = a_view_write("play_pause", OperatorVisibility::Visible, playback_this_call_turns);
    playback.summary =
        "put the playback cell where this call names it. The View menu row, the P key and the"
        " timeline's play button all land on this one operator, and so does a script; the row hands it the opposite of"
        " the cell the window reads, so one click still turns it. Asking for the state it already stands in changes"
        " nothing and says no_op instead of writing. It writes no edit data and not one byte of a project file; a beat"
        " is the window's own fact and is not this call. Starting is refused by name"
        " while a gesture is still held: a beat would walk the cursor off the frame the gesture was started on and take"
        " the drag away under the pointer. Its data is playing, and the frame the cursor stood on when the cell moved";
    playback.params = {OperatorParam{"playing", true,
                                     "true = the playback runs, false = it stands still; it is the state the call asks"
                                     " for, never a turn",
                                     kSwitchValues, ParamType::Switch}};
    playback.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_playback_data(data, false, 0, false);
        write_playback_data(data, true, 0, true);
    };
    add_operator(playback);

    Operator bone = a_view_write("_select_bone", OperatorVisibility::Internal, bone_this_call_names);
    bone.summary =
        "select a bone by index. The selection is a set of bones in the order they were"
        " clicked, and the last one is the main selection (the one the handle is drawn over and the properties panel"
        " shows). It is the view's own: not a byte of a project file, and an index the skeleton does not"
        " carry is refused by name instead of clamped. Its data is the bone's name and index, the mode, every cell of"
        " the selection it left behind (model, bones, main_bone, morphs, controller, camera, keys) and whether the view"
        " moved, written when the selection it leaves is not the one it came in with";
    bone.params = {
        OperatorParam{"index", true, "the bone index to select, as a whole number (0 is the first bone in the model)",
                      "", ParamType::Integer, false},
        OperatorParam{"model", false,
                      "which model the bone belongs to, by the identity the readings report (#3); left out means the"
                      " model the selection stands on. A position is not an identity, so a number without the #, or one"
                      " no model of this scene carries, is refused by name",
                      "", ParamType::Text, false}};
    bone.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_row_selected_data(data, std::string(), values::RowKind::Bone, SelectMode::Replace, std::string(), -1,
                                std::string(), View{}, nullptr, true);
    };
    add_operator(bone);

    Operator key = a_view_write("_select_key", OperatorVisibility::Internal, key_this_call_names);
    key.summary =
        "select the key that row holds at that frame and leave the cursor where it stands. A click on a diamond in the"
        " time view ends here, and none of these calls moves the playhead, because"
        " the frame moves on the calls that name a frame. The selected keys are the view's own (not a byte of a project"
        " file), and they are what the key-writing calls act on. The mode says how this one key changes the set:"
        " replace clears it and selects this key, add puts it in (an existing copy moves to the main place and is not"
        " doubled), remove takes it out. One key a call: a block of one row's keys inside one frame window is"
        " _select_keys, the same picks in one write. Its data is the row, the frame, the mode, how many keys the"
        " key selection holds afterwards, and whether the view moved, written when the pick left a set that is not the"
        " one it came in with, no_op when the set already stood that way";
    //   The syntax a row is addressed by is written once, in the session layer: a parameter that reads a row quotes
    //   that sentence instead of spelling it a second time, so it cannot drift from the refusals that quote it too.
    const std::string key_row_help =
        TextBuilder()
            .literal("the row the key belongs to: ")
            .literal(values::row_identity_syntax_text())
            .literal(". The model row and the display-frame groups are an aggregate: a diamond on them says 'this"
                     " frame has keys' and is refused here")
            .take();
    key.params = {
        OperatorParam{"row", true, key_row_help, "", ParamType::Text, false},
        OperatorParam{"frame", true,
                      "the frame the key stands on, as a whole number; the row has to have a key on exactly that frame."
                      " The number says which key this is, not where the cursor goes",
                      "", ParamType::Integer, false},
        OperatorParam{"mode", false,
                      "how this one key changes the key set: replace clears the set and selects this key, add puts it"
                      " into the set (an existing copy moves to the main place and is not doubled), remove takes it"
                      " out. The default is replace",
                      values::select_mode_list(), ParamType::Text, false}};
    key.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_key_selected_data(data, std::string(), 0, SelectMode::Replace, View{}, true);
        write_key_selected_data(data, std::string(), 0, SelectMode::Add, View{}, false);
    };
    add_operator(key);

    Operator block = a_view_write("_select_keys", OperatorVisibility::Internal, key_block_this_call_names);
    block.summary =
        "select every key one row holds inside one frame window, in one write: the same set the same clicks would leave,"
        " the window's keys in frame order, the key it ends on as the main one and as the anchor. A dense motion is why"
        " it exists - a key at a time is a set scanned and a value rebuilt per key. The mode says how this block changes"
        " the set: replace clears the set and selects the block, add puts the block in (keys the set already holds move"
        " to the main place and are not doubled), remove takes them out. A window that holds no key of the row selects"
        " nothing and says no_op. Its data is the row, the mode, how many keys the window held, how many keys the key"
        " selection holds afterwards, and whether the view moved, written when the block left a set that is not the one"
        " it came in with";
    block.params = {
        OperatorParam{"row", true, key_row_help, "", ParamType::Text, false},
        OperatorParam{"first_frame", true,
                      "the frame the window begins at, as a whole number: a key of the row on exactly that frame is in"
                      " the block",
                      "", ParamType::Integer, false},
        OperatorParam{
            "last_frame", false,
            "the frame the window ends at, inclusive, and never earlier than first_frame; left out means every"
            " frame from first_frame on, so a window that runs to the row's last key names this and nothing"
            " else",
            "", ParamType::Integer, false},
        OperatorParam{"mode", false,
                      "how this block changes the key set: replace clears the set and selects the block, add puts it"
                      " into the set (keys already held move to the main place and are not doubled), remove takes them"
                      " out. The default is replace",
                      values::select_mode_list(), ParamType::Text, false}};
    block.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_key_block_selected_data(data, std::string(), SelectMode::Replace, 0, 0, true);
        write_key_block_selected_data(data, std::string(), SelectMode::Add, 1, 1, false);
    };
    add_operator(block);

    Operator clear = a_view_write("clear_key_selection", OperatorVisibility::Visible, key_set_this_call_empties);
    clear.summary =
        "empty the time view's key selection. A key set is a set, so emptying it is one call and"
        " not one remove per key: the set goes and the anchor a shift click extends from goes with it. The bones, the"
        " controller, the morphs, the scene camera and the model the selection stands on do not move, and neither does"
        " the cursor; a selection is not an edit and writes not one byte of a project file. Its"
        " data is how many keys the set holds now and how many it held; no_op when the set already held nothing, so"
        " there was nothing to empty";
    clear.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_key_selection_emptied_data(data, 1, View{});
        write_key_selection_emptied_data(data, 0, View{});
    };
    add_operator(clear);

    Operator model = a_view_write("_select_model", OperatorVisibility::Internal, model_selection_stands_on);
    model.summary =
        "select the model itself (no bone): _select_model. The bone items are cleared and the current model stays where"
        " it is (cancelling a selection never changes the model you stand on). It is the view's own: not a byte of a"
        " project file. Its data is every cell of the selection it left behind (model, bones, main_bone,"
        " morphs, controller, camera, keys) and whether the view moved, written when the selection it leaves is not"
        " the one it came in with, no_op when it already stood on the model and nothing else";
    model.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_selection_data(data, View{}, nullptr);
        write_view_change(data, true);
        write_view_change(data, false);
    };
    add_operator(model);

    Operator row = a_view_write("select_row", OperatorVisibility::Visible, row_this_call_names);
    row.summary =
        "select what one row of the row model stands for: the bone, the morph, the controller, the model or the scene"
        " camera. The selection is a set of bones in the order they were clicked, and the last"
        " one is the main selection. It is the view's own (not a byte of a project file); a row that"
        " stands for no selection - a group row - is refused by name instead of clearing it. Its data is the row's"
        " identity, its kind, the mode, the name of the bone / morph / controller it selected, and every cell of the"
        " selection it left behind, written when the click left a selection that is not the one it came in with, no_op"
        " when it already stood there";
    const std::string row_help =
        TextBuilder()
            .literal("the row to select: ")
            .literal(values::row_identity_syntax_text())
            .literal(". A group row stands for no selection in this session and is refused by name")
            .take();
    row.params = {
        OperatorParam{"row", true, row_help, "", ParamType::Text, false},
        OperatorParam{
            "mode", false,
            "how this click changes the selection: replace clears the set and selects this one, add puts it"
            " into the set (the last one clicked becomes the main selection), remove takes it out. The default"
            " is replace",
            values::select_mode_list(), ParamType::Text, false}};
    row.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_row_selected_data(data, std::string(), values::RowKind::Bone, SelectMode::Replace, std::string(), -1,
                                std::string(), View{}, nullptr, true);
        write_row_selected_data(data, std::string(), values::RowKind::Morph, SelectMode::Replace, std::string(), -1,
                                std::string(), View{}, nullptr, false);
    };
    add_operator(row);

    Operator panel = a_view_write("switch_panel", OperatorVisibility::Visible, panel_this_call_puts_in_place);
    panel.summary =
        "show or hide one panel by its name. The second argument is the state the panel ends"
        " in and not a change: on shows it, off hides it, and asking for the state it already has changes nothing and"
        " is not an error; a panel name outside the closed set is refused by name instead of guessed. It changes a way"
        " of looking and not the edit data: not one byte of a project file. Its data"
        " is the panel, the six panel cells as they now stand, and no_op when the panel already stood there; written"
        " is this call turning it";
    panel.params = {
        OperatorParam{"panel", true, "which panel this is about (the values cell lists the cells a panel can be)",
                      session::app_panel_names_text(","), ParamType::Text, false},
        OperatorParam{"on", true,
                      "true = show that panel, false = hide it - the target, not a change: asking for the state it"
                      " already has is not an error",
                      kSwitchValues, ParamType::Switch}};
    panel.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_panel_data(data, AppPanel::Viewport, AppViewFlags{}, true);
        write_panel_data(data, AppPanel::Viewport, AppViewFlags{}, false);
    };
    add_operator(panel);

    Operator display = a_view_write("render_display", OperatorVisibility::Visible, display_this_call_shows);
    display.summary =
        "switch the four display switches a drawn frame goes through: the handles over the selected bone, the world"
        " grid, the world axes and the overlay layer (the bone markers of the selected model and the scene camera's"
        " gizmo; the gpu renderer draws that one). Naming none of"
        " them is refused. It changes a way of looking, not the edit data: not one byte of the project file. Its data"
        " is the four switches as they now stand and whether the view moved; no_op"
        " when every switch the call names already stood where it puts them, written when at least one of them turned";
    display.params = {
        OperatorParam{"gizmo", false,
                      "true = draw the handles over the selected bone, false = leave them out, and not naming it leaves"
                      " the switch as it is; name at least one of the four",
                      kSwitchValues, ParamType::Switch},
        OperatorParam{"grid", false,
                      "true = draw the world grid, false = leave it out, and not naming it leaves the switch as it is;"
                      " name at least one of the four",
                      kSwitchValues, ParamType::Switch},
        OperatorParam{
            "axes", false,
            "true = draw the three world axes (red x, green y, blue z), false = leave them out, and not naming"
            " it leaves the switch as it is; name at least one of the four",
            kSwitchValues, ParamType::Switch},
        OperatorParam{
            "overlay", false,
            "true = draw the overlay layer: a marker per bone of the selected model and the scene camera's gizmo;"
            " false = leave it out (it is false unless named), and not naming it leaves the switch as it is; the gpu"
            " renderer draws it, the cpu renderer refuses it by name",
            kSwitchValues, ParamType::Switch}};
    display.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_display_data(data, false, false, false, false, true);
        write_display_data(data, false, false, false, false, false);
    };
    add_operator(display);
}

}
}
