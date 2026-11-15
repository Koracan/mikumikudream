#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/values.h"
#include "io/text_spelling.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   ---- one morph key -----------------------------------------------------------------------------------------
AnswerWith<EditData> the_morph_key_set(const Params &params, const EditData &edit, const session::View &view,
                                       const session::EditStack &) {
    const std::string op = "motion_set_morph_key";
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    const std::string morph = param_text(params, "morph");
    bool carries = false;
    for (const Morph &one : cells.asset->morphs)
        carries = carries || one.name == morph;
    if (!carries)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->morphs.size()) +
                                   " morph(s): " + morph_name_list(cells.asset) +
                                   "); refusing instead of writing a key nothing can reach (VMD tracks are matched by"
                                   " name, and creating a morph is a separate operation)");
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (const std::string outside = the_frame_refused(op, static_cast<FrameIndex>(frame)); !outside.empty())
        return a_refusal(edit, outside);
    double weight = 0.0;
    (void)param_number(params, op, "weight", &weight);
    if (!std::isfinite(weight))
        return a_refusal(edit, op + ": refusing: the weight is not a finite number, and a morph key has to carry one --"
                                    " nothing was written");
    const MorphTrackValue *track = the_morph_track_named(*cells.motion, morph);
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
    if (!changed)
        return an_answer_that_moved_nothing(edit, op + ".unchanged: morph '" + morph + "' frame " +
                                                      std::to_string(frame) +
                                                      " already carried exactly this weight; nothing was written and"
                                                      " no edit was recorded");
    MorphKeyWrite write;
    write.model = cells.index;
    write.morph = morph;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    return an_answer(std::move(written), op + ": " +
                                             (at == 0 ? std::string("frame ") + std::to_string(frame) +
                                                            " now carries one new morph key of '" + morph + "'"
                                                      : std::string("frame ") + std::to_string(frame) +
                                                            " had its one morph key of '" + morph + "' rewritten") +
                                             " (weight " + io::number_text(key.weight) + ") of " +
                                             the_model_cell(edit, cells.asset, cells.index) + "; one key is one step" +
                                             kTheCellsThisCallLeftAlone);
}

//   A bone track that loses its last key leaves the motion, for the same reason its morph twin does.
EditData the_bone_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &bone,
                                         WriteAccount &deltas) {
    const ModelValue *held = edit.model_at(model);
    const MotionValue *after = edit.motion_of(model);
    if (held == nullptr || after == nullptr)
        return edit;
    const BoneTrackValue *track = the_bone_track_named(*after, bone);
    if (track == nullptr || !track->keyframes.empty())
        return edit;
    MotionWrite write;
    write.model = model;
    write.motion = the_motion_without_the_bone_track_named(*after, bone);
    write.motion_source = held->record().motion_source();
    WrittenEdit written = a_motion_written(edit, write);
    if (!written.landed())
        return edit;
    note_the_write(deltas, written);
    return std::move(written.value);
}

//   ---- the two recorded keys: what the history holds is the record this family puts back -----------------------
//   The record of a key lives in the value the history holds one step before the one this session stands on: that
//   cell is the value as it was before the last step, and a key of it is one record, its VMD block included.
std::string the_recorded_value_refused(const std::string &op, std::size_t model, const EditData &recorded) {
    return op + ": refusing: the value the history holds before the last step carries no model at position " +
           std::to_string(model) + " (it holds " + std::to_string(recorded.models()) +
           " model(s)), so the record this call names cannot be read out of it; nothing was written";
}

AnswerWith<EditData> the_record_put_back(const Params &params, const EditData &edit, const session::View &view,
                                         const session::EditStack &history) {
    const std::string op = "motion_restore_record";
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: --frame must be an integer in [0, 2147483647], got '" +
                                   std::to_string(frame) + "'; nothing was written");
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    const std::string bone = param_text(params, "bone");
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
        return a_refusal(edit, the_recorded_value_refused(op, cells.index, *recorded));
    const BoneTrackValue *was_track = the_bone_track_named(*was, bone);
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
        const BoneTrackValue *now = the_bone_track_named(*cells.motion, bone);
        if (now == nullptr || now->keyframes.count_at(static_cast<FrameIndex>(frame)) == 0)
            return a_refusal(edit, op + ": refusing: bone '" + bone + "' has no key at frame " + std::to_string(frame) +
                                       ", and the recorded value has none there either -- refusing instead of exiting 0"
                                       " on a restore that did nothing");
    }
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    WriteAccount deltas;
    note_the_write(deltas, written);
    EditData landing = std::move(written.value);
    if (!record.present)
        landing = the_bone_track_dropped_if_empty(std::move(landing), cells.index, bone, deltas);
    const std::string what =
        record.present
            ? ("put the record back (translation (" + io::vec3_text(record.bone.translation) + "), rotation (" +
               io::number_text(record.bone.rotation.x) + "," + io::number_text(record.bone.rotation.y) + "," +
               io::number_text(record.bone.rotation.z) + "," + io::number_text(record.bone.rotation.w) +
               "), file record " + std::to_string(record.bone.file_record) + " and its VMD block)")
            : std::string("removed the key (the recorded value had none at that frame)");
    return an_answer(std::move(landing), std::move(deltas),
                     op + ": " + what + " of bone '" + bone + "' frame " + std::to_string(frame) + " of " +
                         the_model_cell(edit, cells.asset, cells.index) +
                         "; the record is the one the value one step back holds, and one key is one step" +
                         kTheCellsThisCallLeftAlone);
}

AnswerWith<EditData> the_morph_record_put_back(const Params &params, const EditData &edit, const session::View &view,
                                               const session::EditStack &history) {
    const std::string op = "motion_restore_morph_record";
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: --frame must be an integer in [0, 2147483647], got '" +
                                   std::to_string(frame) + "'; nothing was written");
    ModelCells cells;
    std::string why;
    if (!the_model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, the_model_refused(op, why));
    const std::string morph = param_text(params, "morph");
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
        return a_refusal(edit, the_recorded_value_refused(op, cells.index, *recorded));
    const MorphTrackValue *was_track = the_morph_track_named(*was, morph);
    const std::size_t was_at = was_track != nullptr ? was_track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (was_at >= 2)
        return a_refusal(edit, op + ": refusing: morph '" + morph + "' has " + std::to_string(was_at) +
                                   " records at frame " + std::to_string(frame) +
                                   " in the value the history holds. The slot to restore into is AMBIGUOUS, so this"
                                   " operator refuses instead of picking for you -- nothing was written");
    const bool present = was_at == 1;
    MorphKeyframe record;
    if (present)
        record = *was_track->keyframes.find(static_cast<FrameIndex>(frame));
    if (!present) {
        const MorphTrackValue *now = the_morph_track_named(*cells.motion, morph);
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
    write.has_key = present;
    write.key = record;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    WriteAccount deltas;
    note_the_write(deltas, written);
    EditData landing = std::move(written.value);
    if (!present)
        landing = the_morph_track_dropped_if_empty(std::move(landing), cells.index, morph, deltas);
    const std::string what = present ? ("put the record back (weight " + io::number_text(record.weight) +
                                        ", file record " + std::to_string(record.file_record) + ")")
                                     : std::string("removed the key (the recorded value had none at that frame)");
    return an_answer(std::move(landing), std::move(deltas),
                     op + ": " + what + " of morph '" + morph + "' frame " + std::to_string(frame) + " of " +
                         the_model_cell(edit, cells.asset, cells.index) +
                         "; the record is the one the value one step back holds, and one key is one step" +
                         kTheCellsThisCallLeftAlone);
}

//   ---- the scene's own camera track ---------------------------------------------------------------------------
Params the_framing_as_a_key(const CameraParameters &framing) {
    Params key;
    key["frame"] = std::to_string(static_cast<int>(framing.frame));
    key["look_at"] = io::number_text(framing.look_at.x) + "," + io::number_text(framing.look_at.y) + "," +
                     io::number_text(framing.look_at.z);
    key["angle"] = io::number_text(framing.angle.x) + "," + io::number_text(framing.angle.y) + "," +
                   io::number_text(framing.angle.z);
    key["distance"] = io::number_text(framing.distance);
    key["fov"] = io::number_text(framing.fov_degrees);
    key["perspective"] = framing.perspective ? "on" : "off";
    return key;
}

AnswerWith<EditData> the_camera_key_written(const Params &params, const EditData &edit, const session::View &,
                                            const session::EditStack &) {
    const std::string op = "motion_set_camera_key";
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0 || frame > kTheCameraFrameBound)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) + " is outside [0, " +
                                   std::to_string(kTheCameraFrameBound) +
                                   "]: a camera key lands on a frame that can be walked to; nothing was written");
    CameraNumbers numbers;
    const std::string problem = the_camera_numbers_read(params, &numbers);
    if (!problem.empty())
        return a_refusal(edit, problem);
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
    wanted.perspective = param_text(params, "perspective") != "off";
    const CameraKeyframe *held = nullptr;
    edit.camera_keys().for_each([&held, frame](const CameraKeyframe &key) {
        if (held == nullptr && key.frame == static_cast<FrameIndex>(frame))
            held = &key;
    });
    if (held != nullptr && the_same_camera_key(*held, wanted))
        return an_answer_that_moved_nothing(edit, op + ": frame " + std::to_string(frame) +
                                                      " already carries exactly this key; nothing was written and no"
                                                      " edit was recorded");
    CameraKeyWrite write;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = wanted;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    return an_answer(
        std::move(written),
        op + ": frame " + std::to_string(frame) + " " + (at == 0 ? std::string("added") : std::string("replaced")) +
            " one camera key of this scene's own track (" + camera_key_text(wanted) +
            "); the six curves are VMD's linear ones and the field of view landed as " + std::to_string(wanted.fov) +
            " whole degree(s), and one key is one step" + kTheCellsThisCallLeftAlone);
}

AnswerWith<EditData> the_camera_key_deleted(const Params &params, const EditData &edit, const session::View &,
                                            const session::EditStack &) {
    const std::string op = "motion_delete_camera_key";
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) +
                                   " is negative: the camera track has no position below zero -- nothing was written");
    const std::size_t at = camera_keys_at(edit, static_cast<FrameIndex>(frame));
    if (at == 0)
        return a_refusal(edit, op + ": refusing: this session's camera track has no key at frame " +
                                   std::to_string(frame) + " (" + std::to_string(edit.camera_keys().size()) +
                                   " key(s) at frames " + camera_frames_text(edit) + "; " +
                                   camera_neighbours_text(edit, static_cast<FrameIndex>(frame)) +
                                   "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion"
                                   " that never happened");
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
    return an_answer(std::move(written), op + ": this scene's camera track lost its key at frame " +
                                             std::to_string(frame) + " (the track now holds " +
                                             std::to_string(edit.camera_keys().size() - 1) +
                                             " key(s)), and that one key is one step" + kTheCellsThisCallLeftAlone);
}

using MorphKeyWriter = decltype(&the_morph_key_set);
using RecordWriter = decltype(&the_record_put_back);
using MorphRecordWriter = decltype(&the_morph_record_put_back);
using CameraKeyWriter = decltype(&the_camera_key_written);
using CameraDeleteWriter = decltype(&the_camera_key_deleted);
static_assert(writes_of_the_implementation<MorphKeyWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<RecordWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<MorphRecordWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<CameraKeyWriter> == Writes{true, false, false});
static_assert(writes_of_the_implementation<CameraDeleteWriter> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<MorphKeyWriter>);
static_assert(!touches_the_state_of_the_implementation<RecordWriter>);
static_assert(!touches_the_state_of_the_implementation<MorphRecordWriter>);
static_assert(!touches_the_state_of_the_implementation<CameraKeyWriter>);
static_assert(!touches_the_state_of_the_implementation<CameraDeleteWriter>);
}
}
