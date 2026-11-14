#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/values.h"
#include "session/row_model.h"
#include "io/text_spelling.h"
#include "session/view_write.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

InterpolationCurve *the_curve_slot(BoneKeyframe &key, BoneCurveChannel channel) {
    switch (channel) {
    case BoneCurveChannel::TranslationX:
        return &key.ix;
    case BoneCurveChannel::TranslationY:
        return &key.iy;
    case BoneCurveChannel::TranslationZ:
        return &key.iz;
    case BoneCurveChannel::Rotation:
        return &key.irotation;
    }
    return &key.ix;
}

bool the_same_curve(const InterpolationCurve &left, const InterpolationCurve &right) {
    return left.x1 == right.x1 && left.y1 == right.y1 && left.x2 == right.x2 && left.y2 == right.y2;
}

}

//   ---- one bone key: set, delete and the pose the motion's own sampling says -----------------------------------
AnswerWith<EditData> the_bone_key_set(const Params &params, const EditData &edit, const session::View &view,
                                      const session::EditStack &) {
    const std::string op = "motion_set_key";
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    const std::string translation_text = param_text(params, "translation");
    const std::string rotation_text = param_text(params, "rotation");
    const bool has_translation = !translation_text.empty();
    const bool has_rotation = !rotation_text.empty();
    Vec3 translation;
    Vec4 rotation;
    std::string problem;
    if (has_translation && !ik_parse_triple(translation_text, translation, problem))
        return a_refusal(edit, op + ": refusing: --translation needs x,y,z (" + problem + "); nothing was written");
    if (has_rotation) {
        const std::vector<std::string> parts = ik_split(rotation_text, ',');
        if (parts.size() != 4)
            return a_refusal(edit, op + ": refusing: --rotation expects four comma separated numbers (x,y,z,w), got '" +
                                       rotation_text + "'; nothing was written");
        double values[4] = {0.0, 0.0, 0.0, 0.0};
        for (std::size_t i = 0; i < 4; i++) {
            if (!ik_parse_float(parts[i], values[i]))
                return a_refusal(edit, op + ": refusing: --rotation expects a number, got '" + ik_trim(parts[i]) +
                                           "' (in '" + rotation_text + "'); nothing was written");
        }
        rotation = Vec4{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2]),
                        static_cast<float>(values[3])};
    }
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    const BoneKeyOutcome outcome =
        the_bone_key_written(edit, cells, op, BoneKeyEditKind::Set, param_text(params, "bone"),
                             static_cast<FrameIndex>(frame), has_translation, translation, has_rotation, rotation);
    return the_bone_key_answer(edit, outcome, cells, op);
}

AnswerWith<EditData> the_bone_key_deleted(const Params &params, const EditData &edit, const session::View &view,
                                          const session::EditStack &) {
    const std::string op = "motion_delete_key";
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    const BoneKeyOutcome outcome =
        the_bone_key_written(edit, cells, op, BoneKeyEditKind::Delete, param_text(params, "bone"),
                             static_cast<FrameIndex>(frame), false, Vec3{}, false, Vec4{});
    return the_bone_key_answer(edit, outcome, cells, op);
}

//   The pose this frame already stands on, written down as one key: the values are the motion's own sampling at that
//   frame, which is the pose a reader of the action sees when nothing else moves it.
AnswerWith<EditData> the_pose_pinned(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    const std::string op = "keypose";
    if (view.playing())
        return a_refusal(edit,
                         "key pose: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the"
                         " playback has walked to by then, so it is not the frame you picked (stop the playback"
                         " first); NOTHING was written and the undo stack did not move");
    if (edit.models() == 0)
        return a_refusal(edit, "key pose: this scene holds no model - a key is written into one model's motion, and"
                               " there is none here");
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    std::string bone = param_text(params, "bone");
    if (bone.empty() || bone == "None")
        bone = the_main_bone_name(view, cells.asset);
    if (bone.empty())
        return a_refusal(edit, "key pose: NO BONE IS SELECTED YET - the selection IS the write target, so there is no"
                               " bone to write the pose seen on this frame into (click a bone in the viewport, or click"
                               " a bone row in the structure view; the model row is the MODEL, not a bone); NOTHING was"
                               " written and the undo stack did not move");
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    const FrameIndex at =
        frame < 0 ? static_cast<FrameIndex>(the_display_frame(edit, view)) : static_cast<FrameIndex>(frame);
    const BoneIndex index = cells.asset->skeleton.find(bone);
    SampledBoneMotion sample;
    bool the_gesture_holds_the_pose = false;
    if (index >= 0) {
        sample = MotionSampler(*cells.asset, *cells.motion).bone_at(at, index);
        //   A pose a gesture holds is the one the Return lands: the evaluated pose reads the motion and the candidate
        //   together, so a drag still held is written as the numbers it shows and not as the keys under it. The
        //   candidate names its frame and its model, so a stale one is not read here.
        const GestureOverride &candidate = view.candidate();
        for (const GestureOverrideBone &entry : candidate.bones) {
            if (entry.bone == index && entry.holds())
                the_gesture_holds_the_pose = true;
        }
        the_gesture_holds_the_pose = the_gesture_holds_the_pose && candidate.belongs_to_the_frame(at) &&
                                     cells.model != nullptr && candidate.belongs_to(cells.model->model_identity());
        if (the_gesture_holds_the_pose) {
            const std::vector<ModelEvaluation> &poses = gizmo_detail::the_pose_before_write_back(edit, view, at);
            if (cells.index < poses.size() && static_cast<std::size_t>(index) < poses[cells.index].bones.size()) {
                const BonePose &held = poses[cells.index].bones[static_cast<std::size_t>(index)];
                sample.translate = held.anim_translate;
                sample.rotate = held.anim_rotate;
            } else {
                the_gesture_holds_the_pose = false;
            }
        }
    }
    const BoneKeyOutcome outcome = the_bone_key_written(edit, cells, op, BoneKeyEditKind::Set, bone, at, true,
                                                        sample.translate, true, the_vec4(sample.rotate));
    if (!outcome.ok)
        return a_refusal(edit, outcome.refusal);
    if (!outcome.changed)
        return an_answer_that_moved_nothing(edit, outcome.note);
    const std::string text =
        "key pose: " + outcome.note +
        (the_gesture_holds_the_pose
             ? "; the pose was read off the one the gesture holds at that frame, it is one key of "
             : "; the pose was read off this motion's own sampling at that frame, it is one key of ") +
        the_model_cell(edit, cells.asset, cells.index) + ", and one key is one step" + kTheCellsThisCallLeftAlone;
    AnswerWith<EditData> answer = an_answer(outcome.value, outcome.deltas, text);
    if (!outcome.warning.empty())
        answer.log.push_back(log_line(LogLevel::Warn, outcome.warning));
    return answer;
}

//   ---- the key the view has selected is deleted by the writer its row names -------------------------------------
//   This is the one door of the family that writes two cells: it deletes the key AND clears the view's selected key (the
//   key that was deleted is not the key the view still holds), so its face is the edit data and the view.
AnswerWith<EditData, session::View> the_selected_key_deleted(const Params &params, const EditData &edit,
                                                             const session::View &view, const session::EditStack &) {
    const std::string op = "delete_key";
    const auto refused = [&](const std::string &why) {
        AnswerWith<EditData, session::View> answer;
        return keep_both(std::move(answer), edit, view, why);
    };
    const std::string the_cells_this_call_wrote =
        "; this call wrote the edit data and the view as well (the deleted key is not the key the view still holds, so"
        " the selected key is cleared), and the undo history is the one this session already had";
    const session::SelectedKey &selected = view.selection().key;
    if (!selected.present)
        return refused("delete_key: refusing: NO KEY IS SELECTED - a key is selected by clicking its diamond in"
                       " the time view, and only that key would be deleted (never a whole bone); nothing was done");
    values::RowIdentity identity;
    if (!values::parse_row_identity(selected.row, &identity))
        return refused("delete_key: refusing: the selected key names the row '" + selected.row +
                       "', which is not a row identity any more; nothing was done");
    const std::string asked = identity.text();
    const FrameIndex frame = selected.frame;
    const bool a_morph = identity.kind == values::RowKind::Morph;
    const bool a_camera = identity.kind == values::RowKind::Camera;
    if (identity.kind != values::RowKind::Bone && !a_morph && !a_camera)
        return refused("delete_key: refusing: the selected key is on the row '" + asked +
                       "', and this layer has three key writers: motion_delete_key deletes a BONE key,"
                       " motion_restore_morph_record removes a MORPH key and motion_delete_camera_key deletes a CAMERA"
                       " key. IK and controller keys have no writer here, so nothing was done rather than deleting"
                       " something else");
    //   The view cell this call writes: the selected key goes with the key it named. It is the same write door
    //   select_model lands a cleared selection through, so "what a cleared selection is" stays in one place.
    const session::Selection the_selection_after = session::the_selection_cleared(view.selection());
    const auto wrote = [&](EditData landing, WriteAccount deltas, const std::string &text) {
        AnswerWith<EditData, session::View> answer;
        answer.reading.shape = AnswerShape::Text;
        answer.reading.text = text;
        answer.log.assign(1, log_line(LogLevel::Ok, text));
        answer.edit() = std::move(landing);
        answer.deltas = std::move(deltas);
        answer.view() = session::write_the_selection(view, the_selection_after);
        return answer;
    };
    if (a_camera) {
        if (camera_keys_at(edit, frame) == 0)
            return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                           std::to_string(frame) +
                           ") is not in this session any more (the motion changed under it); nothing was done");
        CameraKeyWrite write;
        write.frame = frame;
        write.has_key = false;
        WrittenEdit written = a_camera_key_written(edit, write);
        if (!written.landed())
            return refused("delete_key: refusing: the write door did not delete the key (row '" + asked + "', frame " +
                           std::to_string(frame) + "): " + written.problem + "; nothing was written");
        WriteAccount deltas;
        note_the_write(deltas, written);
        return wrote(std::move(written.value), std::move(deltas),
                     "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                         ") was deleted through motion_delete_camera_key: one key, one step, and the scene's"
                         " own track now holds " +
                         std::to_string(edit.camera_keys().size() - 1) + " key(s); the cursor stayed on frame " +
                         std::to_string(the_display_frame(edit, view)) + the_cells_this_call_wrote);
    }
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return refused(the_model_refused(op, why));
    if (a_morph) {
        if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= cells.asset->morphs.size())
            return refused("delete_key: refusing: the selected key names a morph of " +
                           the_model_cell(edit, cells.asset, cells.index) +
                           ", and this action carries no such morph any more; nothing was done");
        const std::string morph = cells.asset->morphs[static_cast<std::size_t>(identity.index)].name;
        const MorphTrackValue *track = the_morph_track_named(*cells.motion, morph);
        if (track == nullptr || track->keyframes.count_at(frame) == 0)
            return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                           std::to_string(frame) +
                           ") is not in this session any more (the motion changed under it); nothing was done");
        MorphKeyWrite write;
        write.model = cells.index;
        write.morph = morph;
        write.frame = frame;
        write.has_key = false;
        WrittenEdit written = a_morph_key_written(edit, write);
        if (!written.landed())
            return refused("delete_key: refusing: the write door did not delete the key (row '" + asked + "', frame " +
                           std::to_string(frame) + "): " + written.problem + "; nothing was written");
        WriteAccount deltas;
        note_the_write(deltas, written);
        EditData landing = the_morph_track_dropped_if_empty(std::move(written.value), cells.index, morph, deltas);
        return wrote(std::move(landing), std::move(deltas),
                     "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                         ") was deleted through motion_restore_morph_record: one key, one step (the morph key"
                         " of '" +
                         morph + "' of " + the_model_cell(edit, cells.asset, cells.index) +
                         "; a track left empty by that key leaves the action with it)" + the_cells_this_call_wrote);
    }
    if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= cells.asset->skeleton.bones.size())
        return refused("delete_key: refusing: the selected key names a bone of " +
                       the_model_cell(edit, cells.asset, cells.index) +
                       ", and this model carries no such bone any more; nothing was done");
    const std::string bone = cells.asset->skeleton.bones[static_cast<std::size_t>(identity.index)].name;
    const BoneTrackValue *track = the_bone_track_named(*cells.motion, bone);
    if (track == nullptr || track->keyframes.count_at(frame) == 0)
        return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                       ") is not in this session any more (the motion changed under it); nothing was done");
    const BoneKeyOutcome outcome =
        the_bone_key_written(edit, cells, op, BoneKeyEditKind::Delete, bone, frame, false, Vec3{}, false, Vec4{});
    if (!outcome.ok)
        return refused(outcome.refusal);
    return wrote(outcome.value, outcome.deltas,
                 "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                     ") was deleted through motion_delete_key: " + outcome.note + ", and one key is one step" +
                     the_cells_this_call_wrote);
}

//   ---- one curve of one key that already exists ----------------------------------------------------------------
AnswerWith<EditData> the_key_curve_rewritten(const Params &params, const EditData &edit, const session::View &view,
                                             const session::EditStack &) {
    const std::string op = "set_key_curve";
    const std::string bone = param_text(params, "bone");
    if (bone.empty() || bone == "None")
        return a_refusal(edit, "set_key_curve: refusing: it has to name the bone whose key is rewritten -- a curve"
                               " belongs to one bone's own key, and an unnamed write would have no target; nothing was"
                               " done");
    const std::string channel_name = param_text(params, "channel");
    BoneCurveChannel channel = BoneCurveChannel::TranslationX;
    if (!bone_curve_channel_from_name(channel_name, &channel))
        return a_refusal(edit, "set_key_curve: refusing: '" + channel_name + "' is not one of the four channels (" +
                                   std::string(kBoneCurveChannelNames) +
                                   ") - one channel one curve, and a key has no fifth one; nothing was done");
    const std::string curve = param_text(params, "curve");
    const std::vector<std::string> parts = ik_split(curve, ',');
    if (parts.size() != 4)
        return a_refusal(edit, "set_key_curve: refusing: the curve needs four comma separated whole numbers"
                               " (x1,y1,x2,y2), got '" +
                                   curve + "'; nothing was done");
    std::uint8_t values[4] = {0, 0, 0, 0};
    for (std::size_t i = 0; i < 4; i++) {
        long long number = 0;
        if (!ik_parse_int(parts[i], number) || number < 0 || number > 255)
            return a_refusal(edit, "set_key_curve: refusing: the curve's numbers are whole numbers in 0..255 (the VMD"
                                   " format's quantisation), and '" +
                                       ik_trim(parts[i]) + "' is not one of them (in '" + curve +
                                       "'); nothing was done");
        values[i] = static_cast<std::uint8_t>(number);
    }
    const InterpolationCurve wanted{values[0], values[1], values[2], values[3]};
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    const BoneIndex index = cells.asset->skeleton.find(bone);
    if (index < 0)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->skeleton.bones.size()) +
                                   " bone(s)); a curve belongs to one of that bone's own keys and VMD tracks are"
                                   " matched by name -- nothing was written");
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) +
                                   " is negative: the timeline has no position below zero, so no key stands there --"
                                   " nothing was written");
    const BoneTrackValue *track = the_bone_track_named(*cells.motion, bone);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at >= 2)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' has " + std::to_string(at) + " records at frame " +
                                   std::to_string(frame) +
                                   ". The key at this frame is AMBIGUOUS (the sampler takes the frame's first record in"
                                   " canonical order), so this operator refuses instead of picking for you -- nothing"
                                   " was written");
    if (at == 0) {
        const std::string keys =
            track == nullptr ? std::string("this track carries no key at all") : key_frames_text(track->keyframes);
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' has no key at frame " + std::to_string(frame) +
                                   " (" + keys +
                                   "). A curve lives ON a key, and this operator never creates one (motion_set_key"
                                   " does that) -- nothing was written");
    }
    BoneKeyframe key = *track->keyframes.find(static_cast<FrameIndex>(frame));
    InterpolationCurve &slot = *the_curve_slot(key, channel);
    if (the_same_curve(slot, wanted))
        return a_refusal(edit, op + ": refusing: channel " + channel_name + " of bone '" + bone + "' frame " +
                                   std::to_string(frame) + " already carries exactly these four numbers (" +
                                   curve_text(wanted) +
                                   "): a curve write that changes nothing is refused whole -- it is no step of its"
                                   " own, so nothing was written and the undo stack did not grow");
    const bool had_raw_block = !key.raw_interpolation.empty();
    slot = wanted;
    key.raw_interpolation.clear();
    BoneKeyWrite write;
    write.model = cells.index;
    write.bone = bone;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    return an_answer(std::move(written),
                     op + ": channel " + channel_name + " now carries (" + curve_text(wanted) + ") on bone '" + bone +
                         "' frame " + std::to_string(frame) + " (" + the_model_cell(edit, cells.asset, cells.index) +
                         "); the key's VMD block " + (had_raw_block ? "was dropped" : "was not there") +
                         ", so the export writes the canonical encoding of this curve and undo puts the"
                         " recorded key back whole" +
                         kTheCellsThisCallLeftAlone);
}

using BoneKeySetWriter = decltype(&the_bone_key_set);
using BoneKeyDeleteWriter = decltype(&the_bone_key_deleted);
using PoseWriter = decltype(&the_pose_pinned);
using KeyDeleteWriter = decltype(&the_selected_key_deleted);
using CurveWriter = decltype(&the_key_curve_rewritten);
static_assert(writes_of_the_implementation<BoneKeySetWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<BoneKeyDeleteWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<PoseWriter> == Writes{true, false, false});
//   The one door of the family whose face carries a second cell: it deletes the key and clears the selected one.
static_assert(writes_of_the_implementation<KeyDeleteWriter> == Writes{true, true, false});
static_assert(writes_of_the_implementation<CurveWriter> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<BoneKeySetWriter>);
static_assert(!touches_the_state_of_the_implementation<BoneKeyDeleteWriter>);
static_assert(!touches_the_state_of_the_implementation<PoseWriter>);
static_assert(!touches_the_state_of_the_implementation<KeyDeleteWriter>);
static_assert(!touches_the_state_of_the_implementation<CurveWriter>);
}
}
