module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/display_options.h"
#include "core/editor_camera.h"
#include "core/gesture_override.h"
#include "core/switch.h"
#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <algorithm>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_gizmo;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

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
VerdictWith<View> keep_view(VerdictWith<View> answer, const View &view, const TextBuilder &why) {
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

VerdictWith<View> view_this_call_wrote(VerdictWith<View> answer, View next) {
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
void write_view_change(OperatorData data, bool changed) {
    data.key("written").truth(changed);
    data.key("no_op").truth(!changed);
}

//   The selection's own cells: the model it stands on, the bones and the morphs it holds (by their names, with the
//   counts beside them), the controller, the scene camera and the keys a pick put in. The names are the asset's, so a
//   selection read against no asset writes the cells empty rather than guessing.
void write_selection_fields(OperatorData data, const View &written, const ModelAsset *asset) {
    const Selection &selection = written.selection();
    const bool has_model = selection.model_identity != 0;
    data.key("model").nullable(has_model).text(has_model ? model_identity_text(selection.model_identity)
                                                         : std::string());
    const std::vector<std::string> bones = selected_bone_names(written, asset);
    data.key("bones").begin_array();
    for (const std::string &name : data.each(bones))
        data.text(name);
    data.end_array();
    data.key("bone_count").integer(static_cast<long long>(bones.size()));
    const BoneIndex main_bone = selection.main_bone();
    const bool has_main_bone = main_bone >= 0;
    data.key("main_bone").nullable(has_main_bone).integer(static_cast<long long>(main_bone));
    const bool has_main_bone_name =
        has_main_bone && asset != nullptr && static_cast<std::size_t>(main_bone) < asset->skeleton.bones.size();
    data.key("main_bone_name")
        .nullable(has_main_bone_name)
        .text(has_main_bone_name ? main_bone_name(written, asset) : std::string());
    std::vector<std::string> morphs;
    selection.morphs.for_each([&morphs](const std::string &name) { morphs.push_back(name); });
    data.key("morphs").begin_array();
    for (const std::string &name : data.each(morphs))
        data.text(name);
    data.end_array();
    data.key("morph_count").integer(static_cast<long long>(morphs.size()));
    const bool has_main_morph = !selection.morphs.empty();
    data.key("main_morph").nullable(has_main_morph).text(has_main_morph ? selection.main_morph() : std::string());
    const bool has_controller = !selection.controller.empty();
    data.key("controller").nullable(has_controller).text(selection.controller);
    data.key("camera").truth(selection.on_scene_camera);
    data.key("keys").integer(static_cast<long long>(selection.keys.keys.size()));
}

void write_selection_data(OperatorData data, const View &written, const ModelAsset *asset, bool changed) {
    write_selection_fields(data, written, asset);
    write_view_change(data, changed);
}

void declare_selection_data(io::DataSink &sink) { write_selection_data(OperatorData(sink), View{}, nullptr, false); }

void write_row_selected_data(OperatorData data, const std::optional<std::string> &row, values::RowKind kind,
                             values::SelectMode mode, const std::optional<std::string> &bone,
                             const std::optional<int> &bone_index, const std::optional<std::string> &morph,
                             const View &selection_view, const ModelAsset *asset, bool changed) {
    data.key("row").nullable(row.has_value()).text(row.value_or(std::string()));
    data.key("kind").text(values::row_kind_name(kind));
    data.key("mode").text(values::select_mode_name(mode));
    data.key("bone").nullable(bone.has_value()).text(bone.value_or(std::string()));
    data.key("bone_index").nullable(bone_index.has_value()).integer(bone_index.value_or(-1));
    data.key("morph").nullable(morph.has_value()).text(morph.value_or(std::string()));
    write_selection_fields(data, selection_view, asset);
    write_view_change(data, changed);
}

void declare_row_selected_data(io::DataSink &sink) {
    write_row_selected_data(OperatorData(sink), std::nullopt, values::RowKind::Bone, values::SelectMode::Replace,
                            std::nullopt, std::nullopt, std::nullopt, View{}, nullptr, false);
}

void write_key_selected_data(OperatorData data, std::string_view row, FrameIndex frame, values::SelectMode mode,
                             long long keys, bool changed) {
    data.key("row").text(row);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("mode").text(values::select_mode_name(mode));
    data.key("keys").integer(keys);
    write_view_change(data, changed);
}

void declare_key_selected_data(io::DataSink &sink) {
    write_key_selected_data(OperatorData(sink), std::string_view{}, 0, values::SelectMode::Replace, 0, false);
}

void write_key_block_selected_data(OperatorData data, std::string_view row, values::SelectMode mode, long long frames,
                                   long long keys, bool changed) {
    data.key("row").text(row);
    data.key("mode").text(values::select_mode_name(mode));
    data.key("frames").integer(frames);
    data.key("keys").integer(keys);
    write_view_change(data, changed);
}

void declare_key_block_selected_data(io::DataSink &sink) {
    write_key_block_selected_data(OperatorData(sink), std::string_view{}, values::SelectMode::Replace, 0, 0, false);
}

void write_playback_data(OperatorData data, bool playing) { data.truth(playing); }

void declare_playback_data(io::DataSink &sink) { write_playback_data(OperatorData(sink), false); }

//   One navigation of the view's camera: which gesture it was, whether it went to the scene camera (held as a candidate)
//   or to the editor camera (immediate), and the numbers that were typed.
void write_view_movement_data(OperatorData data, std::string_view gesture, bool attached,
                              const std::optional<double> &dx, const std::optional<double> &dy,
                              const std::optional<int> &steps, bool changed) {
    data.key("gesture").text(gesture);
    data.key("attached").truth(attached);
    data.key("dx").nullable(dx.has_value()).number(dx.value_or(0.0));
    data.key("dy").nullable(dy.has_value()).number(dy.value_or(0.0));
    data.key("steps").nullable(steps.has_value()).integer(steps.value_or(0));
    write_view_change(data, changed);
}

void declare_view_movement_data(io::DataSink &sink) {
    write_view_movement_data(OperatorData(sink), std::string_view{}, false, std::nullopt, std::nullopt, std::nullopt,
                             false);
}

//   The attachment cell: attached, the viewport looks through the scene camera and the gestures write it; detached,
//   the framing is handed back to the editor camera seated on that same framing, so the picture does not jump.
VerdictWith<View> view_attachment_this_call_names(const op::attach_view &params, const EditData &edit, const View &view,
                                                  const session::EditStack &) {
    VerdictWith<View> answer;
    const bool was = view.attached();
    const bool now = *params.attached;
    if (now == was) {
        return view_this_call_wrote(std::move(answer), view);
    }
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const values::SceneCamera scene = scene_camera_at(edit, view, frame);
    View next = session::write_view_attachment(view, now);
    if (!now)
        next = session::write_framing_handed_back(next, editor_camera_from(scene.camera));
    return view_this_call_wrote(std::move(answer), std::move(next));
}

//   The candidate pose thrown away: the candidate cell and the drag cells of the gesture go, and no key is written.
VerdictWith<View> candidate_pose_thrown_away(const op::discard_candidate_pose &, const EditData &, const View &view,
                                             const session::EditStack &) {
    VerdictWith<View> answer;
    View next = session::write_candidate(view, GestureOverride{});
    next = session::write_gesture(next, gizmo_detail::gesture_after_drag_let_go(view.gesture()));
    return view_this_call_wrote(std::move(answer), std::move(next));
}

//   One navigation of the camera the view is looking through: free, that is the editor camera and the step is
//   immediate; attached, that is the scene camera and the step is held as a candidate until Return lands one key.
//   Neither branch writes a byte of the edit data.
VerdictWith<View> camera_this_call_moves(const op::_move_view &params, OperatorData data, const EditData &edit,
                                         const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    EditorCameraGesture gesture = EditorCameraGesture::Orbit;
    const std::string asked{*params.gesture};
    if (!mmdm::editor_camera_gesture_from(asked, &gesture))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: gesture '")
                             .literal(asked)
                             .literal("' is not one of ")
                             .literal(joined(mmdm::editor_camera_gesture_names(), " / "))
                             .literal("; nothing was done"));
    const std::string which = mmdm::editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = mmdm::editor_camera_gesture_numbers(gesture);
    const bool has_dx = static_cast<bool>(params.dx);
    const bool has_dy = static_cast<bool>(params.dy);
    const bool has_steps = static_cast<bool>(params.steps);
    if (!wanted.dx && has_dx)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: dx belongs to orbit and to pan, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if (!wanted.dy && has_dy)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: dy belongs to orbit and to pan, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if (!wanted.steps && has_steps)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: steps belongs to zoom, and this is ")
                             .literal(which)
                             .literal("; nothing was done"));
    if ((wanted.dx && !has_dx) || (wanted.dy && !has_dy))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: gesture ")
                             .literal(which)
                             .literal(" needs dx and dy (the pixel delta that was dragged); nothing was done"));
    if (wanted.steps && !has_steps)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: gesture zoom needs steps (the wheel notch count);"
                                      " nothing was done"));
    std::string no_canvas;
    const ViewportSite canvas = canvas_a_call_names(params, &no_canvas);
    if (!no_canvas.empty())
        return keep_view(std::move(answer), view, TextBuilder().literal(no_canvas));
    const int height = canvas.height;
    const float dx = static_cast<float>(params.dx.value_or(0.0));
    const float dy = static_cast<float>(params.dy.value_or(0.0));
    const long long steps = params.steps.value_or(0);
    if (wanted.steps && steps == 0)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: steps 0 scrolls nowhere (a zero notch count is not a"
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
        write_view_movement_data(data, which, true, wanted.dx ? std::optional<double>(dx) : std::nullopt,
                                 wanted.dy ? std::optional<double>(dy) : std::nullopt,
                                 wanted.steps ? std::optional<int>(static_cast<int>(steps)) : std::nullopt,
                                 written.identity() != view.identity());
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
    write_view_movement_data(data, which, false, wanted.dx ? std::optional<double>(dx) : std::nullopt,
                             wanted.dy ? std::optional<double>(dy) : std::nullopt,
                             wanted.steps ? std::optional<int>(static_cast<int>(steps)) : std::nullopt,
                             written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The framing this call seats the camera the viewport looks through on: the numbers of a camera key in the place of the
//   ones the frame the session stands on already reads. Free, the editor camera takes it and the picture jumps there at
//   once; attached, the scene camera holds it as that frame's candidate, which keypose lands as the frame's key. Neither
//   branch writes a byte of the edit data.
VerdictWith<View> view_framing_this_call_sets(const op::set_view &params, const EditData &edit, const View &view,
                                              const session::EditStack &) {
    VerdictWith<View> answer;
    const FrameIndex at = frame_this_session_stands_on(edit, view);
    const CameraParameters shown = camera_viewport_looks_through(edit, view, at).camera;
    CameraParameters framing = shown;
    std::string refusal;
    if (!camera_framing_of_a_call(params.operator_id, params, shown, &framing, &refusal))
        return keep_view(std::move(answer), view, TextBuilder().literal(refusal));
    if (view.attached()) {
        GestureOverride candidate = view.candidate();
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = framing;
        candidate.put_camera(entry);
        const View written = session::write_candidate(view, candidate);
        return view_this_call_wrote(std::move(answer), written);
    }
    const View written = session::write_editor_camera(view, editor_camera_from(framing));
    return view_this_call_wrote(std::move(answer), written);
}

//   The play cell: starting is refused while a gesture is still held, because the first beat walks the cursor off the
//   frame that gesture was started on and takes the drag away under the pointer. Stopping asks nothing.
//   The playback cell this call names: the target is the target, so asking for the state the cell already stands in
//   changes nothing and is not an error. Starting is refused by name while a gesture is still held: a beat would walk
//   the cursor off the frame the gesture was started on and take the drag away under the pointer.
VerdictWith<View> playback_this_call_turns(const op::play_pause &params, OperatorData data, const EditData &edit,
                                           const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    const bool wanted = *params.playing;
    const bool was = view.playing();
    if (wanted == was) {
        write_playback_data(data, was);
        return view_this_call_wrote(std::move(answer), view);
    }
    if (wanted) {
        TextBuilder why;
        why.literal(name_of(op)).literal(": the playback cannot start: ");
        if (gesture_in_way(edit, view, &why))
            return keep_view(std::move(answer), view,
                             why.literal(" - a beat walks the cursor off the frame the gesture was started on, so"
                                         " the gesture would be taken away under the pointer; finish the drag"
                                         " (Return writes it, Esc drops it) or let go of the pointer first; nothing"
                                         " was done and the playback is still stopped"));
    }
    write_playback_data(data, wanted);
    return view_this_call_wrote(std::move(answer), session::write_playback(view, wanted));
}

//   One bone by index: the selection is one model's, so a call that names another model first puts the selection there
//   and then clicks the bone in it.
VerdictWith<View> bone_this_call_names(const op::_select_bone &params, OperatorData data, const EditData &edit,
                                       const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    const long long index = *params.index;
    if (index < 0)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("operator '")
                             .literal(name_of(op))
                             .literal("': refusing: index must be a non-negative integer (got '")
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
    if (!model_a_call_names(edit, view, static_cast<bool>(params.model), params.model.value_or(std::string_view{}),
                            &model, &refusal))
        return keep_view(
            std::move(answer), view,
            TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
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
    write_row_selected_data(data, std::nullopt, values::RowKind::Bone, SelectMode::Replace,
                            std::optional<std::string>{main_bone_name(written, asset)},
                            std::optional<int>{static_cast<int>(index)}, std::nullopt, written, asset,
                            written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The row a key call names, with the three refusals both key calls share: a text that is not a row identity, a row
//   this session's row model does not carry, and an aggregate row, whose diamond stands for every key beneath it.
const values::Row *a_row_a_key_call_names(OperatorId op, std::string_view given, const EditData &edit,
                                          values::RowIdentity *identity, TextBuilder *why) {
    const std::string text{given};
    if (!values::parse_row_identity(text, identity)) {
        why->literal(name_of(op))
            .literal(": refusing: '")
            .literal(text)
            .literal("' is not a row identity (")
            .literal(values::row_identity_syntax_text())
            .literal("); nothing was done");
        return nullptr;
    }
    const values::Row *found = values::find_row(rows_of(edit), *identity);
    if (found == nullptr) {
        why->literal(name_of(op))
            .literal(": refusing: there is no row '")
            .literal(identity->text())
            .literal("' in this session's row model; nothing was done");
        return nullptr;
    }
    if (identity->kind == values::RowKind::Model || identity->kind == values::RowKind::Group) {
        why->literal(name_of(op))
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
VerdictWith<View> key_this_call_names(const op::_select_key &params, OperatorData data, const EditData &edit,
                                      const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    values::RowIdentity identity;
    TextBuilder why;
    const values::Row *found = a_row_a_key_call_names(op, *params.row, edit, &identity, &why);
    if (found == nullptr)
        return keep_view(std::move(answer), view, why);
    const long long frame = *params.frame;
    const std::string asked = identity.text();
    if (!values::row_holds_a_key(*found, frame))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: the row '")
                             .literal(asked)
                             .literal("' has no key at frame ")
                             .integer(frame)
                             .literal(" (its keys are on ")
                             .integer(static_cast<long long>(found->key_frames.size()))
                             .literal(" frame(s)); nothing was done"));
    values::SelectMode mode = values::SelectMode::Replace;
    const std::string mode_text{params.mode.value_or(std::string_view{})};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: mode must be one of ")
                             .literal(joined(values::select_mode_names(), ","))
                             .literal(" (got '")
                             .literal(mode_text)
                             .literal("'); nothing was done"));
    const session::SelectedKey clicked{identity, static_cast<FrameIndex>(frame)};
    const std::vector<session::SelectedKey> one(1, clicked);
    const Selection next = session::selection_after_a_key_click(view.selection(), clicked, one, mode, false);
    const View written = session::write_selection(view, next);
    write_key_selected_data(data, asked, static_cast<FrameIndex>(frame), mode,
                            static_cast<long long>(written.selection().keys.keys.size()),
                            written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   A block of one row's keys: every key the row holds inside one frame window, taken in one write and in frame order,
//   so the set it leaves is the one the same clicks leave. A dense motion is what says it has to be one call: a key at a
//   time is a set scanned and a value rebuilt per key, which is seconds where the write is a moment.
VerdictWith<View> key_block_this_call_names(const op::_select_keys &params, OperatorData data, const EditData &edit,
                                            const View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    values::RowIdentity identity;
    TextBuilder why;
    const values::Row *found = a_row_a_key_call_names(op, *params.row, edit, &identity, &why);
    if (found == nullptr)
        return keep_view(std::move(answer), view, why);
    const long long first = *params.first_frame;
    const bool bounded = static_cast<bool>(params.last_frame);
    const long long last = params.last_frame.value_or(0);
    if (bounded && last < first)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: the window cannot end at frame ")
                             .integer(last)
                             .literal(", which is before the frame it begins at (")
                             .integer(first)
                             .literal("); nothing was done"));
    values::SelectMode mode = values::SelectMode::Replace;
    const std::string mode_text{params.mode.value_or(std::string_view{})};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: mode must be one of ")
                             .literal(joined(values::select_mode_names(), ","))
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
    write_key_block_selected_data(data, identity.text(), mode, static_cast<long long>(frames.size()),
                                  static_cast<long long>(written.selection().keys.keys.size()),
                                  written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   The key set and the anchor it extends from, gone in one write: a key set is a set, so emptying it is one call and
//   not one remove per key. Every other mark of the selection stays, and so does the cursor, because a pick is not a
//   move.
VerdictWith<View> key_set_this_call_empties(const op::clear_key_selection &, const EditData &, const View &view,
                                            const session::EditStack &) {
    VerdictWith<View> answer;
    const Selection next = session::keys_cleared(view.selection());
    const View written = session::write_selection(view, next);
    return view_this_call_wrote(std::move(answer), written);
}

//   The model itself and no bone: the selection keeps the model it stands on and every mark goes.
VerdictWith<View> model_selection_stands_on(const op::_select_model &, OperatorData data, const EditData &edit,
                                            const View &view, const session::EditStack &) {
    VerdictWith<View> answer;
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
    write_selection_data(data, written, asset_of(edit, standing.index), written.identity() != view.identity());
    return view_this_call_wrote(std::move(answer), written);
}

//   One row of the row model: a model row selects the model itself, a bone row selects that bone, a morph, a
//   controller and the camera row select themselves, and a group row stands for no selection at all.
VerdictWith<View> row_this_call_names(const op::select_row &params, const EditData &edit, const View &view,
                                      const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    values::RowIdentity identity;
    const std::string text{*params.row};
    if (!values::parse_row_identity(text, &identity)) {
        //   A model's identity names a model and not a row: the row that stands on the model it names is the way out,
        //   and it is read off this scene rather than guessed.
        int by_identity = 0;
        if (model_identity_in_text(text, &by_identity)) {
            const std::size_t at = index_of_model(edit, by_identity);
            if (at < edit.models())
                return keep_view(std::move(answer), view,
                                 TextBuilder()
                                     .literal(name_of(op))
                                     .literal(": refusing: row '")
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
                             .literal(name_of(op))
                             .literal(": refusing: row '")
                             .literal(text)
                             .literal("' is not a row identity (")
                             .literal(values::row_identity_syntax_text())
                             .literal("); nothing was done"));
    }
    SelectMode mode = SelectMode::Replace;
    const std::string mode_text{params.mode.value_or(std::string_view{})};
    if (!mode_text.empty() && !values::parse_select_mode(mode_text, &mode))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: mode must be one of ")
                             .literal(joined(values::select_mode_names(), ","))
                             .literal(" (got '")
                             .literal(mode_text)
                             .literal("'); nothing was done"));
    const std::string asked = identity.text();
    const values::RowModel &rows = rows_of(edit);
    const values::Row *found = values::find_row(rows, identity);
    if (found == nullptr)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: there is no row '")
                             .literal(asked)
                             .literal("' in this session's row model (it has ")
                             .integer(static_cast<long long>(rows.rows.size()))
                             .literal(" row(s): the camera lane's row, one root row per model, one row per"
                                      " display-frame group, one ungrouped group, the morph categories, the"
                                      " controllers group - a group only where it folds two rows or more - plus the"
                                      " bones, morphs and controllers under those groups); nothing was done"));
    const values::RowKind kind = found->identity.kind;
    const session::CurrentModel standing = current_model(edit, view);
    const bool a_model_object =
        kind == values::RowKind::Bone || kind == values::RowKind::Morph || kind == values::RowKind::Controller;
    const int row_model = found->identity.model;
    if (a_model_object && standing.present && row_model != static_cast<int>(standing.index) &&
        mode != SelectMode::Replace)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: the row '")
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
                                 .literal(name_of(op))
                                 .literal(": refusing: this scene holds no model at position ")
                                 .integer(row_model)
                                 .literal("; nothing was done"));
        const View written = session::write_selection(view, selection_on_row_model(edit, view.selection(), row_model));
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Group:
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": the row '")
                             .literal(asked)
                             .literal("' is a group: a group row only expands or collapses in the structure view and"
                                      " the selection is unchanged; nothing was done"));
    case values::RowKind::Bone: {
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_bone_click(next, static_cast<BoneIndex>(found->identity.index), mode);
        const View written = session::write_selection(view, next);
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Morph: {
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_morph_click(next, found->name, mode);
        const View written = session::write_selection(view, next);
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Controller: {
        Selection next = selection_on_row_model(edit, view.selection(), row_model);
        next = session::selection_after_a_controller_click(next, found->name, mode);
        const View written = session::write_selection(view, next);
        return view_this_call_wrote(std::move(answer), written);
    }
    case values::RowKind::Camera: {
        const View written =
            session::write_selection(view, session::selection_after_a_camera_click(view.selection(), mode));
        return view_this_call_wrote(std::move(answer), written);
    }
    }
    return keep_view(std::move(answer), view,
                     TextBuilder()
                         .literal(name_of(op))
                         .literal(": refusing: the row '")
                         .literal(asked)
                         .literal("' stands for no selection of this session; nothing was done"));
}

//   Which preview this session is in: one cell of the view. The world's start point is derived from that cell by the
//   layer that walks a world, so this call writes the cell and no world.
VerdictWith<View> preview_this_call_names(const op::set_preview &params, const EditData &, const View &view,
                                          const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    const std::string name{*params.name};
    if (name != session::kPreviewExport && name != session::kPreviewRealTime)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": '")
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
    return view_this_call_wrote(std::move(answer), session::write_preview(view, name));
}

//   The renderer the frames of this run are drawn with: one cell of the view, so a call that chooses another one
//   writes the view and nothing else. Which names exist and which of them can be brought up right now is the renderer
//   table's answer, and it is asked once, here.
VerdictWith<View> render_device_this_call_names(const op::set_render_device &params, const EditData &, const View &view,
                                                const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    const std::string device{*params.device};
    install_cpu_renderer_once();
    const std::string why = cpu_render::RendererRegistry::instance().why_not_available(device);
    if (!why.empty())
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: choosing '")
                             .literal(device)
                             .literal("' would not be honoured - ")
                             .literal(why)
                             .literal(" - nothing was done, and the cell is STILL '")
                             .literal(view.render_device())
                             .literal("'"));
    const View written = session::write_render_device(view, device);
    return view_this_call_wrote(std::move(answer), written);
}

//   One panel shown or hidden: the target is the target, so asking for the state a panel already has changes nothing
//   and is not an error, and a name outside the closed set is refused by name instead of guessed.
VerdictWith<View> panel_this_call_puts_in_place(const op::switch_panel &params, const EditData &, const View &view,
                                                const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    AppPanel panel = AppPanel::Viewport;
    const std::string which{*params.panel};
    if (!session::app_panel_from_name(which, &panel))
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: panel '")
                             .literal(which)
                             .literal("' is not one of ")
                             .literal(joined(session::app_panel_names(), " / "))
                             .literal("; nothing was done"));
    const bool value = *params.on;
    AppViewFlags panels = view.panels();
    bool *flag = session::panel_cell(&panels, panel);
    if (flag == nullptr)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal("view '")
                             .literal(session::app_panel_name(panel))
                             .literal("' has no cell in this session (that is a defect, not a typo)"));
    *flag = value;
    return view_this_call_wrote(std::move(answer), session::write_panels(view, panels));
}

//   The four display switches: the handles over the selected bone, the world grid, the three world axes and the overlay
//   layer (the selected model's bone markers together with the scene camera's gizmo). They are one cell of the view, so
//   they are written through that cell's door, and a call that names none of them is refused rather than counted as a
//   press.
VerdictWith<View> display_this_call_shows(const op::render_display &params, const EditData &, const View &view,
                                          const session::EditStack &) {
    const OperatorId op = params.operator_id;
    VerdictWith<View> answer;
    cpu_render::DisplayOptions wanted = view.display();
    bool overlay = view.overlay();
    if (params.gizmo)
        wanted.gizmo = *params.gizmo;
    if (params.grid)
        wanted.grid = *params.grid;
    if (params.axes)
        wanted.axes = *params.axes;
    if (params.overlay)
        overlay = *params.overlay;
    const bool named = static_cast<bool>(params.gizmo) || static_cast<bool>(params.grid) ||
                       static_cast<bool>(params.axes) || static_cast<bool>(params.overlay);
    if (!named)
        return keep_view(std::move(answer), view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: it has to name at least one of gizmo / grid /"
                                      " axes / overlay (a call that changes nothing is refused rather than"
                                      " counted as a press); nothing was done"));
    const View written = session::write_display(view, wanted, overlay);
    return view_this_call_wrote(std::move(answer), written);
}

}

MMDM_BIND(set_view, view_framing_this_call_sets, nullptr, declare_nothing,
          "seat the camera the view looks through on the framing this call names. Free, the editor camera takes "
          "the numbers and the picture jumps there at once; attached, the scene camera holds them as a candidate "
          "that is landed as its key. It writes no edit data and not one byte of a project file: a framing is a "
          "way of looking, the same as a gesture")

std::vector<std::string> preview_choices() { return {session::kPreviewExport, session::kPreviewRealTime}; }

std::string render_device_parameter_help() {
    return TextBuilder()
        .literal("the renderer this run draws its frames with, one of ")
        .literal(joined(session::render_device_names(), ", "))
        .literal("; a name this build of the program does not carry, or cannot bring up right now, is refused by name")
        .take();
}

std::vector<std::string> render_device_choices() { return session::render_device_names(); }

std::vector<std::string> editor_camera_gesture_choices() { return mmdm::editor_camera_gesture_names(); }

std::string key_row_parameter_help() {
    return TextBuilder()
        .literal("the row the key belongs to: ")
        .literal(values::row_identity_syntax_text())
        .literal(". The model row and the display-frame groups are an aggregate: a diamond on them says 'this frame"
                 " has keys' and is refused here")
        .take();
}

std::string row_selection_parameter_help() {
    return TextBuilder()
        .literal("the row to select: ")
        .literal(values::row_identity_syntax_text())
        .literal(". A group row stands for no selection in this session and is refused by name")
        .take();
}

std::vector<std::string> select_mode_choices() { return values::select_mode_names(); }

std::vector<std::string> panel_choices() { return session::app_panel_names(); }

MMDM_BIND(set_preview, preview_this_call_names, nullptr, declare_nothing,
          "set which preview this session is in. It is one cell of the view and not an edit: no dirty flag, and "
          "the cell does not travel with a project file. The world's start point follows this cell")

MMDM_BIND(set_render_device, render_device_this_call_names, nullptr, declare_nothing,
          "choose the renderer this run draws its frames with. It is one cell of the view and not an edit: no "
          "dirty flag, and the cell does not travel with a project file. It starts at the gpu renderer when the "
          "run has a real window and the cpu raster otherwise")

MMDM_BIND(attach_view, view_attachment_this_call_names, nullptr, declare_nothing,
          "attach the preview view to the scene camera, or detach it. Attached, the viewport draws the scene "
          "camera's framing at this frame and edits the scene camera; detached, the framing returns to the editor "
          "camera without a jump. It is view state, not edit data: not a byte of a project file")

MMDM_BIND(discard_candidate_pose, candidate_pose_thrown_away, nullptr, declare_nothing,
          "throw away the held candidate pose: no key is written and the frame goes back to the pose the keys put "
          "there; with no candidate pose held it changes nothing")

MMDM_BIND(_move_view, camera_this_call_moves, nullptr, declare_view_movement_data,
          "move the camera the view is looking through by one navigation. Free, it moves the editor camera "
          "immediately; attached, it moves the scene camera and holds the gesture as a candidate until it is "
          "landed as that frame's camera key. Neither stops at a bound, and a dolly passes through the look-at. "
          "Its data is the gesture, whether the view is attached, the movement it was given (dx and dy for orbit "
          "or pan, steps for zoom, the others null) and whether the view moved; written and no_op tell which")

MMDM_BIND(play_pause, playback_this_call_turns, nullptr, declare_playback_data,
          "put the playback cell where this call names it. Asking for the state it already stands in changes "
          "nothing instead of writing. It writes no edit data and not one byte of a project file; playback state "
          "is not edit data. Starting is refused by name while a gesture is still held. It answers whether the "
          "playback is playing")

MMDM_BIND(_select_bone, bone_this_call_names, nullptr, declare_row_selected_data,
          "select a bone by index. The selection is a set of bones in the order they were clicked, and the last "
          "one is the main selection. It is the view's own: not a byte of a project file, and an index the "
          "skeleton does not carry is refused by name instead of clamped. Its data is the bone's name and index, "
          "the mode, every cell of the selection it left behind (model, bones, main_bone, morphs, controller, "
          "camera, keys) and whether the view moved; written and no_op tell which")

MMDM_BIND(_select_key, key_this_call_names, nullptr, declare_key_selected_data,
          "select the key one row holds at one frame and leave the cursor where it stands. The selected keys are "
          "the view's own (not a byte of a project file). Its data is the row, the frame, the mode, how many keys "
          "the key selection holds afterwards, and whether the view moved; written and no_op tell which")

MMDM_BIND(_select_keys, key_block_this_call_names, nullptr, declare_key_block_selected_data,
          "select every key one row holds inside one frame window, in one write: the window's keys in frame "
          "order, with its last key as both main selection and anchor. A window that holds no key of the row "
          "selects nothing and says no_op. Its data is the row, the mode, how many keys the window held, how many "
          "keys the key selection holds afterwards, and whether the view moved; written and no_op tell which")

MMDM_BIND(clear_key_selection, key_set_this_call_empties, nullptr, declare_nothing,
          "empty the current key selection: the keys and the anchor are cleared, while the selected model, bones, "
          "controller, morphs and camera stay as they are and the cursor does not move. A selection is not edit "
          "data and writes not one byte of a project file")

MMDM_BIND(_select_model, model_selection_stands_on, nullptr, declare_selection_data,
          "select the model itself, with no bone selected; the current model stays where it is and the bone "
          "selection clears. It is the view's own: not a byte of a project file. Its data is every cell of the "
          "selection it left behind (model, bones, main_bone, morphs, controller, camera, keys) and whether the "
          "view moved; written and no_op tell which")

MMDM_BIND(select_row, row_this_call_names, nullptr, declare_nothing,
          "select what one row of the row model stands for: a bone, morph, controller, model or the scene camera. "
          "The selection is a set of bones in click order, and the last one is the main selection. It is the "
          "view's own (not a byte of a project file), and a group row is refused by name")

MMDM_BIND(switch_panel, panel_this_call_puts_in_place, nullptr, declare_nothing,
          "show or hide one panel; asking for the state it already has changes nothing and is not an error. It "
          "changes a way of looking, not edit data: not one byte of a project file")

MMDM_BIND(render_display, display_this_call_shows, nullptr, declare_nothing,
          "switch which display layers a drawn frame goes through. It changes a way of looking, not the edit data: "
          "not one byte of the project file")

}
}
