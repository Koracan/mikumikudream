#include "operators/gesture_writes.h"

#include "core/gesture_override.h"
#include "core/log_line.h"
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

//   What every one of the three answers with: the edit data it wrote, the account of that write, and the view whose
//   candidate it dropped, so a refusal hands both cells back as they came in.
AnswerWith<EditData, View> a_component_answer(EditData edit, WriteAccount deltas, View view, const std::string &text) {
    AnswerWith<EditData, View> answer;
    answer.edit() = std::move(edit);
    answer.deltas = std::move(deltas);
    answer.view() = std::move(view);
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = text;
    answer.log.assign(1, log_line(LogLevel::Ok, text));
    return answer;
}

AnswerWith<EditData, View> a_component_refusal(const EditData &edit, const View &view, const std::string &why) {
    AnswerWith<EditData, View> answer;
    answer.reading.shape = AnswerShape::Text;
    return keep_both(std::move(answer), edit, view, why);
}

//   The candidate a commit throws away: once the number is a key, the value the gesture held would be read over it and
//   the frame would show something the keys do not say. A view that holds no candidate comes back byte for byte, because
//   a view's identity is computed from its cells.
View the_candidate_dropped(const View &view) { return session::write_the_candidate(view, GestureOverride{}); }

//   The frame these calls land on: the one the session stands on, pulled into the document's own range. A number typed
//   into the panel belongs to the frame the panel shows, and the panel shows the frame the session stands on.
FrameIndex the_frame_the_number_lands_on(const EditData &edit, const View &view) {
    return the_frame_this_session_stands_on(edit, view);
}

//   The model the selection stands on, with the three cells a key write reads. A scene with no model, or a selection that
//   stands on none, leaves every cell empty and the caller refuses in its own words.
ModelCells the_model_under_the_selection(const EditData &edit, const View &view) {
    ModelCells cells;
    const CurrentModel standing = the_current_model(edit, view);
    if (!standing.present)
        return cells;
    cells.index = standing.index;
    cells.model = edit.model_at(standing.index);
    cells.motion = edit.motion_of(standing.index);
    cells.asset = the_asset_of(edit, standing.index);
    return cells;
}

std::string the_projection_clause(const FixedAxisProjection &projection) {
    if (!projection.applied)
        return std::string();
    return "; this bone wrote down the fixed axis (" + io::vec3_text(projection.axis) +
           ") and turns around no other, so the typed rotation was projected onto it: " +
           io::number_text(projection.kept_degrees) + " deg kept about that axis and " +
           io::number_text(projection.dropped_degrees) + " deg of swing dropped (the key holds the projected rotation)";
}

//   One pose component of the selected bone: the number the properties panel types. A commit lands that one number in
//   this frame's key of that bone, and the half of the key the call did not name stays the one the key (or the motion's
//   own sampling) already carries, so a typed number never rewrites the other half. A preview holds the same number as
//   the gesture candidate, which the evaluation reads over the motion, so what a preview shows is what a commit writes.
AnswerWith<EditData, View> the_pose_component_written(const Params &params, const EditData &edit, const View &view,
                                                      const session::EditStack &) {
    const bool lands = param_text(params, "phase") != "preview";
    const std::string component = param_text(params, "component");
    double value = 0.0;
    (void)param_number(params, "edit_pose", "value", &value);
    const std::string what =
        std::string(lands ? "change number (" : "preview number (") + component + " = " + io::number_text(value) + ")";
    if (edit.models() == 0)
        return a_component_refusal(
            edit, view,
            what + (lands
                        ? ": this scene holds no model - a pose component is a key of one model's motion, and there is"
                          " no such key to write"
                        : ": this scene holds no model - a candidate pose is a rotation of a bone, and this scene has"
                          " none to preview it on"));
    const ModelCells cells = the_model_under_the_selection(edit, view);
    if (cells.asset == nullptr || cells.motion == nullptr)
        return a_component_refusal(edit, view,
                                   what + ": the model the selection stands on names no skeleton and no motion this"
                                          " scene parsed, so there is no key to write and no candidate to hold");
    const BoneIndex bone = view.selection().main_bone();
    if (bone < 0 || static_cast<std::size_t>(bone) >= cells.asset->skeleton.bones.size())
        return a_component_refusal(
            edit, view,
            what +
                (lands
                     ? ": NO BONE IS SELECTED YET - on which bone should this number be written? (click a bone in the"
                       " viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)"
                     : ": NO BONE IS SELECTED YET - on which bone should this number be previewed? (click a bone in the"
                       " viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)"));
    const int slot = pose_component_slot(component);
    if (slot < 0)
        return a_component_refusal(
            edit, view, what + ": that is not a pose component (only " + pose_component_names_text(" / ") + ")");
    if (!std::isfinite(value))
        return a_component_refusal(edit, view,
                                   what + ": that is not a finite number, and a pose component has to be one");
    const Bone &bone_here = cells.asset->skeleton.bones[static_cast<std::size_t>(bone)];
    const bool rotates = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    const std::string bone_name = bone_here.name;
    if (!session::the_gesture_applies_to(bone_here, rotates))
        return a_component_refusal(
            edit, view,
            what + ": refusing to write the " + (rotates ? "rotation" : "translation") + " component " + component +
                " of bone #" + std::to_string(bone) + " '" + bone_name + "': this bone's own bits say it cannot be " +
                (rotates ? "rotated" : "moved") +
                ", so the panel's number does not apply to it; NOTHING was written and the undo stack did not move");
    const FrameIndex frame = the_frame_the_number_lands_on(edit, view);
    const std::vector<ModelEvaluation> &poses = gizmo_detail::the_pose_before_write_back(edit, view, frame);
    if (cells.index >= poses.size() || static_cast<std::size_t>(bone) >= poses[cells.index].bones.size())
        return a_component_refusal(edit, view,
                                   what + ": frame " + std::to_string(static_cast<int>(frame)) +
                                       " has no evaluated pose for bone #" + std::to_string(bone));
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
        return a_component_answer(edit, WriteAccount{}, session::write_the_candidate(view, candidate),
                                  what + ": bone #" + std::to_string(bone) + " " + io::quote(bone_name) + " frame " +
                                      std::to_string(static_cast<int>(frame)) +
                                      " is held as the gesture override (the evaluation reads it after the motion and"
                                      " before the appends and the IK, so the child bones, the appends and the IK"
                                      " follow); no key, no undo entry, no replay, nothing in the project file" +
                                      the_projection_clause(projection));
    }
    const BoneKeyOutcome written =
        the_bone_key_written(edit, cells, "motion_set_key", BoneKeyEditKind::Set, bone_name, frame, holds_translation,
                             translation, holds_rotation, the_vec4(rotation));
    if (!written.ok)
        return a_component_refusal(edit, view, what + " was refused:" + written.refusal);
    const View dropped = the_candidate_dropped(view);
    if (!written.changed)
        return a_component_answer(edit, WriteAccount{}, dropped, what + ": " + written.note);
    const std::string text = what + ": bone #" + std::to_string(bone) + " " + io::quote(bone_name) + " frame " +
                             std::to_string(static_cast<int>(frame)) + " written into the motion (" + written.note +
                             "); one key is one step, the candidate the gesture held is gone, and the undo history is"
                             " the one this session already had";
    AnswerWith<EditData, View> answer = a_component_answer(written.value, std::move(written.deltas), dropped, text);
    if (!written.warning.empty())
        answer.log.push_back(log_line(LogLevel::Warn, written.warning));
    return answer;
}

std::string the_framing_text(const CameraParameters &framing) {
    return "look-at (" + io::vec3_text(framing.look_at) + "), angle (" + io::vec3_text(framing.angle) +
           ") radians, distance " + io::number_text(framing.distance) + ", field of view " +
           io::number_text(framing.fov_degrees) + " degrees, perspective " + (framing.perspective ? "on" : "off");
}

//   One number of the scene camera's framing. A commit writes this frame's whole camera key - the framing the viewport
//   reads with that one number replaced - through the one camera-key door, so the curves, the whole degree of field of
//   view and "a key at that frame is replaced whole" are the ones that door already owns. A preview holds the same
//   framing as the gesture candidate, which the assembly, the picking and the camera gizmo read.
AnswerWith<EditData, View> the_camera_number_written(const Params &params, const EditData &edit, const View &view,
                                                     const session::EditStack &history) {
    const bool lands = param_text(params, "phase") != "preview";
    const std::string component = param_text(params, "component");
    double value = 0.0;
    (void)param_number(params, "edit_camera", "value", &value);
    const std::string what = std::string(lands ? "write a camera number (" : "hold a camera number (") + component +
                             " = " + io::number_text(value) + ")";
    if (lands && view.playing())
        return a_component_refusal(edit, view,
                                   what + ": the PLAYBACK is RUNNING - the frame a key would land on is whichever frame"
                                          " the playback has walked to by then, so it is not the frame this number was"
                                          " typed on (stop the playback first); NOTHING was written and the undo stack"
                                          " did not move");
    const FrameIndex frame = the_frame_the_number_lands_on(edit, view);
    CameraParameters framing = the_scene_camera_at(edit, view, frame).camera;
    framing.frame = frame;
    std::string problem;
    if (!set_camera_component(&framing, camera_component_slot(component), value, &problem))
        return a_component_refusal(edit, view,
                                   what + " was refused: " + problem +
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
        return a_component_answer(edit, WriteAccount{}, session::write_the_candidate(view, candidate),
                                  what + ": frame " + std::to_string(static_cast<int>(frame)) +
                                      " is held as the gesture override (" + the_framing_text(framing) +
                                      "), and the assembly, the picking and the camera gizmo read that one framing; no"
                                      " key, no undo entry, no replay, nothing in the project file");
    }
    AnswerWith<EditData> written = the_camera_key_written(the_framing_as_a_key(framing), edit, view, history);
    if (!written.ok)
        return a_component_refusal(edit, view, what + " was refused:" + written.refusal);
    const bool moved = written.edit().identity() != edit.identity();
    const View dropped = the_candidate_dropped(view);
    const std::string text =
        what + ": frame " + std::to_string(static_cast<int>(frame)) + " of the scene's own track " +
        (moved ? "holds one camera key (" + the_framing_text(framing) +
                     "), written by the one camera-key door ('motion_set_camera_key'); one key is one step,"
               : "already carried exactly this framing, so no key was written and no step was made, and") +
        " the candidate the gesture held is gone; the undo history is the one this session already had";
    return a_component_answer(written.edit(), std::move(written.deltas), dropped, text);
}

//   One morph weight. A commit writes this frame's morph key through the one morph-key door; a preview holds the weight
//   as the gesture candidate the evaluation reads after the motion's own sampled weight, so the picture is the one those
//   keys make. The candidate a drag holds on another bone is kept when it belongs to this model, and dropped when it does
//   not: a candidate belongs to one frame and one model.
AnswerWith<EditData, View> the_morph_weight_written(const Params &params, const EditData &edit, const View &view,
                                                    const session::EditStack &history) {
    const bool lands = param_text(params, "phase") == "commit";
    const std::string morph = param_text(params, "morph");
    double weight = 0.0;
    (void)param_number(params, "edit_morph", "weight", &weight);
    //   A weight outside [0, 1] is not a larger weight, it is not a weight: the evaluation reads the held number as it
    //   is, so holding 5 would draw a five-times mesh no key could ever say. Every phase lands the nearer end of the
    //   slider's range instead, and the line names the number that was typed beside the one that is held.
    const double asked = weight;
    const std::string what = std::string(lands ? "key morph weight (" : "hold morph weight (") + io::quote(morph) +
                             " = " + io::number_text(asked) + ")";
    if (edit.models() == 0)
        return a_component_refusal(edit, view,
                                   what + ": this scene holds no model - a morph belongs to one model, so there is no"
                                          " weight of it to hold");
    if (!std::isfinite(asked))
        return a_component_refusal(edit, view,
                                   what + ": a morph weight that is not a finite number has no nearer end to be"
                                          " held at; NOTHING was held and the undo stack did not move");
    weight = std::clamp(asked, 0.0, 1.0);
    const std::string the_clamp = weight == asked ? std::string()
                                                  : " (typed " + io::number_text(asked) + ", held " +
                                                        io::number_text(weight) + " - a weight lives in [0, 1])";
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_component_refusal(edit, view, what + ": " + why);
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_component_refusal(
            edit, view,
            what + ": " + the_model_cell(edit, cells.asset, cells.index) + " carries no morph named " +
                io::quote(morph) + " (" + std::to_string(cells.asset->morphs.size()) +
                " morph(s)) - a weight is keyed by a morph this model wrote down, and creating one"
                " is a separate operation; NOTHING was held and the undo stack did not move");
    const FrameIndex frame = the_frame_the_number_lands_on(edit, view);
    if (lands) {
        Params key;
        key["morph"] = morph;
        key["frame"] = std::to_string(static_cast<int>(frame));
        key["weight"] = io::number_text(weight);
        key["model"] = the_model_identity_cell(edit, cells.index);
        AnswerWith<EditData> written = the_morph_key_set(key, edit, view, history);
        if (!written.ok)
            return a_component_refusal(edit, view, what + " was refused:" + written.refusal);
        const bool moved = written.edit().identity() != edit.identity();
        const View dropped = the_candidate_dropped(view);
        return a_component_answer(
            written.edit(), std::move(written.deltas), dropped,
            what + ": frame " + std::to_string(static_cast<int>(frame)) + " of " +
                the_model_cell(edit, cells.asset, cells.index) + the_clamp +
                (moved ? " holds one morph key (weight " + io::number_text(weight) +
                             ", written by the one morph-key door 'motion_set_morph_key'); one key is one step,"
                       : " already carried exactly this weight, so no key was written and no step was made, and") +
                " the candidate the gesture held is gone; the undo history is the one this session already had");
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
    const View held = session::write_the_candidate(view, candidate);
    return a_component_answer(edit, WriteAccount{}, held,
                              what + ": " + the_model_cell(edit, cells.asset, cells.index) + " frame " +
                                  std::to_string(static_cast<int>(frame)) +
                                  " is held as the gesture override (the evaluation reads it after the motion's own"
                                  " sampled weight, so the picture is the one these keys make)" +
                                  the_clamp + "; the candidate pose holds " +
                                  std::to_string(held.candidate().morphs.size()) + " morph weight(s) and " +
                                  std::to_string(held.candidate().bones.size()) +
                                  " bone(s); no key, no undo entry, no replay, nothing in the project file");
}

using PoseComponentWrite = decltype(&the_pose_component_written);
using CameraNumberWrite = decltype(&the_camera_number_written);
using MorphWeightWrite = decltype(&the_morph_weight_written);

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
    Operator pose = a_component_write("edit_pose", the_pose_component_written);
    pose.summary =
        "set one pose component of the selected bone: edit_pose(component, value, phase). A commit lands the"
        " number in this frame's key of that bone and drops the candidate a gesture was holding; a preview"
        " holds the number as the gesture candidate, which the evaluation reads before the appends and the IK";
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
    add_operator(pose);

    Operator camera = a_component_write("edit_camera", the_camera_number_written);
    camera.summary =
        "set one number of the scene camera's framing: edit_camera(component, value, phase). One key is the whole"
        " framing (six numbers), so a commit writes this frame's framing with that one number replaced, through the one"
        " camera-key door (linear curves, a whole degree of field of view, a key at that frame replaced whole); a preview"
        " holds the framing as the gesture candidate and writes no key. The conversion a person reads in the window"
        " (degrees, a positive distance) lives in the window: this entry speaks only the data layer's language";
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
    add_operator(camera);

    Operator morph = a_component_write("edit_morph", the_morph_weight_written);
    morph.summary =
        "hold one morph weight as the gesture candidate: edit_morph(morph, weight, phase, model). The picture is the one"
        " those keys make, and Return writes it into a morph key through the one morph-key door; with phase=commit the key"
        " is written by that same door in one transaction";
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
    add_operator(morph);
}

}
}
