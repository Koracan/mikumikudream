#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "core/text_builder.h"
#include "operators/scene_camera.h"
#include "operators/door_internal.h"
#include "operators/values.h"
#include "operators/param.h"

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
void MorphKeyReport::write(OperatorData data) const {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("weight").number(weight);
    data.when(changed).key("written").truth(true);
    data.when(changed).key("action").text(inserted ? "inserted" : "replaced");
    data.when(!changed).key("no_op").truth(true);
}

//   One morph key taken away, and how many keys the track it left behind holds: a track that loses its last key leaves
//   the action, so zero says both that this was the last key and that the track is gone.
void DeletedMorphKeyReport::write(OperatorData data) const {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   One camera key taken away, and how many keys the track it left behind holds.
void DeletedCameraKeyReport::write(OperatorData data) const {
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   ---- one morph key -----------------------------------------------------------------------------------------
MorphKeyOutcome morph_key_written(const EditData &edit, const ModelCells &cells, const std::string &morph,
                                  long long frame, double weight) {
    const std::string op = "motion_set_morph_key";
    MorphKeyOutcome outcome;
    if (!model_carries_morph(*cells.asset, morph)) {
        TextBuilder why;
        why.literal(op)
            .literal(": refusing: morph '")
            .literal(morph)
            .literal("' is not in model '")
            .literal(cells.asset->name)
            .literal("' (")
            .integer(static_cast<long long>(cells.asset->morphs.size()))
            .literal(" morph(s): ");
        write_morph_name_list(why, cells.asset);
        outcome.refusal = why.literal("); refusing instead of writing a key nothing can reach (VMD tracks are"
                                      " matched by name, and creating a morph is a separate operation)")
                              .take();
        return outcome;
    }
    if (const std::string outside = frame_refused(op, static_cast<FrameIndex>(frame)); !outside.empty()) {
        outcome.refusal = outside;
        return outcome;
    }
    if (!std::isfinite(weight)) {
        outcome.refusal = TextBuilder()
                              .literal(op)
                              .literal(": refusing: the weight is not a finite number, and a morph key has to"
                                       " carry one -- nothing was written")
                              .take();
        return outcome;
    }
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at >= 2) {
        TextBuilder records;
        track->keyframes.records_at(static_cast<FrameIndex>(frame), [&records](const MorphKeyframe &key) {
            if (!records.value().empty())
                records.literal(", ");
            if (key.file_record >= 0) {
                records.literal("record ").integer(static_cast<long long>(key.file_record));
            } else {
                records.literal("record (inserted)");
            }
        });
        outcome.refusal = TextBuilder()
                              .literal(op)
                              .literal(": refusing: morph '")
                              .literal(morph)
                              .literal("' has ")
                              .integer(static_cast<long long>(at))
                              .literal(" records at frame ")
                              .integer(frame)
                              .literal(" (")
                              .literal(records.value())
                              .literal("). The key at this frame is AMBIGUOUS (the sampler takes the frame's first"
                                       " record in canonical order), so this operator refuses instead of picking for"
                                       " you -- nothing was written")
                              .take();
        return outcome;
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
        outcome.ok = true;
        outcome.weight = key.weight;
        return outcome;
    }
    MorphKeyWrite write;
    write.model = cells.index;
    write.morph = morph;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_morph_key_written(edit, write);
    if (!written.landed()) {
        outcome.refusal = TextBuilder()
                              .literal(op)
                              .literal(": refusing: ")
                              .literal(written.problem)
                              .literal("; nothing was written")
                              .take();
        return outcome;
    }
    outcome.ok = true;
    outcome.changed = true;
    outcome.inserted = at == 0;
    outcome.weight = key.weight;
    outcome.value = std::move(written.value);
    return outcome;
}

AnswerWith<EditData> morph_key_set(const op::motion_set_morph_key &params, ReportTo<MorphKeyReport> output,
                                   const EditData &edit, const session::View &view, const session::EditStack &) {
    const std::string op = "motion_set_morph_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params.model, edit, view, &cells, &why))
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(model_refused(op, why)));
    const std::string morph{*params.morph};
    const long long frame = *params.frame;
    MorphKeyOutcome outcome = morph_key_written(edit, cells, morph, frame, *params.weight);
    if (!outcome.ok)
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(outcome.refusal));
    output(MorphKeyReport{morph, static_cast<FrameIndex>(frame), outcome.weight, outcome.changed, outcome.inserted});
    if (!outcome.changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(*outcome.value));
}

//   A run of one morph track's keys, gone in one write: a track that keeps no key goes with the last one, and the value
//   is what the same deletions one key at a time would leave.
std::string morph_keys_taken_away(const EditData &edit, std::size_t model, const std::string &morph,
                                  std::vector<FrameIndex> frames, EditData *landing) {
    TrackKeysDelete write;
    write.model = model;
    write.track = TrackKeys::Morph;
    write.name = morph;
    write.frames = std::move(frames);
    WrittenEdit written = keys_of_a_track_removed(edit, write);
    if (!written.landed())
        return written.problem;
    *landing = morph_track_dropped_if_empty(std::move(written.value), model, morph);
    return {};
}

//   ---- one morph key taken away ---------------------------------------------------------------------------------
//   The one deletion both callers use: the key at that frame goes, and a track that loses its last key goes with it,
//   because an empty track is not a thing the file had. The refusal comes back as a sentence, or empty when it landed.
std::string morph_key_taken_away(const EditData &edit, std::size_t model, const std::string &morph, FrameIndex frame,
                                 EditData *landing) {
    return morph_keys_taken_away(edit, model, morph, std::vector<FrameIndex>{frame}, landing);
}

AnswerWith<EditData> morph_key_deleted(const op::motion_delete_morph_key &params,
                                       ReportTo<DeletedMorphKeyReport> output, const EditData &edit,
                                       const session::View &view, const session::EditStack &) {
    const std::string op = "motion_delete_morph_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(Optional<std::string_view>{}, edit, view, &cells, &why))
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(model_refused(op, why)));
    const std::string morph{*params.morph};
    if (morph.empty())
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder().literal(op).literal(
                                  ": refusing: it has to name the morph whose key is deleted -- a morph key is"
                                  " keyed by the morph's own name; nothing was written"));
    if (!model_carries_morph(*cells.asset, morph)) {
        TextBuilder why;
        why.literal(op)
            .literal(": refusing: morph '")
            .literal(morph)
            .literal("' is not in model '")
            .literal(cells.asset->name)
            .literal("' (")
            .integer(static_cast<long long>(cells.asset->morphs.size()))
            .literal(" morph(s): ");
        write_morph_name_list(why, cells.asset);
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              why.literal("); refusing instead of deleting a key nothing can reach (VMD tracks are"
                                          " matched by name); nothing was written"));
    }
    const long long frame = *params.frame;
    if (const std::string outside = frame_refused(op, static_cast<FrameIndex>(frame)); !outside.empty())
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(outside));
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at == 0) {
        const std::size_t count = track != nullptr ? track->keyframes.size() : 0;
        TextBuilder nearest;
        if (track == nullptr) {
            nearest.literal("the track has no keys at all");
        } else {
            const KeyNeighbourhoodOf<MorphKeyframe> near =
                track->keyframes.neighbourhood_of(static_cast<FrameIndex>(frame));
            nearest.literal("the nearest frames are ");
            if (near.at_or_before == nullptr)
                nearest.literal("(none below)");
            else
                nearest.integer(near.at_or_before->frame);
            nearest.literal(" and ");
            if (near.after == nullptr)
                nearest.literal("(none above)");
            else
                nearest.integer(near.after->frame);
        }
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: morph '")
                                  .literal(morph)
                                  .literal("' has no key at frame ")
                                  .integer(frame)
                                  .literal(" (")
                                  .integer(static_cast<long long>(count))
                                  .literal(" key(s) in this track; ")
                                  .literal(nearest.value())
                                  .literal("), so there is nothing to delete -- refusing instead of exiting 0 on a"
                                           " deletion that never happened"));
    }
    if (at > 1)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: morph '")
                                  .literal(morph)
                                  .literal("' has ")
                                  .integer(static_cast<long long>(at))
                                  .literal(" records at frame ")
                                  .integer(frame)
                                  .literal(". The key at this frame is AMBIGUOUS (the sampler takes the frame's first"
                                           " record in canonical order), so this operator refuses instead of picking"
                                           " for you -- nothing was written"));
    EditData landing = edit;
    const std::string problem =
        morph_key_taken_away(edit, cells.index, morph, static_cast<FrameIndex>(frame), &landing);
    if (!problem.empty())
        return keep_edit_data(
            AnswerWith<EditData>{}, edit,
            TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was written"));
    const MotionValue *after = landing.motion_of(cells.index);
    const MorphTrackValue *left = after == nullptr ? nullptr : morph_track_named(*after, morph);
    output(DeletedMorphKeyReport{morph, static_cast<FrameIndex>(frame), left == nullptr ? 0 : left->keyframes.size()});
    return an_answer(std::move(landing));
}

//   ---- the scene's own camera track ---------------------------------------------------------------------------
op::camera_set_key framing_as_a_key(const CameraParameters &framing) {
    return {.frame = static_cast<long long>(framing.frame),
            .look_at = Triple{framing.look_at.x, framing.look_at.y, framing.look_at.z},
            .rotation = Quad{framing.rotation.x, framing.rotation.y, framing.rotation.z, framing.rotation.w},
            .distance = framing.distance,
            .fov = framing.fov_degrees,
            .perspective = framing.perspective};
}

namespace {

bool camera_numbers_are_finite(const auto &args) {
    const auto finite = [](double v) { return std::isfinite(static_cast<float>(v)); };
    return (!args.distance || finite(*args.distance)) && (!args.fov || finite(*args.fov)) &&
           (!args.look_at || std::ranges::all_of(*args.look_at, finite)) &&
           (!args.rotation || std::ranges::all_of(*args.rotation, finite));
}

void apply_framing(const auto &args, auto &camera) {
    if (args.look_at) {
        const auto &[x, y, z] = *args.look_at;
        camera.look_at = {static_cast<float>(x), static_cast<float>(y), static_cast<float>(z)};
    }
    if (args.rotation) {
        const auto &[x, y, z, w] = *args.rotation;
        camera.rotation = {static_cast<float>(x), static_cast<float>(y), static_cast<float>(z), static_cast<float>(w)};
    }
    if (args.distance)
        camera.distance = static_cast<float>(*args.distance);
    if (args.perspective)
        camera.perspective = *args.perspective;
}

//   The sentence a framing with a number that is not finite is refused with: one for the key writer and for the view's
//   own seater, because a framing with a NaN in it cannot be drawn whichever place it lands in.
std::string non_finite_framing(const std::string &op) {
    return TextBuilder()
        .literal(op)
        .literal(": refusing: one of the numbers is not a finite number: a framing with a NaN in it cannot be drawn,"
                 " so nothing was done")
        .take();
}

bool same_camera_key(const CameraKeyframe &left, const CameraKeyframe &right) {
    return left.frame == right.frame && left.look_at.x == right.look_at.x && left.look_at.y == right.look_at.y &&
           left.look_at.z == right.look_at.z && left.rotation.x == right.rotation.x &&
           left.rotation.y == right.rotation.y && left.rotation.z == right.rotation.z &&
           left.rotation.w == right.rotation.w && left.distance == right.distance && left.fov == right.fov &&
           left.perspective == right.perspective && left.ix.x1 == right.ix.x1 && left.ix.y1 == right.ix.y1 &&
           left.ix.x2 == right.ix.x2 && left.ix.y2 == right.ix.y2 && left.iy.x1 == right.iy.x1 &&
           left.iy.y1 == right.iy.y1 && left.iy.x2 == right.iy.x2 && left.iy.y2 == right.iy.y2 &&
           left.iz.x1 == right.iz.x1 && left.iz.y1 == right.iz.y1 && left.iz.x2 == right.iz.x2 &&
           left.iz.y2 == right.iz.y2 && left.irotation.x1 == right.irotation.x1 &&
           left.irotation.y1 == right.irotation.y1 && left.irotation.x2 == right.irotation.x2 &&
           left.irotation.y2 == right.irotation.y2 && left.idistance.x1 == right.idistance.x1 &&
           left.idistance.y1 == right.idistance.y1 && left.idistance.x2 == right.idistance.x2 &&
           left.idistance.y2 == right.idistance.y2 && left.ifov.x1 == right.ifov.x1 && left.ifov.y1 == right.ifov.y1 &&
           left.ifov.x2 == right.ifov.x2 && left.ifov.y2 == right.ifov.y2;
}

int degrees_without_fraction(float degrees) { return static_cast<int>(std::lround(degrees)); }

void camera_curves_from(CameraKeyframe *key, const CameraKeyframe &from) {
    for (std::size_t channel = 0; channel < kCameraCurveChannelCount; channel++) {
        const CameraCurveChannel one = static_cast<CameraCurveChannel>(channel);
        camera_curve_of(*key, one) = camera_curve_of(from, one);
    }
}

//   The key a frame with no camera key starts from: the track's own framing there, and the curves of the key after it,
//   else of the one before it, else the linear ones a fresh key carries.
CameraKeyframe camera_key_of_the_track(const EditData &edit, FrameIndex frame) {
    const CameraParameters framing = values::scene_camera_at(edit.camera_keys(), frame).camera;
    CameraKeyframe key;
    key.frame = frame;
    key.look_at = framing.look_at;
    key.rotation = Vec4{framing.rotation.x, framing.rotation.y, framing.rotation.z, framing.rotation.w};
    key.distance = framing.distance;
    key.fov = degrees_without_fraction(framing.fov_degrees);
    key.perspective = framing.perspective;
    const KeyNeighbourhoodOf<CameraKeyframe> near = edit.camera_keys().neighbourhood_of(frame);
    if (near.after != nullptr)
        camera_curves_from(&key, *near.after);
    else if (near.at_or_before != nullptr)
        camera_curves_from(&key, *near.at_or_before);
    return key;
}

//   The curves one call gave, landed on one key: a channel the call does not name keeps the key's own curve.
void land_camera_curves(CameraKeyframe *key, const CameraCurves &given) {
    for (std::size_t slot = 0; slot < kCameraCurveChannelCount; slot++) {
        if (!given.channels[slot])
            continue;
        const std::array<double, kCurveNumbers> &numbers = *given.channels[slot];
        camera_curve_of(*key, static_cast<CameraCurveChannel>(slot)) =
            InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                               static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    }
}

}

//   One call's numbers landed on a framing: the five it names take the place of the ones it leaves out, and the eye is
//   settled from the three it is built from, so no caller has to remember that derivative.
bool camera_framing_of_a_call(const std::string &op, const op::set_view &params, const CameraParameters &base,
                              CameraParameters *framing, std::string *refusal) {
    if (!camera_numbers_are_finite(params)) {
        *refusal = non_finite_framing(op);
        return false;
    }
    CameraParameters next = base;
    apply_framing(params, next);
    if (params.fov)
        next.fov_degrees = static_cast<float>(*params.fov);
    next.eye = camera_eye(next.look_at, next.rotation, next.distance);
    *framing = next;
    return true;
}

//   One camera key written into the scene's own track: only the frame is required, and every field the call leaves out
//   keeps what the key at that frame already reads - a frame with no key reads the track's own framing there.
AnswerWith<EditData> camera_key_written(const std::string &op, const op::camera_set_key &params,
                                        ReportTo<CameraKeyOutcome> output, const EditData &edit) {
    const long long frame = *params.frame;
    if (frame < 0 || frame > kTheCameraFrameBound)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: frame ")
                                  .integer(frame)
                                  .literal(" is outside [0, ")
                                  .integer(kTheCameraFrameBound)
                                  .literal("]: a camera key lands on a frame that can be walked to; nothing was"
                                           " written"));
    if (!camera_numbers_are_finite(params))
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(non_finite_framing(op)));
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = edit.camera_keys().count_at(at);
    if (records >= 2)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: the camera track already carries ")
                                  .integer(static_cast<long long>(records))
                                  .literal(" keys at frame ")
                                  .integer(frame)
                                  .literal(". The key at this frame is AMBIGUOUS: the evaluator would silently pick the"
                                           " later one, so this operator refuses instead of picking for you -- nothing"
                                           " was written"));
    for (std::size_t slot = 0; slot < kCameraCurveChannelCount; slot++) {
        if (!params.interpolation || !params.interpolation->channels[slot])
            continue;
        const std::string why = curve_problem(camera_curve_channel_name(static_cast<CameraCurveChannel>(slot)),
                                              *params.interpolation->channels[slot]);
        if (!why.empty())
            return keep_edit_data(
                AnswerWith<EditData>{}, edit,
                TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was written"));
    }
    const CameraKeyframe *held = records == 1 ? edit.camera_keys().find(at) : nullptr;
    CameraKeyframe wanted = held != nullptr ? *held : camera_key_of_the_track(edit, at);
    apply_framing(params, wanted);
    if (params.fov)
        wanted.fov = degrees_without_fraction(static_cast<float>(*params.fov));
    if (params.interpolation)
        land_camera_curves(&wanted, *params.interpolation);
    if (held != nullptr && same_camera_key(*held, wanted)) {
        output({wanted, false, false});
        return an_answer_that_moved_nothing(edit);
    }
    CameraKeyWrite write;
    write.frame = at;
    write.has_key = true;
    write.key = wanted;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: ")
                                  .literal(written.problem)
                                  .literal("; nothing was written"));
    output({wanted, true, held == nullptr});
    return an_answer(std::move(written));
}

AnswerWith<EditData> camera_key_deleted(const op::camera_delete_key &params, ReportTo<DeletedCameraKeyReport> output,
                                        const EditData &edit, const session::View &, const session::EditStack &) {
    const std::string op = "camera_delete_key";
    const long long frame = *params.frame;
    if (frame < 0)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: frame ")
                                  .integer(frame)
                                  .literal(" is negative: the camera track has no position below zero -- nothing was"
                                           " written"));
    const std::size_t at = camera_keys_at(edit, static_cast<FrameIndex>(frame));
    if (at == 0)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: this session's camera track has no key at frame ")
                                  .integer(frame)
                                  .literal(" (")
                                  .integer(static_cast<long long>(edit.camera_keys().size()))
                                  .literal(" key(s) on the track), so there is nothing to delete -- refusing instead"
                                           " of exiting 0 on a deletion that never happened"));
    if (at > 1)
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: the camera track holds ")
                                  .integer(static_cast<long long>(at))
                                  .literal(" records at frame ")
                                  .integer(frame)
                                  .literal(". The key at this frame is AMBIGUOUS: the sampler silently picks one of"
                                           " them, so this operator refuses instead of picking for you -- nothing was"
                                           " written"));
    CameraKeyWrite write;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = false;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return keep_edit_data(AnswerWith<EditData>{}, edit,
                              TextBuilder()
                                  .literal(op)
                                  .literal(": refusing: ")
                                  .literal(written.problem)
                                  .literal("; nothing was written"));
    output(DeletedCameraKeyReport{static_cast<FrameIndex>(frame), edit.camera_keys().size() - 1});
    return an_answer(std::move(written));
}

namespace {

//   One frame this call folds, and the record that stays: the first one in canonical order, which is the record the
//   evaluator already reads there.
template <class Key> struct FoldedKey {
    std::size_t model = 0;
    std::string track;
    Key key;
    std::size_t removed = 0;
};

struct FoldPlan {
    std::vector<FoldedKey<BoneKeyframe>> bones;
    std::vector<FoldedKey<MorphKeyframe>> morphs;
    std::vector<FoldedKey<IkKeyframe>> ik_switches;
    std::vector<FoldedKey<BoneKeyframe>> controllers;
    std::vector<FoldedKey<CameraKeyframe>> camera_keys;
};

//   The frames one track carries more than one record at. The records of a frame arrive together and frames ascend, so
//   each frame is named once and asked how many records it carries; the record that opens it is the one to keep.
template <class Key>
void plan_of_keys(std::vector<FoldedKey<Key>> *plan, std::size_t model, const std::string &track,
                  const PersistentKeyMap<Key> &keys) {
    bool have = false;
    FrameIndex frame = 0;
    keys.for_each([&](const Key &key) {
        if (have && key.frame == frame)
            return;
        have = true;
        frame = key.frame;
        const std::size_t records = keys.count_at(frame);
        if (records >= 2)
            plan->push_back(FoldedKey<Key>{model, track, key, records - 1});
    });
}

template <class Key, class Track, class Name>
void plan_of_tracks(std::vector<FoldedKey<Key>> *plan, std::size_t model, const PersistentVector<Track> &tracks,
                    Name name_of) {
    for (std::size_t at = 0; at < tracks.size(); at++)
        plan_of_keys(plan, model, name_of(tracks.at(at)), tracks.at(at).keyframes);
}

template <class Key> std::size_t removed_records_of(const std::vector<FoldedKey<Key>> &plan) {
    std::size_t removed = 0;
    for (const FoldedKey<Key> &one : plan)
        removed += one.removed;
    return removed;
}

}

void FoldRecordsReport::write(OperatorData data) const {
    const OperatorData folded = data.when(counts.folded());
    folded.key("bone_frames").integer(static_cast<long long>(counts.bone_frames));
    folded.key("morph_frames").integer(static_cast<long long>(counts.morph_frames));
    folded.key("ik_frames").integer(static_cast<long long>(counts.ik_frames));
    folded.key("controller_frames").integer(static_cast<long long>(counts.controller_frames));
    folded.key("camera_frames").integer(static_cast<long long>(counts.camera_frames));
    folded.key("records_removed").integer(static_cast<long long>(counts.records_removed));
    folded.key("written").truth(true);
    data.when(!counts.folded()).key("no_op").truth(true);
}

//   Every frame of every model's action, and of the scene's own camera track, that carries more than one record, folded
//   onto its first record: one write per such frame, all of them landing together or none of them. Every frame then
//   holds exactly the record the evaluator already read there, so no frame evaluates any differently.
AnswerWith<EditData> folded_records(const op::fold_records &, ReportTo<FoldRecordsReport> output, const EditData &edit,
                                    const session::View &, const session::EditStack &) {
    const std::string op = "fold_records";
    FoldPlan plan;
    for (std::size_t model = 0; model < edit.models(); model++) {
        const MotionValue *motion = edit.motion_of(model);
        if (motion == nullptr)
            continue;
        plan_of_tracks(&plan.bones, model, motion->bone_tracks(),
                       [](const BoneTrackValue &track) { return track.bone_name; });
        plan_of_tracks(&plan.morphs, model, motion->morph_tracks(),
                       [](const MorphTrackValue &track) { return track.morph_name; });
        plan_of_tracks(&plan.ik_switches, model, motion->ik_tracks(),
                       [](const IkTrackValue &track) { return track.bone_name; });
        plan_of_tracks(&plan.controllers, model, motion->controller_tracks(),
                       [](const ControllerTrackValue &track) { return track.name; });
    }
    plan_of_keys(&plan.camera_keys, 0, std::string(), edit.camera_keys());

    FoldCounts counts;
    counts.bone_frames = plan.bones.size();
    counts.morph_frames = plan.morphs.size();
    counts.ik_frames = plan.ik_switches.size();
    counts.controller_frames = plan.controllers.size();
    counts.camera_frames = plan.camera_keys.size();
    counts.records_removed = removed_records_of(plan.bones) + removed_records_of(plan.morphs) +
                             removed_records_of(plan.ik_switches) + removed_records_of(plan.controllers) +
                             removed_records_of(plan.camera_keys);
    if (!counts.folded()) {
        output(FoldRecordsReport{counts});
        return an_answer_that_moved_nothing(edit);
    }

    EditData landing = edit;
    for (const FoldedKey<BoneKeyframe> &one : plan.bones) {
        BoneKeyWrite write;
        write.model = one.model;
        write.bone = one.track;
        write.frame = one.key.frame;
        write.has_key = true;
        write.key = one.key;
        WrittenEdit written = a_bone_key_written(landing, write);
        if (!written.landed())
            return keep_edit_data(AnswerWith<EditData>{}, edit,
                                  TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: ")
                                      .literal(written.problem)
                                      .literal("; nothing was written"));
        landing = std::move(written.value);
    }
    for (const FoldedKey<MorphKeyframe> &one : plan.morphs) {
        MorphKeyWrite write;
        write.model = one.model;
        write.morph = one.track;
        write.frame = one.key.frame;
        write.has_key = true;
        write.key = one.key;
        WrittenEdit written = a_morph_key_written(landing, write);
        if (!written.landed())
            return keep_edit_data(AnswerWith<EditData>{}, edit,
                                  TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: ")
                                      .literal(written.problem)
                                      .literal("; nothing was written"));
        landing = std::move(written.value);
    }
    for (const FoldedKey<IkKeyframe> &one : plan.ik_switches) {
        IkSwitchWrite write;
        write.model = one.model;
        write.bone = one.track;
        write.frame = one.key.frame;
        write.has_key = true;
        write.key = one.key;
        WrittenEdit written = an_ik_switch_written(landing, write);
        if (!written.landed())
            return keep_edit_data(AnswerWith<EditData>{}, edit,
                                  TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: ")
                                      .literal(written.problem)
                                      .literal("; nothing was written"));
        landing = std::move(written.value);
    }
    for (const FoldedKey<BoneKeyframe> &one : plan.controllers) {
        ControllerKeyWrite write;
        write.model = one.model;
        write.name = one.track;
        write.has_track = true;
        write.frame = one.key.frame;
        write.has_key = true;
        write.key = one.key;
        WrittenEdit written = a_controller_key_written(landing, write);
        if (!written.landed())
            return keep_edit_data(AnswerWith<EditData>{}, edit,
                                  TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: ")
                                      .literal(written.problem)
                                      .literal("; nothing was written"));
        landing = std::move(written.value);
    }
    for (const FoldedKey<CameraKeyframe> &one : plan.camera_keys) {
        CameraKeyWrite write;
        write.frame = one.key.frame;
        write.has_key = true;
        write.key = one.key;
        WrittenEdit written = a_camera_key_written(landing, write);
        if (!written.landed())
            return keep_edit_data(AnswerWith<EditData>{}, edit,
                                  TextBuilder()
                                      .literal(op)
                                      .literal(": refusing: ")
                                      .literal(written.problem)
                                      .literal("; nothing was written"));
        landing = std::move(written.value);
    }
    output(FoldRecordsReport{counts});
    return an_answer(std::move(landing));
}
MMDM_BIND(motion_delete_morph_key, morph_key_deleted, nullptr, declare_report<Report>,
          "delete one morph key at (morph, frame), leaving every other key untouched: deleting the"
          " last key of a track takes the track with it")

MMDM_BIND(motion_set_morph_key, morph_key_set, nullptr, declare_report<Report>,
          "insert or replace one morph key at (morph, frame), leaving every other key untouched: a name"
          " this model does not carry is refused by name, because a write never creates a morph. Its data"
          " says what happened: no_op means the key already carried exactly this weight, so nothing was"
          " written; written means the key was written, and action says whether it"
          " was inserted or replaced")

MMDM_BIND(
    fold_records, folded_records, nullptr, declare_report<Report>,
    "fold every frame of this session that carries more than one record onto that frame's first record in canonical"
    " order, in one step: the action's four track lists of every model and the scene's own camera track, and not"
    " one byte else. The first record is the one the evaluator reads at that frame, so every frame evaluates to the"
    " same pose and the same framing it did before. Its data says how many frames of each list it folded and how"
    " many records went; a session with no such frame answers no_op and writes nothing")

MMDM_BIND(camera_delete_key, camera_key_deleted, nullptr, declare_report<Report>,
          "delete one camera key of this scene's track at (frame), leaving every other camera key"
          " untouched: a frame with two records is ambiguous and refused")

}
}
