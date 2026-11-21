#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/log_line.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/values.h"
#include "io/text_spelling.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   One morph key: the morph, the frame, the weight it now carries and whether the frame gained the key or had it
//   rewritten. A weight the frame already carried moved nothing.
void write_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame, double weight, bool changed,
                          bool inserted) {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("weight").number(weight);
    if (!changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("action").text(inserted ? "inserted" : "replaced");
}

//   One morph key taken away, and how many keys the track it left behind holds: a track that loses its last key leaves
//   the action, so zero says both that this was the last key and that the track is gone.
void write_deleted_morph_key_data(OperatorData &data, const std::string &morph, FrameIndex frame,
                                  std::size_t keys_left) {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   One recorded bone key: the record the value one step back holds, put back whole - both halves, the VMD block's own
//   number, and the removal when that value had no key at the frame.
void write_restored_bone_data(OperatorData &data, const std::string &bone, FrameIndex frame,
                              const RecordedKey &record) {
    data.key("bone").text(bone);
    data.key("frame").integer(static_cast<long long>(frame));
    if (!record.present) {
        data.key("action").text("removed");
        return;
    }
    data.key("written").truth(true);
    data.key("translation").begin_array();
    data.number(record.bone.translation.x);
    data.number(record.bone.translation.y);
    data.number(record.bone.translation.z);
    data.end_array();
    data.key("rotation").begin_array();
    data.number(record.bone.rotation.x);
    data.number(record.bone.rotation.y);
    data.number(record.bone.rotation.z);
    data.number(record.bone.rotation.w);
    data.end_array();
    data.key("file_record").integer(static_cast<long long>(record.bone.file_record));
}

//   One recorded morph key, the same way round.
void write_restored_morph_data(OperatorData &data, const std::string &morph, FrameIndex frame,
                               const RecordedKey &record) {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    if (!record.present) {
        data.key("action").text("removed");
        return;
    }
    data.key("written").truth(true);
    data.key("weight").number(record.morph.weight);
    data.key("file_record").integer(static_cast<long long>(record.morph.file_record));
}

//   One camera key of the scene's own track, as the six numbers a key carries - a key is the whole framing, so a call
//   that named one number writes all six.
void write_camera_key_data(OperatorData &data, const CameraKeyframe &key, bool changed, bool inserted) {
    data.key("frame").integer(static_cast<long long>(key.frame));
    data.key("look_at").begin_array();
    data.number(key.look_at.x);
    data.number(key.look_at.y);
    data.number(key.look_at.z);
    data.end_array();
    data.key("angle").begin_array();
    data.number(key.angle.x);
    data.number(key.angle.y);
    data.number(key.angle.z);
    data.end_array();
    data.key("distance").number(key.distance);
    data.key("fov").integer(static_cast<long long>(key.fov));
    data.key("perspective").truth(key.perspective);
    if (!changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("action").text(inserted ? "inserted" : "replaced");
}

//   One camera key taken away, and how many keys the track it left behind holds.
void write_deleted_camera_key_data(OperatorData &data, FrameIndex frame, std::size_t keys_left) {
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   ---- one morph key -----------------------------------------------------------------------------------------
AnswerWith<EditData> morph_key_set(const Params &params, OperatorData data, const EditData &edit,
                                   const session::View &view, const session::EditStack &) {
    const std::string op = "motion_set_morph_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const std::string morph{param_text(params, "morph")};
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->morphs.size()) +
                                   " morph(s): " + morph_name_list(cells.asset) +
                                   "); refusing instead of writing a key nothing can reach (VMD tracks are matched by"
                                   " name, and creating a morph is a separate operation)");
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, static_cast<FrameIndex>(frame)); !outside.empty())
        return a_refusal(edit, outside);
    const double weight = param_number(params, "weight");
    if (!std::isfinite(weight))
        return a_refusal(edit, op + ": refusing: the weight is not a finite number, and a morph key has to carry one --"
                                    " nothing was written");
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at >= 2) {
        std::string records;
        track->keyframes.records_at(static_cast<FrameIndex>(frame), [&records](const MorphKeyframe &key) {
            if (!records.empty())
                records += ", ";
            records += key.file_record >= 0 ? ("record " + std::to_string(key.file_record)) : "record (inserted)";
        });
        return a_refusal(edit,
                         op + ": refusing: morph '" + morph + "' has " + std::to_string(at) + " records at frame " +
                             std::to_string(frame) + " (" + records +
                             "). The key at this frame is AMBIGUOUS (the sampler takes the frame's first record in"
                             " canonical order), so this operator refuses instead of picking for you -- nothing"
                             " was written");
    }
    MorphKeyframe key;
    bool changed = true;
    if (at != 0) {
        key = *track->keyframes.find(static_cast<FrameIndex>(frame));
        const float before = key.weight;
        key.weight = static_cast<float>(weight);
        changed = before != key.weight;
    } else {
        key.frame = static_cast<FrameIndex>(frame);
        key.weight = static_cast<float>(weight);
        key.file_record = -1;
    }
    if (!changed) {
        write_morph_key_data(data, morph, static_cast<FrameIndex>(frame), key.weight, false, false);
        return an_answer_that_moved_nothing(edit);
    }
    MorphKeyWrite write;
    write.model = cells.index;
    write.morph = morph;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    write_morph_key_data(data, morph, static_cast<FrameIndex>(frame), key.weight, true, at == 0);
    return an_answer(std::move(written));
}

//   ---- one morph key taken away ---------------------------------------------------------------------------------
//   The one deletion both callers use: the key at that frame goes, and a track that loses its last key goes with it,
//   because an empty track is not a thing the file had. The refusal comes back as a sentence, or empty when it landed.
std::string morph_key_taken_away(const EditData &edit, std::size_t model, const std::string &morph, FrameIndex frame,
                                 EditData *landing) {
    MorphKeyWrite write;
    write.model = model;
    write.morph = morph;
    write.frame = frame;
    write.has_key = false;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed())
        return written.problem;
    *landing = morph_track_dropped_if_empty(std::move(written.value), model, morph);
    return {};
}

AnswerWith<EditData> morph_key_deleted(const Params &params, OperatorData data, const EditData &edit,
                                       const session::View &view, const session::EditStack &) {
    const std::string op = "motion_delete_morph_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const std::string morph{param_text(params, "morph")};
    if (morph.empty() || morph == "None")
        return a_refusal(edit, op + ": refusing: it has to name the morph whose key is deleted -- a morph key is keyed"
                                    " by the morph's own name; nothing was written");
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->morphs.size()) +
                                   " morph(s): " + morph_name_list(cells.asset) +
                                   "); refusing instead of deleting a key nothing can reach (VMD tracks are matched"
                                   " by name); nothing was written");
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, static_cast<FrameIndex>(frame)); !outside.empty())
        return a_refusal(edit, outside);
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at == 0) {
        const std::size_t count = track != nullptr ? track->keyframes.size() : 0;
        std::string nearest = "the track has no keys at all";
        if (track != nullptr) {
            const KeyNeighbourhoodOf<MorphKeyframe> near =
                track->keyframes.neighbourhood_of(static_cast<FrameIndex>(frame));
            const std::string before =
                near.at_or_before != nullptr ? std::to_string(near.at_or_before->frame) : std::string("(none below)");
            const std::string after =
                near.after != nullptr ? std::to_string(near.after->frame) : std::string("(none above)");
            nearest = "the nearest frames are " + before + " and " + after;
        }
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' has no key at frame " + std::to_string(frame) +
                                   " (" + std::to_string(count) + " key(s) in this track; " + nearest +
                                   "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion"
                                   " that never happened");
    }
    if (at > 1)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' has " + std::to_string(at) +
                                   " records at frame " + std::to_string(frame) +
                                   ". The key at this frame is AMBIGUOUS (the sampler takes the frame's first record"
                                   " in canonical order), so this operator refuses instead of picking for you --"
                                   " nothing was written");
    EditData landing = edit;
    const std::string problem =
        morph_key_taken_away(edit, cells.index, morph, static_cast<FrameIndex>(frame), &landing);
    if (!problem.empty())
        return a_refusal(edit, op + ": refusing: " + problem + "; nothing was written");
    const MotionValue *after = landing.motion_of(cells.index);
    const MorphTrackValue *left = after == nullptr ? nullptr : morph_track_named(*after, morph);
    write_deleted_morph_key_data(data, morph, static_cast<FrameIndex>(frame),
                                 left == nullptr ? 0 : left->keyframes.size());
    return an_answer(std::move(landing));
}

//   A bone track that loses its last key leaves the motion, for the same reason its morph twin does.
EditData bone_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &bone) {
    const ModelValue *held = edit.model_at(model);
    const MotionValue *after = edit.motion_of(model);
    if (held == nullptr || after == nullptr)
        return edit;
    const BoneTrackValue *track = bone_track_named(*after, bone);
    if (track == nullptr || !track->keyframes.empty())
        return edit;
    MotionWrite write;
    write.model = model;
    write.motion = motion_without_bone_track_named(*after, bone);
    WrittenEdit written = a_motion_written(edit, write);
    if (!written.landed())
        return edit;
    return std::move(written.value);
}

//   ---- the two recorded keys: what the history holds is the record this family puts back -----------------------
//   The record of a key lives in the value the history holds one step before the one this session stands on: that
//   cell is the value as it was before the last step, and a key of it is one record, its VMD block included.
std::string recorded_value_refused(const std::string &op, std::size_t model, const EditData &recorded) {
    return op + ": refusing: the value the history holds before the last step carries no model at position " +
           std::to_string(model) + " (it holds " + std::to_string(recorded.models()) +
           " model(s)), so the record this call names cannot be read out of it; nothing was written";
}

AnswerWith<EditData> record_put_back(const Params &params, OperatorData data, const EditData &edit,
                                     const session::View &view, const session::EditStack &history) {
    const std::string op = "motion_restore_record";
    const long long frame = param_integer(params, "frame");
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: --frame must be an integer in [0, 2147483647], got '" +
                                   std::to_string(frame) + "'; nothing was written");
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const std::string bone{param_text(params, "bone")};
    const BoneIndex index = cells.asset->skeleton.find(bone);
    if (index < 0)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->skeleton.bones.size()) +
                                   " bones: " + bone_name_list(cells.asset->skeleton) +
                                   "); refusing instead of restoring a record nothing can reach (VMD tracks are"
                                   " matched by name)");
    const EditData *recorded = history.value_above();
    if (recorded == nullptr)
        return a_refusal(edit, op + ": refusing: the history holds no step to take back (depth=" +
                                   std::to_string(history.depth()) + ", cursor=" + std::to_string(history.cursor()) +
                                   "), so there is no recorded key this call could put back -- refusing instead of"
                                   " exiting 0 on a restore that did nothing");
    const MotionValue *was = recorded->motion_of(cells.index);
    if (was == nullptr)
        return a_refusal(edit, recorded_value_refused(op, cells.index, *recorded));
    const BoneTrackValue *was_track = bone_track_named(*was, bone);
    const std::size_t was_at = was_track != nullptr ? was_track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (was_at >= 2)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' has " + std::to_string(was_at) +
                                   " records at frame " + std::to_string(frame) +
                                   " in the value the history holds. The slot to restore into is AMBIGUOUS, so this"
                                   " operator refuses instead of picking for you -- nothing was written");
    RecordedKey record;
    record.present = was_at == 1;
    if (record.present)
        record.bone = *was_track->keyframes.find(static_cast<FrameIndex>(frame));
    BoneKeyWrite write;
    write.model = cells.index;
    write.bone = bone;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = record.present;
    write.key = record.bone;
    if (!record.present) {
        const BoneTrackValue *now = bone_track_named(*cells.motion, bone);
        if (now == nullptr || now->keyframes.count_at(static_cast<FrameIndex>(frame)) == 0)
            return a_refusal(edit, op + ": refusing: bone '" + bone + "' has no key at frame " + std::to_string(frame) +
                                       ", and the recorded value has none there either -- refusing instead of exiting 0"
                                       " on a restore that did nothing");
    }
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    EditData landing = std::move(written.value);
    if (!record.present)
        landing = bone_track_dropped_if_empty(std::move(landing), cells.index, bone);
    write_restored_bone_data(data, bone, static_cast<FrameIndex>(frame), record);
    return an_answer(std::move(landing));
}

AnswerWith<EditData> morph_record_put_back(const Params &params, OperatorData data, const EditData &edit,
                                           const session::View &view, const session::EditStack &history) {
    const std::string op = "motion_restore_morph_record";
    const long long frame = param_integer(params, "frame");
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: --frame must be an integer in [0, 2147483647], got '" +
                                   std::to_string(frame) + "'; nothing was written");
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const std::string morph{param_text(params, "morph")};
    if (morph.empty() || morph == "None")
        return a_refusal(edit, op + ": refusing: it has to name the morph whose key is put back -- a morph key is"
                                    " keyed by the morph's own name; nothing was written");
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' is not in model '" + cells.asset->name + "' (" +
                                   morph_name_list(cells.asset) +
                                   "); refusing instead of restoring a record nothing can reach");
    const EditData *recorded = history.value_above();
    if (recorded == nullptr)
        return a_refusal(edit, op + ": refusing: the history holds no step to take back (depth=" +
                                   std::to_string(history.depth()) + ", cursor=" + std::to_string(history.cursor()) +
                                   "), so there is no recorded key this call could put back -- refusing instead of"
                                   " exiting 0 on a restore that did nothing");
    const MotionValue *was = recorded->motion_of(cells.index);
    if (was == nullptr)
        return a_refusal(edit, recorded_value_refused(op, cells.index, *recorded));
    const MorphTrackValue *was_track = morph_track_named(*was, morph);
    const std::size_t was_at = was_track != nullptr ? was_track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (was_at >= 2)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' has " + std::to_string(was_at) +
                                   " records at frame " + std::to_string(frame) +
                                   " in the value the history holds. The slot to restore into is AMBIGUOUS, so this"
                                   " operator refuses instead of picking for you -- nothing was written");
    RecordedKey record;
    record.present = was_at == 1;
    if (record.present)
        record.morph = *was_track->keyframes.find(static_cast<FrameIndex>(frame));
    if (!record.present) {
        const MorphTrackValue *now = morph_track_named(*cells.motion, morph);
        if (now == nullptr || now->keyframes.count_at(static_cast<FrameIndex>(frame)) == 0)
            return a_refusal(edit, op + ": refusing: morph '" + morph + "' has no key at frame " +
                                       std::to_string(frame) +
                                       ", and the recorded value has none there either -- refusing instead of exiting"
                                       " 0 on a restore that did nothing");
    }
    MorphKeyWrite write;
    write.model = cells.index;
    write.morph = morph;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = record.present;
    write.key = record.morph;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    EditData landing = std::move(written.value);
    if (!record.present)
        landing = morph_track_dropped_if_empty(std::move(landing), cells.index, morph);
    write_restored_morph_data(data, morph, static_cast<FrameIndex>(frame), record);
    return an_answer(std::move(landing));
}

//   ---- the scene's own camera track ---------------------------------------------------------------------------
Params framing_as_a_key(const CameraParameters &framing) {
    const Operator &op = operator_named("camera_set_key");
    Params key;
    put_param(key, op, "frame", static_cast<long long>(framing.frame));
    put_param(key, op, "look_at", Numbers{{framing.look_at.x, framing.look_at.y, framing.look_at.z, 0.0}, 3});
    put_param(key, op, "angle", Numbers{{framing.angle.x, framing.angle.y, framing.angle.z, 0.0}, 3});
    put_param(key, op, "distance", framing.distance);
    put_param(key, op, "fov", framing.fov_degrees);
    put_param(key, op, "perspective", framing.perspective);
    return key;
}

AnswerWith<EditData> camera_key_written(const std::string &op, const Params &params, OperatorData data,
                                        const EditData &edit, const session::EditStack &) {
    const long long frame = param_integer(params, "frame");
    if (frame < 0 || frame > kTheCameraFrameBound)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) + " is outside [0, " +
                                   std::to_string(kTheCameraFrameBound) +
                                   "]: a camera key lands on a frame that can be walked to; nothing was written");
    CameraNumbers numbers;
    camera_numbers_read(params, &numbers);
    if (!std::isfinite(static_cast<float>(numbers.distance)) || !std::isfinite(static_cast<float>(numbers.fov)) ||
        !std::isfinite(numbers.look_at.x) || !std::isfinite(numbers.look_at.y) || !std::isfinite(numbers.look_at.z) ||
        !std::isfinite(numbers.angle.x) || !std::isfinite(numbers.angle.y) || !std::isfinite(numbers.angle.z))
        return a_refusal(edit, op + ": refusing: one of the six numbers is not a finite number: a camera key with a NaN"
                                    " in it would make every frame it drives unrenderable, so nothing was written");
    const std::size_t at = camera_keys_at(edit, static_cast<FrameIndex>(frame));
    if (at >= 2)
        return a_refusal(edit, op + ": refusing: the camera track already carries " + std::to_string(at) +
                                   " keys at frame " + std::to_string(frame) +
                                   ". The key at this frame is AMBIGUOUS: the evaluator would silently pick the later"
                                   " one, so this operator refuses instead of picking for you -- nothing was written");
    CameraKeyframe wanted;
    wanted.frame = static_cast<FrameIndex>(frame);
    wanted.look_at = numbers.look_at;
    wanted.angle = numbers.angle;
    wanted.distance = static_cast<float>(numbers.distance);
    wanted.fov = static_cast<int>(std::lround(numbers.fov));
    wanted.perspective = numbers.perspective;
    const CameraKeyframe *held = edit.camera_keys().find(static_cast<FrameIndex>(frame));
    if (held != nullptr && same_camera_key(*held, wanted)) {
        write_camera_key_data(data, wanted, false, false);
        return an_answer_that_moved_nothing(edit);
    }
    CameraKeyWrite write;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = wanted;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    write_camera_key_data(data, wanted, true, at == 0);
    return an_answer(std::move(written));
}

AnswerWith<EditData> camera_key_deleted(const Params &params, OperatorData data, const EditData &edit,
                                        const session::View &, const session::EditStack &) {
    const std::string op = "motion_delete_camera_key";
    const long long frame = param_integer(params, "frame");
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) +
                                   " is negative: the camera track has no position below zero -- nothing was written");
    const std::size_t at = camera_keys_at(edit, static_cast<FrameIndex>(frame));
    if (at == 0)
        return a_refusal(edit, op + ": refusing: this session's camera track has no key at frame " +
                                   std::to_string(frame) + " (" + std::to_string(edit.camera_keys().size()) +
                                   " key(s) on the track), so there is nothing to delete -- refusing instead of"
                                   " exiting 0 on a deletion that never happened");
    if (at > 1)
        return a_refusal(edit, op + ": refusing: the camera track holds " + std::to_string(at) + " records at frame " +
                                   std::to_string(frame) +
                                   ". The key at this frame is AMBIGUOUS: the sampler silently picks one of them, so"
                                   " this operator refuses instead of picking for you -- nothing was written");
    CameraKeyWrite write;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = false;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    write_deleted_camera_key_data(data, static_cast<FrameIndex>(frame), edit.camera_keys().size() - 1);
    return an_answer(std::move(written));
}

using MorphKeyWriter = decltype(&morph_key_set);
using RecordWriter = decltype(&record_put_back);
using MorphRecordWriter = decltype(&morph_record_put_back);
using CameraDeleteWriter = decltype(&camera_key_deleted);
static_assert(writes_of_implementation<MorphKeyWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<RecordWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<MorphRecordWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<CameraDeleteWriter> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<MorphKeyWriter>);
static_assert(!touches_state_of_implementation<RecordWriter>);
static_assert(!touches_state_of_implementation<MorphRecordWriter>);
static_assert(!touches_state_of_implementation<CameraDeleteWriter>);
}
}
