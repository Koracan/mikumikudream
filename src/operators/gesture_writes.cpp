#include "operators/gesture_writes.h"

#include "core/gesture_override.h"
#include "eval/camera_components.h"
#include "eval/pose_components.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/scene_camera.h"
#include "session/selection.h"
#include "io/text_spelling.h"
#include "session/view_write.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::CurrentModel;
using session::FixedAxisProjection;
using session::View;

//   The facts of a pose component: the bone and the frame it belongs to, the held candidate when the call only holds, and
//   the key the call wrote when it lands. A commit hands the key to the one bone-key writer, so the numbers it carries are
//   written by that writer and not a second time here.
void write_the_pose_component_data(OperatorData &data, const std::string &bone, FrameIndex frame,
                                   const std::string &component, double value, bool held,
                                   const FixedAxisProjection &projection, const BoneKeyOutcome &outcome) {
    if (held) {
        data.key("held").truth(true);
        data.key("bone").text(bone);
        data.key("frame").integer(static_cast<long long>(frame));
        data.key("component").text(component);
        data.key("value").number(value);
    } else if (data.writing()) {
        write_the_key_data(*data.sink, bone, frame, outcome);
    }
    if (projection.applied) {
        data.key("axis").begin_array();
        data.number(projection.axis.x);
        data.number(projection.axis.y);
        data.number(projection.axis.z);
        data.end_array();
        data.key("kept_degrees").number(projection.kept_degrees);
        data.key("dropped_degrees").number(projection.dropped_degrees);
    }
}

//   The facts of a held camera number: the frame and the number the candidate carries. A commit's facts are the ones the
//   one camera-key writer writes, because that is the door the key goes through.
void write_the_held_camera_data(OperatorData &data, const std::string &component, FrameIndex frame, double value) {
    data.key("held").truth(true);
    data.key("component").text(component);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("value").number(value);
}

//   The facts of a held morph weight. A weight the call had to pull into [0, 1] is the value that warned.
void write_the_held_morph_data(OperatorData &data, const std::string &morph, FrameIndex frame, double weight,
                               bool clamped) {
    data.key("held").truth(true);
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("weight").number(weight);
    if (clamped)
        data.key("clamped").number(weight);
}

AnswerWith<EditData, View> a_component_answer(EditData edit, View view) {
    AnswerWith<EditData, View> answer;
    answer.edit() = std::move(edit);
    answer.view() = std::move(view);
    return answer;
}

AnswerWith<EditData, View> a_component_refusal(const EditData &edit, const View &view, const std::string &why) {
    return keep_both(AnswerWith<EditData, View>{}, edit, view, why);
}

//   The candidate a commit throws away: once the number is a key, the value the gesture held would be read over it and
//   the frame would show something the keys do not say. A view that holds no candidate comes back byte for byte, because
//   a view's identity is computed from its cells.
View candidate_dropped(const View &view) { return session::write_the_candidate(view, GestureOverride{}); }

//   The frame these calls land on: the one the session stands on, pulled into the document's own range. A number typed
//   into the panel belongs to the frame the panel shows, and the panel shows the frame the session stands on.
FrameIndex frame_the_number_lands_on(const EditData &edit, const View &view) {
    return frame_this_session_stands_on(edit, view);
}

//   The model the selection stands on, with the three cells a key write reads. A scene with no model, or a selection that
//   stands on none, leaves every cell empty and the caller refuses in its own words.
ModelCells model_under_the_selection(const EditData &edit, const View &view) {
    ModelCells cells;
    const CurrentModel standing = current_model(edit, view);
    if (!standing.present)
        return cells;
    cells.index = standing.index;
    cells.model = edit.model_at(standing.index);
    cells.motion = edit.motion_of(standing.index);
    cells.asset = asset_of(edit, standing.index);
    return cells;
}

//   One pose component of the selected bone: the number the properties panel types. A commit lands that one number in
//   this frame's key of that bone, and the half of the key the call did not name stays the one the key (or the motion's
//   own sampling) already carries, so a typed number never rewrites the other half. A preview holds the same number as
//   the gesture candidate, which the evaluation reads over the motion, so what a preview shows is what a commit writes.
AnswerWith<EditData, View> pose_component_written(const Params &params, OperatorData data, const EditData &edit,
                                                  const View &view, const session::EditStack &) {
    const bool lands = param_text(params, "phase") != "preview";
    const std::string component{param_text(params, "component")};
    const double value = param_number(params, "value");
    const std::string what =
        std::string(lands ? "change number (" : "preview number (") + component + " = " + io::number_text(value) + ")";
    if (edit.models() == 0)
        return a_component_refusal(
            edit, view,
            "edit_pose: refusing: " + what +
                (lands ? ": this scene holds no model - a pose component is a key of one model's motion, and there is"
                         " no such key to write"
                       : ": this scene holds no model - a candidate pose is a rotation of a bone, and this scene has"
                         " none to preview it on"));
    const ModelCells cells = model_under_the_selection(edit, view);
    if (cells.asset == nullptr || cells.motion == nullptr)
        return a_component_refusal(edit, view,
                                   "edit_pose: refusing: " + what +
                                       ": the model the selection stands on names no skeleton and no motion this"
                                       " scene parsed, so there is no key to write and no candidate to hold");
    const BoneIndex bone = view.selection().main_bone();
    if (bone < 0 || static_cast<std::size_t>(bone) >= cells.asset->skeleton.bones.size())
        return a_component_refusal(
            edit, view,
            "edit_pose: refusing: " + what +
                (lands
                     ? ": NO BONE IS SELECTED YET - on which bone should this number be written? (click a bone in the"
                       " viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)"
                     : ": NO BONE IS SELECTED YET - on which bone should this number be previewed? (click a bone in the"
                       " viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)"));
    const int slot = pose_component_slot(component);
    if (slot < 0)
        return a_component_refusal(edit, view,
                                   "edit_pose: refusing: " + what + ": that is not a pose component (only " +
                                       pose_component_names_text(" / ") + ")");
    if (!std::isfinite(value))
        return a_component_refusal(edit, view,
                                   "edit_pose: refusing: " + what +
                                       ": that is not a finite number, and a pose component has to be one");
    const Bone &bone_here = cells.asset->skeleton.bones[static_cast<std::size_t>(bone)];
    const bool rotates = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    const std::string bone_name = bone_here.name;
    if (!session::gesture_applies_to(bone_here, rotates))
        return a_component_refusal(
            edit, view,
            "edit_pose: refusing: " + what + ": refusing to write the " + (rotates ? "rotation" : "translation") +
                " component " + component + " of bone #" + std::to_string(bone) + " '" + bone_name +
                "': this bone's own bits say it cannot be " + (rotates ? "rotated" : "moved") +
                ", so the panel's number does not apply to it; NOTHING was written and the undo stack did not move");
    const FrameIndex frame = frame_the_number_lands_on(edit, view);
    const std::vector<ModelEvaluation> &poses = gizmo_detail::pose_before_write_back(edit, view, frame);
    if (cells.index >= poses.size() || static_cast<std::size_t>(bone) >= poses[cells.index].bones.size())
        return a_component_refusal(edit, view,
                                   "edit_pose: refusing: " + what + ": frame " +
                                       std::to_string(static_cast<int>(frame)) + " has no evaluated pose for bone #" +
                                       std::to_string(bone));
    const BonePose &pose = poses[cells.index].bones[static_cast<std::size_t>(bone)];
    const int translation_slots = pose_translation_component_count();
    Vec3 translation = pose.anim_translate;
    Quat rotation = pose.anim_rotate;
    bool holds_translation = false;
    bool holds_rotation = false;
    FixedAxisProjection projection;
    if (slot < translation_slots) {
        holds_translation = true;
        (&translation.x)[slot] = static_cast<float>(value);
    } else {
        holds_rotation = true;
        (&rotation.x)[slot - translation_slots] = static_cast<float>(value);
        projection = session::project_onto_the_fixed_axis(bone_here, rotation);
        rotation = projection.rotation;
    }
    if (!lands) {
        GestureOverrideBone entry;
        entry.bone = bone;
        entry.has_translation = holds_translation;
        entry.translation = translation;
        entry.has_rotation = holds_rotation;
        entry.rotation = rotation;
        GestureOverride candidate = GestureOverride{}.placed_on(frame, view.selection().model_identity);
        candidate.put(entry);
        write_the_pose_component_data(data, bone_name, frame, component, value, true, projection, BoneKeyOutcome{});
        return a_component_answer(edit, session::write_the_candidate(view, candidate));
    }
    BoneKeyOutcome written = bone_key_written(edit, cells, "motion_set_key", BoneKeyEditKind::Set, bone_name, frame,
                                              holds_translation, translation, holds_rotation, vec4(rotation));
    if (!written.ok)
        return a_component_refusal(edit, view, "edit_pose: refusing: " + what + " was refused:" + written.refusal);
    const View dropped = candidate_dropped(view);
    write_the_pose_component_data(data, bone_name, frame, component, value, false, projection, written);
    if (!written.changed)
        return a_component_answer(edit, dropped);
    return a_component_answer(std::move(*written.value), dropped);
}

//   One number of the scene camera's framing. A commit writes this frame's whole camera key - the framing the viewport
//   reads with that one number replaced - through the one camera-key door, so the curves, the whole degree of field of
//   view and "a key at that frame is replaced whole" are the ones that door already owns. A preview holds the same
//   framing as the gesture candidate, which the assembly, the picking and the camera gizmo read.
AnswerWith<EditData, View> camera_number_written(const Params &params, OperatorData data, const EditData &edit,
                                                 const View &view, const session::EditStack &history) {
    const bool lands = param_text(params, "phase") != "preview";
    const std::string component{param_text(params, "component")};
    const double value = param_number(params, "value");
    const std::string what = std::string(lands ? "write a camera number (" : "hold a camera number (") + component +
                             " = " + io::number_text(value) + ")";
    if (lands && view.playing())
        return a_component_refusal(edit, view,
                                   "edit_camera: refusing: " + what +
                                       ": the PLAYBACK is RUNNING - the frame a key would land on is whichever frame"
                                       " the playback has walked to by then, so it is not the frame this number was"
                                       " typed on (stop the playback first); NOTHING was written and the undo stack"
                                       " did not move");
    const FrameIndex frame = frame_the_number_lands_on(edit, view);
    CameraParameters framing = scene_camera_at(edit, view, frame).camera;
    framing.frame = frame;
    std::string problem;
    if (!set_camera_component(&framing, camera_component_slot(component), value, &problem))
        return a_component_refusal(edit, view,
                                   "edit_camera: refusing: " + what + " was refused: " + problem +
                                       (lands ? "; NOTHING was written and the undo stack did not move"
                                              : "; NOTHING was held, the undo stack did not move and the picture is the"
                                                " framing this frame already has"));
    if (!lands) {
        //   The framing is the candidate's own cell: the assembly, the picking and the camera gizmo read it there, so a
        //   preview that wrote an empty candidate would leave the picture on the framing the frame already has.
        GestureOverride candidate = GestureOverride{}.placed_on(frame, view.selection().model_identity);
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = framing;
        candidate.put_camera(entry);
        write_the_held_camera_data(data, component, frame, value);
        return a_component_answer(edit, session::write_the_candidate(view, candidate));
    }
    AnswerWith<EditData> written = camera_key_written(framing_as_a_key(framing), data, edit, view, history);
    if (!written.ok)
        return a_component_refusal(edit, view, written.error);
    return a_component_answer(written.edit(), candidate_dropped(view));
}

//   One morph weight. A commit writes this frame's morph key through the one morph-key door; a preview holds the weight
//   as the gesture candidate the evaluation reads after the motion's own sampled weight, so the picture is the one those
//   keys make. The candidate a drag holds on another bone is kept when it belongs to this model, and dropped when it does
//   not: a candidate belongs to one frame and one model.
AnswerWith<EditData, View> morph_weight_written(const Params &params, OperatorData data, const EditData &edit,
                                                const View &view, const session::EditStack &history) {
    const bool lands = param_text(params, "phase") == "commit";
    const std::string morph{param_text(params, "morph")};
    const double asked = param_number(params, "weight");
    //   A weight outside [0, 1] is not a larger weight, it is not a weight: the evaluation reads the held number as it
    //   is, so holding 5 would draw a five-times mesh no key could ever say. Every phase lands the nearer end of the
    //   slider's range instead, and the answer names the number that was typed beside the one held.
    const std::string what = std::string(lands ? "key morph weight (" : "hold morph weight (") + io::quote(morph) +
                             " = " + io::number_text(asked) + ")";
    if (edit.models() == 0)
        return a_component_refusal(edit, view,
                                   "edit_morph: refusing: " + what +
                                       ": this scene holds no model - a morph belongs to one model, so there is no"
                                       " weight of it to hold");
    if (!std::isfinite(asked))
        return a_component_refusal(edit, view,
                                   "edit_morph: refusing: " + what +
                                       ": a morph weight that is not a finite number has no nearer end to be"
                                       " held at; NOTHING was held and the undo stack did not move");
    const double weight = std::clamp(asked, 0.0, 1.0);
    const bool clamped = weight != asked;
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_component_refusal(edit, view, "edit_morph: refusing: " + what + ": " + why);
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_component_refusal(
            edit, view,
            "edit_morph: refusing: " + what + ": " + model_cell(edit, cells.asset, cells.index) +
                " carries no morph named " + io::quote(morph) + " (" + std::to_string(cells.asset->morphs.size()) +
                " morph(s)) - a weight is keyed by a morph this model wrote down, and creating one"
                " is a separate operation; NOTHING was held and the undo stack did not move");
    const FrameIndex frame = frame_the_number_lands_on(edit, view);
    if (lands) {
        const Operator &morph_op = operator_named("motion_set_morph_key");
        Params key;
        put_param(key, morph_op, "morph", morph);
        put_param(key, morph_op, "frame", static_cast<long long>(frame));
        put_param(key, morph_op, "weight", weight);
        put_param(key, morph_op, "model", model_identity_cell(edit, cells.index));
        AnswerWith<EditData> written = morph_key_set(key, data, edit, view, history);
        if (!written.ok)
            return a_component_refusal(edit, view, written.error);
        if (clamped)
            data.key("clamped").number(weight);
        return a_component_answer(written.edit(), candidate_dropped(view));
    }
    const int identity = cells.model == nullptr ? 0 : cells.model->model_identity();
    GestureOverride candidate = view.candidate();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(frame, identity);
    GestureOverrideMorph entry;
    entry.name = morph;
    entry.weight = static_cast<float>(weight);
    candidate.put_morph(entry);
    write_the_held_morph_data(data, morph, frame, weight, clamped);
    return a_component_answer(edit, session::write_the_candidate(view, candidate));
}

using PoseComponentWrite = decltype(&pose_component_written);
using CameraNumberWrite = decltype(&camera_number_written);
using MorphWeightWrite = decltype(&morph_weight_written);

//   The face and the form are read off the implementations and never written in a declaration: these lines are what
//   proves it. Each of the three lands one number in the edit data and drops the candidate, so each writes both cells and
//   neither touches a cell of this layer's state.
static_assert(writes_of_the_implementation<PoseComponentWrite> == Writes{true, true, false});
static_assert(writes_of_the_implementation<CameraNumberWrite> == Writes{true, true, false});
static_assert(writes_of_the_implementation<MorphWeightWrite> == Writes{true, true, false});
static_assert(!touches_the_state_of_the_implementation<PoseComponentWrite>);
static_assert(!touches_the_state_of_the_implementation<CameraNumberWrite>);
static_assert(!touches_the_state_of_the_implementation<MorphWeightWrite>);

template <class Implementation> Operator a_component_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_gesture_writes() {
    Operator pose = a_component_write("edit_pose", pose_component_written);
    pose.summary =
        "set one pose component of the selected bone: edit_pose(component, value, phase). A commit lands the"
        " number in this frame's key of that bone and drops the candidate a gesture was holding; a preview"
        " holds the number as the gesture candidate, which the evaluation reads before the appends and the IK. A"
        " commit's data says what happened: no_op means the key already carried exactly the numbers this call names, so"
        " nothing was written and no step was recorded; written means the key was written, and action says whether it"
        " was inserted or replaced";
    pose.params = {
        OperatorParam{"component", true, "which pose component of the selected bone to set",
                      pose_component_names_text(","), ParamType::Text, false},
        OperatorParam{"value", true, "the new value of that component, as a decimal number", "", ParamType::Number,
                      false},
        OperatorParam{"phase", false,
                      "commit (the default) writes the key and lands one undo entry; preview holds the number"
                      " as the gesture override while the field is being typed (no key, no undo entry, no"
                      " replay)",
                      "commit,preview", ParamType::Text, false}};
    pose.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        FixedAxisProjection projected;
        projected.applied = true;
        write_the_pose_component_data(data, std::string(), 0, std::string(), 0.0, true, projected, BoneKeyOutcome{});
        BoneKeyOutcome moved;
        moved.changed = true;
        moved.inserted = true;
        moved.wrote_translation = true;
        moved.wrote_rotation = true;
        moved.ik_link_translation_only = true;
        write_the_pose_component_data(data, std::string(), 0, std::string(), 0.0, false, FixedAxisProjection{}, moved);
        write_the_pose_component_data(data, std::string(), 0, std::string(), 0.0, false, FixedAxisProjection{},
                                      BoneKeyOutcome{});
    };
    add_operator(pose);

    Operator camera = a_component_write("edit_camera", camera_number_written);
    camera.summary =
        "set one number of the scene camera's framing: edit_camera(component, value, phase). One key is the whole"
        " framing (six numbers), so a commit writes this frame's framing with that one number replaced, through the one"
        " camera-key door (linear curves, a whole degree of field of view, a key at that frame replaced whole); a preview"
        " holds the framing as the gesture candidate and writes no key. The conversion a person reads in the window"
        " (degrees, a positive distance) lives in the window: this entry speaks only the data layer's language. A"
        " commit's data says what happened: no_op means the track already carried exactly this framing at that frame,"
        " so nothing was written and no step was recorded; written means the key was written, and action says whether"
        " it was inserted or replaced";
    camera.params = {
        OperatorParam{"component", true, "which number of the scene camera's framing to set",
                      camera_component_names_text(","), ParamType::Text, false},
        OperatorParam{"value", true,
                      "the new value of that number, in the data layer's own language: radians for an angle"
                      " (not degrees), the MMD camera's own distance (NEGATIVE means the eye stands in front"
                      " of the look-at point), whole degrees for the field of view, 1 / 0 for the"
                      " perspective switch",
                      "", ParamType::Number, false},
        OperatorParam{"phase", false,
                      "commit (the default) writes this frame's whole camera key through the same writer the"
                      " Return uses and lands one undo entry; preview holds the number as the gesture"
                      " candidate (the framing the assembly, the pick and the camera gizmo read) with no key"
                      " and no undo entry",
                      "commit,preview", ParamType::Text, false}};
    camera.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_held_camera_data(data, std::string(), 0, 0.0);
        const CameraKeyframe key;
        write_the_camera_key_data(data, key, true, true);
        write_the_camera_key_data(data, key, true, false);
        write_the_camera_key_data(data, key, false, false);
    };
    add_operator(camera);

    Operator morph = a_component_write("edit_morph", morph_weight_written);
    morph.summary =
        "hold one morph weight as the gesture candidate: edit_morph(morph, weight, phase, model). The picture is the one"
        " those keys make, and Return writes it into a morph key through the one morph-key door; with phase=commit the key"
        " is written by that same door in one transaction. A commit's data says what happened: no_op means the frame"
        " already carried exactly that weight, so nothing was written and no step was recorded; written means the key"
        " was written, and action says whether it was inserted or replaced";
    morph.params = {
        OperatorParam{"morph", true, "the morph whose weight is held, by the name this model wrote down", "",
                      ParamType::Text, false},
        OperatorParam{"weight", true,
                      "the weight to hold; a number outside [0, 1] is held at the nearer end of that range, and the"
                      " answer says which number was typed",
                      "", ParamType::Number, false},
        OperatorParam{"phase", false,
                      "preview (the default) holds the weight as the gesture candidate while the field is"
                      " being typed (no key, no undo entry, no replay); commit writes it as this frame's"
                      " morph key and lands one undo entry through the same door the Return uses",
                      "preview,commit", ParamType::Text, false},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text, false}};
    morph.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_held_morph_data(data, std::string(), 0, 0.0, true);
        write_the_morph_key_data(data, std::string(), 0, 0.0, true, true);
        write_the_morph_key_data(data, std::string(), 0, 0.0, true, false);
        write_the_morph_key_data(data, std::string(), 0, 0.0, false, false);
    };
    add_operator(morph);
}

}
}
