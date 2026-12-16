#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/edit_values.h"
#include "core/log_line.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/param.h"
#include "operators/table_internal.h"
#include "operators/values.h"
#include "core/text_builder.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

void write_bone_name_list(TextBuilder &out, const Skeleton &skeleton, std::size_t cap) {
    if (skeleton.bones.empty()) {
        out.literal("(none)");
        return;
    }
    const std::size_t shown = skeleton.bones.size() < cap ? skeleton.bones.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            out.literal(", ");
        out.literal("'").literal(skeleton.bones[i].name).literal("'");
    }
    if (skeleton.bones.size() > shown)
        out.literal(", ... (").integer(static_cast<long long>(skeleton.bones.size() - shown)).literal(" more)");
}

void write_morph_name_list(TextBuilder &out, const ModelAsset *asset, std::size_t cap) {
    if (asset == nullptr || asset->morphs.empty()) {
        out.literal("(none)");
        return;
    }
    const std::size_t shown = asset->morphs.size() < cap ? asset->morphs.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            out.literal(", ");
        out.literal("'").literal(asset->morphs[i].name).literal("'");
    }
    if (asset->morphs.size() > shown)
        out.literal(", ... (").integer(static_cast<long long>(asset->morphs.size() - shown)).literal(" more)");
}

bool model_carries_morph(const ModelAsset &asset, const std::string &morph) {
    for (const Morph &one : asset.morphs) {
        if (one.name == morph)
            return true;
    }
    return false;
}

//   The controllers a plan names, spelled the way the other name lists are: what a name could have been, said beside the
//   bones when neither reading answers.
void write_planned_controller_name_list(TextBuilder &out, const PlannedControllers &planned, std::size_t cap = 16) {
    if (planned.empty()) {
        out.literal("(none)");
        return;
    }
    const std::size_t shown = planned.size() < cap ? planned.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            out.literal(", ");
        out.literal("'").literal(planned[i].name).literal("'");
    }
    if (planned.size() > shown)
        out.literal(", ... (").integer(static_cast<long long>(planned.size() - shown)).literal(" more)");
}

bool same_curve(const InterpolationCurve &left, const InterpolationCurve &right) {
    return left.x1 == right.x1 && left.y1 == right.y1 && left.x2 == right.x2 && left.y2 == right.y2;
}

std::string curve_range_text() { return TextBuilder().literal("0..").integer(kCurveByteMaximum).take(); }

std::string curve_problem(std::string_view channel, const std::array<double, kCurveNumbers> &numbers) {
    const double highest = static_cast<double>(kCurveByteMaximum);
    for (std::size_t at = 0; at < numbers.size(); at++) {
        const double number = numbers[at];
        if (number >= 0.0 && number <= highest && number == static_cast<double>(static_cast<long long>(number)))
            continue;
        return TextBuilder()
            .literal("channel '")
            .literal(channel)
            .literal("' is four whole numbers in ")
            .literal(curve_range_text())
            .literal(" (the VMD format's quantisation), and ")
            .number(number)
            .literal(" (number ")
            .integer(static_cast<long long>(at + 1))
            .literal(" of its four) is not one of them")
            .take();
    }
    return {};
}

std::string frame_refused(const std::string &op, FrameIndex frame) {
    if (frame < 0)
        return TextBuilder()
            .literal(op)
            .literal(": refusing: frame ")
            .integer(frame)
            .literal(" is negative: the timeline has no position below zero -- nothing was written")
            .take();
    if (frame > kTheAbsurdFrameBound)
        return TextBuilder()
            .literal(op)
            .literal(": refusing: frame ")
            .integer(frame)
            .literal(" is beyond the ABSURD frame bound (")
            .integer(kTheAbsurdFrameBound)
            .literal("), which no real motion reaches: the model is broken, this number is nonsense -- the motion's"
                     " end is a consequence of its keys, not the thing that refused this frame; nothing was written")
            .take();
    return {};
}

AnswerWith<EditData> an_answer(EditData landing) { return AnswerWith<EditData>(std::move(landing)); }

AnswerWith<EditData> an_answer(WrittenEdit written) { return an_answer(std::move(written.value)); }

//   A call that ran and left the value where it stood: the identity it hands back is the one it was given, so the scope
//   that runs it pushes no step. That nothing moved is the operator's own no_op fact, written before this.
AnswerWith<EditData> an_answer_that_moved_nothing(const EditData &edit) { return AnswerWith<EditData>(edit); }

namespace {

//   One channel's four numbers, in the order the VMD block carries them.
void write_one_curve(OperatorData data, const char *channel, const InterpolationCurve &curve) {
    data.key(channel).begin_array().integer(curve.x1).integer(curve.y1).integer(curve.x2).integer(curve.y2).end_array();
}

}

void write_key_facts(OperatorData &data, const std::string &name, const BoneKeyframe &key) {
    data.key("name").text(name);
    data.key("frame").integer(static_cast<long long>(key.frame));
    data.key("translation")
        .begin_array()
        .number(key.translation.x)
        .number(key.translation.y)
        .number(key.translation.z)
        .end_array();
    data.key("rotation")
        .begin_array()
        .number(key.rotation.x)
        .number(key.rotation.y)
        .number(key.rotation.z)
        .number(key.rotation.w)
        .end_array();
    data.key("interpolation").begin_object();
    for (std::size_t channel = 0; channel < kBoneCurveChannelCount; channel++) {
        const BoneCurveChannel one = static_cast<BoneCurveChannel>(channel);
        write_one_curve(data, bone_curve_channel_name(one), bone_curve_of(key, one));
    }
    data.end_object();
    data.key("interpolation_from_file").truth(key.file_record >= 0);
}

void write_key_set_data(OperatorData &data, const std::string &name, const BoneKeyframe &key, bool changed,
                        bool inserted) {
    write_key_facts(data, name, key);
    data.when(changed).key("action").text(inserted ? "inserted" : "replaced");
    data.when(!changed).key("no_op").truth(true);
}

void KeySetReport::write(OperatorData data) const { write_key_set_data(data, name, key, changed, inserted); }

void write_camera_key_facts(OperatorData &data, const CameraKeyframe &key) {
    data.key("frame").integer(static_cast<long long>(key.frame));
    data.key("look_at").begin_array().number(key.look_at.x).number(key.look_at.y).number(key.look_at.z).end_array();
    data.key("rotation")
        .begin_array()
        .number(key.rotation.x)
        .number(key.rotation.y)
        .number(key.rotation.z)
        .number(key.rotation.w)
        .end_array();
    data.key("distance").number(key.distance);
    data.key("fov").integer(key.fov);
    data.key("perspective").truth(key.perspective);
    data.key("interpolation").begin_object();
    for (std::size_t channel = 0; channel < kCameraCurveChannelCount; channel++) {
        const CameraCurveChannel one = static_cast<CameraCurveChannel>(channel);
        write_one_curve(data, camera_curve_channel_name(one), camera_curve_of(key, one));
    }
    data.end_object();
}

//   The answer of one camera key write: the key as it now reads, and either the action that wrote it or the fact that
//   the key already read exactly these numbers and curves.
void CameraKeyOutcome::write(OperatorData data) const {
    write_camera_key_facts(data, key);
    data.when(changed).key("action").text(inserted ? "inserted" : "replaced");
    data.when(!changed).key("no_op").truth(true);
}

AnswerWith<EditData> a_refusal(const EditData &edit, const std::string &why) {
    AnswerWith<EditData> answer(edit);
    answer.refuse(why);
    return answer;
}

bool model_of_this_call(const Optional<std::string_view> &model, const EditData &edit, const session::View &view,
                        ModelCells *cells, std::string *refusal) {
    std::size_t index = 0;
    std::string why;
    const bool named = static_cast<bool>(model);
    const std::string_view text = named ? *model : std::string_view{};
    if (!model_a_call_names(edit, view, named, text, &index, &why)) {
        *refusal = why;
        return false;
    }
    cells->index = index;
    cells->model = edit.model_at(index);
    cells->motion = edit.motion_of(index);
    cells->asset = asset_of(edit, index);
    if (cells->model == nullptr || cells->motion == nullptr || cells->asset == nullptr) {
        return refuse(refusal, TextBuilder()
                                   .literal("model ")
                                   .integer(static_cast<long long>(index))
                                   .literal(" names no skeleton and no action this scene can reach: this scene"
                                            " holds ")
                                   .integer(static_cast<long long>(edit.models()))
                                   .literal(" model(s)"));
    }
    return true;
}

std::string model_refused(const std::string &op, const std::string &why) {
    return TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was written").take();
}

ControllerPlace place_of_a_name(const ModelAsset &asset, const std::string &name) {
    return locate_controller(asset.skeleton, planned_controllers_of(asset), name);
}

//   A name that is neither: both readings are named, because the caller wrote one name and cannot tell which of the two
//   it meant. A name is what a key is addressed by, so naming a third thing here would be inventing a subject.
std::string name_refused(const std::string &op, const ModelAsset &asset, const std::string &name, const char *nothing) {
    const PlannedControllers planned = planned_controllers_of(asset);
    TextBuilder why;
    why.literal(op)
        .literal(": refusing: '")
        .literal(name)
        .literal("' is not a bone of model '")
        .literal(asset.name)
        .literal("' (")
        .integer(static_cast<long long>(asset.skeleton.bones.size()))
        .literal(" bones: ");
    write_bone_name_list(why, asset.skeleton);
    why.literal(") and not a controller its chain plan names (")
        .integer(static_cast<long long>(planned.size()))
        .literal(" controller(s): ");
    write_planned_controller_name_list(why, planned);
    return why.literal("); a key is addressed by a name that is one of those two, and this name is neither; ")
        .literal(nothing)
        .take();
}

//   The record a key carries: two halves, the frame it lands on, the curves an inserted key takes from its neighbours
//   and the file record it no longer has (an edited key is not the file's own record any more). A bone's track and a
//   controller's track carry the same keys, so both branches read their neighbours here.
template <class Track> BoneKeyframe key_from_neighbours(const Track *track, FrameIndex frame) {
    BoneKeyframe key;
    key.frame = frame;
    key.file_record = -1;
    if (track == nullptr) {
        set_curves(key, kDefaultInsertedKeyCurves);
        return key;
    }
    const KeyNeighbourhoodOf<BoneKeyframe> near = track->keyframes.neighbourhood_of(frame);
    if (near.after != nullptr)
        set_curves(key, curves_of_key(*near.after));
    else if (near.at_or_before != nullptr)
        set_curves(key, curves_of_key(*near.at_or_before));
    else
        set_curves(key, kDefaultInsertedKeyCurves);
    return key;
}

Vec4 vec4(const Quat &rotation) { return Vec4{rotation.x, rotation.y, rotation.z, rotation.w}; }

ChannelCurves channel_curves_of(const BoneCurves &given) {
    ChannelCurves result;
    for (std::size_t slot = 0; slot < kBoneCurveChannelCount; slot++) {
        if (!given.channels[slot])
            continue;
        result.value[slot] = *given.channels[slot];
        result.given = static_cast<std::uint8_t>(result.given | (1u << slot));
    }
    return result;
}

namespace {

//   The curves one call gave, landed on one key: a channel whose four numbers are exactly the ones the key already
//   carries is not a write, and a key drops the VMD block it was read with only when one of them really moves.
bool land_curves(BoneKeyframe *key, const ChannelCurves &given) {
    bool moved = false;
    for (std::size_t slot = 0; slot < kBoneCurveChannelCount; slot++) {
        if (!given.named(slot))
            continue;
        InterpolationCurve &slot_curve = bone_curve_of(*key, static_cast<BoneCurveChannel>(slot));
        const std::array<double, kCurveNumbers> &numbers = given.value[slot];
        const InterpolationCurve wanted{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                                        static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
        if (same_curve(slot_curve, wanted))
            continue;
        slot_curve = wanted;
        moved = true;
    }
    if (moved) {
        key->raw_interpolation.clear();
        key->file_record = -1;
    }
    return moved;
}

//   The refusal one rotation key on a driven link gets: the chain that produces the bone's local rotation is named with
//   its goal, and the one call that switches it off at this frame is spelled out, because that is the only way the same
//   write lands. A chain the model brings and a chain this tool planned are named as the two different things they are.
std::string driven_link_refused(const std::string &op, const std::string &bone, FrameIndex frame,
                                const IkDrivingChain &chain) {
    TextBuilder why;
    why.literal(op)
        .literal(": refusing to write a key on '")
        .literal(bone)
        .literal("' at frame ")
        .integer(frame)
        .literal(": its local rotation at this frame is produced by ");
    if (chain.from_the_model)
        why.literal("the model's own IK '")
            .literal(chain.chain)
            .literal("' (target '")
            .literal(chain.goal)
            .literal("'), which this motion has switched on at this frame. Key the IK bone's own translate handle"
                     " instead, or");
    else
        why.literal("the arm chain this tool generated '")
            .literal(chain.constraint)
            .literal("' (goal controller '")
            .literal(chain.goal)
            .literal("', its switch recorded on '")
            .literal(chain.switch_bone)
            .literal("'), which this motion has switched on at this frame. Key that chain's goal controller instead,"
                     " or");
    return why.literal(" switch that chain's IK off at this frame with ik_set_key('")
        .literal(chain.chain)
        .literal("', frame, driven=false) and then write this key; nothing was written")
        .take();
}

//   The refusal one call that asks for a zero quaternion gets, whichever subject it named: a zero quaternion is not an
//   orientation, and neither branch normalizes or substitutes one.
std::string degenerate_rotation_refused(const std::string &op, const Vec4 &rotation) {
    const double norm =
        std::sqrt(static_cast<double>(rotation.x) * rotation.x + static_cast<double>(rotation.y) * rotation.y +
                  static_cast<double>(rotation.z) * rotation.z + static_cast<double>(rotation.w) * rotation.w);
    return TextBuilder()
        .literal(op)
        .literal(": rotation is degenerate (norm ")
        .number(norm)
        .literal(" < ")
        .number(kRotationDegenerateNorm)
        .literal("): a zero quaternion is not an orientation, and this operator never silently normalizes or"
                 " substitutes one -- nothing was written")
        .take();
}

//   The records one frame carries, named one by one: a file that repeated a frame leaves more than one, and the records
//   an edit wrote carry no file record of their own.
void write_record_list(TextBuilder &out, const PersistentKeyMap<BoneKeyframe> &keys, FrameIndex frame) {
    bool first = true;
    keys.records_at(frame, [&out, &first](const BoneKeyframe &key) {
        if (!first)
            out.literal(", ");
        first = false;
        if (key.file_record >= 0)
            out.literal("record ").integer(key.file_record);
        else
            out.literal("record (inserted)");
    });
}

//   The refusal one deletion gets at a frame the track carries no key on: how many keys the track holds and where the
//   nearest ones stand, so a caller can see that the frame it named is not the one it meant.
void no_key_to_delete(std::string *problem, const char *subject, const std::string &name, FrameIndex frame,
                      const PersistentKeyMap<BoneKeyframe> *keys) {
    const std::size_t count = keys != nullptr ? keys->size() : 0;
    TextBuilder why;
    why.literal(subject)
        .literal(" '")
        .literal(name)
        .literal("' has no key at frame ")
        .integer(frame)
        .literal(" (")
        .integer(static_cast<long long>(count))
        .literal(" key(s) in this track; ");
    if (count == 0) {
        why.literal("the track has no keys at all");
    } else {
        const KeyNeighbourhoodOf<BoneKeyframe> near = keys->neighbourhood_of(frame);
        why.literal("the nearest frames are ");
        if (near.at_or_before != nullptr)
            why.integer(near.at_or_before->frame);
        else
            why.literal("(none below)");
        why.literal(" and ");
        if (near.after != nullptr)
            why.integer(near.after->frame);
        else
            why.literal("(none above)");
    }
    refuse(problem, why.literal("), so there is nothing to delete -- refusing instead of exiting 0 on a deletion"
                                " that never happened"));
}

//   The refusal a frame that carries more than one record gets: the evaluator takes the frame's first record in
//   canonical order, so naming the ones it did not take is the only honest answer.
void records_at_one_frame_refused(std::string *problem, const char *subject, const std::string &name, FrameIndex frame,
                                  const PersistentKeyMap<BoneKeyframe> &keys) {
    TextBuilder why;
    why.literal(subject)
        .literal(" '")
        .literal(name)
        .literal("' has ")
        .integer(static_cast<long long>(keys.count_at(frame)))
        .literal(" records at frame ")
        .integer(frame)
        .literal(" (");
    write_record_list(why, keys, frame);
    refuse(problem, why.literal("). The key at this frame is AMBIGUOUS: the evaluator takes the frame's first"
                                " record in canonical order, so this operator refuses instead of picking for you"
                                " -- nothing was written"));
}

//   The channels a call names, judged against what a curve can carry: the first number that is not a whole one a curve
//   holds refuses the write, named with the channel it was given for.
bool curves_refused(std::string *problem, const std::string &op, const ChannelCurves &curves) {
    for (std::size_t slot = 0; slot < kBoneCurveChannelCount; slot++) {
        if (!curves.named(slot))
            continue;
        const std::string why =
            curve_problem(bone_curve_channel_name(static_cast<BoneCurveChannel>(slot)), curves.value[slot]);
        if (why.empty())
            continue;
        refuse(problem,
               TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was written"));
        return true;
    }
    return false;
}

}

BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                const std::string &bone, FrameIndex frame, const BoneKeyNumbers &numbers) {
    BoneKeyOutcome out;
    const Skeleton &skeleton = cells.asset->skeleton;
    const BoneIndex bone_index = skeleton.find(bone);
    if (bone_index < 0) {
        TextBuilder why;
        why.literal(op)
            .literal(": refusing: bone '")
            .literal(bone)
            .literal("' is not in model '")
            .literal(cells.asset->name)
            .literal("' (")
            .integer(static_cast<long long>(skeleton.bones.size()))
            .literal(" bones: ");
        write_bone_name_list(why, skeleton);
        refuse(&out.refusal, why.literal("); refusing instead of writing a key nothing can reach (VMD tracks are"
                                         " matched by name); nothing was written"));
        return out;
    }
    if (const std::string outside = frame_refused(op, frame); !outside.empty()) {
        out.refusal = outside;
        return out;
    }
    //   One walk of the motion's tracks answers both which track this bone is keyed on and where it stands, and the
    //   write below is handed that position: the same lookup is not done four times for one key.
    const PersistentVector<BoneTrackValue> &bone_tracks = cells.motion->bone_tracks();
    const std::size_t track_position = bone_track_position(*cells.motion, bone);
    const BoneTrackValue *track = track_position < bone_tracks.size() ? &bone_tracks.at(track_position) : nullptr;
    const std::size_t at = track != nullptr ? track->keyframes.count_at(frame) : 0;
    if (at >= 2) {
        records_at_one_frame_refused(&out.refusal, "bone", bone, frame, track->keyframes);
        return out;
    }

    if (curves_refused(&out.refusal, op, numbers.curves))
        return out;

    //   A replace that would land the numbers the key already carries is answered before the IK links are judged: there
    //   is no write for that judgement to refuse, so the links are never sampled for it.
    BoneKeyframe key;
    if (at != 0) {
        key = *track->keyframes.find(frame);
        const BoneKeyframe before = key;
        if (numbers.has_translation)
            key.translation = numbers.translation;
        if (numbers.has_rotation)
            key.rotation = numbers.rotation;
        const bool curves_moved = land_curves(&key, numbers.curves);
        const bool moved =
            (numbers.has_translation &&
             (before.translation.x != key.translation.x || before.translation.y != key.translation.y ||
              before.translation.z != key.translation.z)) ||
            (numbers.has_rotation && (before.rotation.x != key.rotation.x || before.rotation.y != key.rotation.y ||
                                      before.rotation.z != key.rotation.z || before.rotation.w != key.rotation.w)) ||
            curves_moved;
        if (!moved) {
            //   The write that lands what the key already carries is answered with the value it came in with: a replace
            //   that changed nothing is not a refusal, and every ok answer carries the value it stands on.
            out.value = edit;
            out.ok = true;
            out.changed = false;
            out.key = key;
            return out;
        }
    }

    //   A chain decides this frame's local rotation on the links it drives, whatever its source: a rotation written
    //   there could not carry the pose a reader sees, so the write is refused and the chain's own handle is named
    //   instead. A key written without a rotation - a translation, or only curves - lands, because it claims nothing
    //   about that rotation.
    if (numbers.has_rotation) {
        const ChainPlanLookup planned = chains_planned_for(*cells.asset);
        const IkDrivingChain driving =
            ik_chain_driving_at(*cells.asset, planned.plan, *cells.motion, frame, bone_index);
        if (driving.driving) {
            out.refusal = driven_link_refused(op, bone, frame, driving);
            return out;
        }
    }

    if (numbers.has_rotation && rotation_is_degenerate(numbers.rotation)) {
        out.refusal = degenerate_rotation_refused(op, numbers.rotation);
        return out;
    }

    if (at != 0) {
        BoneKeyWrite write;
        write.model = cells.index;
        write.bone = bone;
        write.frame = frame;
        write.has_key = true;
        write.track = track_position;
        write.key = key;
        WrittenEdit written = a_bone_key_written(edit, write);
        if (!written.landed()) {
            refuse(&out.refusal, TextBuilder()
                                     .literal(op)
                                     .literal(": refusing: ")
                                     .literal(written.problem)
                                     .literal("; nothing was written"));
            return out;
        }
        out.value = std::move(written.value);
        out.ok = true;
        out.changed = true;
        out.key = key;
        return out;
    }

    key = key_from_neighbours(track, frame);
    //   A half the call left out keeps the motion's own value at that frame, which is the pose the insert is pinning.
    const SampledBoneMotion sample = MotionSampler(*cells.asset, *cells.motion).bone_at(frame, bone_index);
    key.translation = numbers.has_translation ? numbers.translation : sample.translate;
    key.rotation = numbers.has_rotation ? numbers.rotation : vec4(sample.rotate);
    land_curves(&key, numbers.curves);
    BoneKeyWrite write;
    write.model = cells.index;
    write.bone = bone;
    write.frame = frame;
    write.has_key = true;
    write.track = track_position;
    write.key = key;
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed()) {
        refuse(&out.refusal, TextBuilder()
                                 .literal(op)
                                 .literal(": refusing: ")
                                 .literal(written.problem)
                                 .literal("; nothing was written"));
        return out;
    }
    out.value = std::move(written.value);
    out.ok = true;
    out.changed = true;
    out.inserted = true;
    out.key = key;
    return out;
}

namespace {

//   The controller track a name stands on and the record it holds at this frame: the two facts the controller branch
//   reads before it judges anything.
struct AtTheController {
    const ControllerTrackValue *track = nullptr;
    const BoneKeyframe *key = nullptr;
    std::size_t records = 0;
};

AtTheController controller_at(const MotionValue &motion, const std::string &name, FrameIndex frame) {
    AtTheController out;
    out.track = controller_track_named(motion, name);
    if (out.track == nullptr)
        return out;
    out.records = out.track->keyframes.count_at(frame);
    if (out.records == 1)
        out.key = out.track->keyframes.find(frame);
    return out;
}

}

//   One controller key: the very record a bone key is, standing in the track the plan's name answers. The fixed axes,
//   the movable slots and the IK chain's protection belong to the bone branch, because they are facts about a bone of
//   the model; a controller is not a bone of it, so nothing here asks them.
BoneKeyOutcome controller_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                      const std::string &name, FrameIndex frame, const BoneKeyNumbers &numbers) {
    BoneKeyOutcome out;
    if (const std::string outside = frame_refused(op, frame); !outside.empty()) {
        out.refusal = outside;
        return out;
    }
    const AtTheController here = controller_at(*cells.motion, name, frame);
    if (here.records >= 2) {
        records_at_one_frame_refused(&out.refusal, "the controller", name, frame, here.track->keyframes);
        return out;
    }
    if (curves_refused(&out.refusal, op, numbers.curves))
        return out;

    BoneKeyframe key;
    if (here.records != 0) {
        key = *here.key;
        const BoneKeyframe before = key;
        if (numbers.has_translation)
            key.translation = numbers.translation;
        if (numbers.has_rotation)
            key.rotation = numbers.rotation;
        const bool curves_moved = land_curves(&key, numbers.curves);
        const bool moved =
            (numbers.has_translation &&
             (before.translation.x != key.translation.x || before.translation.y != key.translation.y ||
              before.translation.z != key.translation.z)) ||
            (numbers.has_rotation && (before.rotation.x != key.rotation.x || before.rotation.y != key.rotation.y ||
                                      before.rotation.z != key.rotation.z || before.rotation.w != key.rotation.w)) ||
            curves_moved;
        if (!moved) {
            out.value = edit;
            out.ok = true;
            out.changed = false;
            out.key = key;
            return out;
        }
    }

    if (numbers.has_rotation && rotation_is_degenerate(numbers.rotation)) {
        out.refusal = degenerate_rotation_refused(op, numbers.rotation);
        return out;
    }

    if (here.records != 0) {
        ControllerKeyWrite write;
        write.model = cells.index;
        write.name = name;
        write.has_track = true;
        write.frame = frame;
        write.has_key = true;
        write.key = key;
        WrittenEdit written = a_controller_key_written(edit, write);
        if (!written.landed()) {
            refuse(&out.refusal, TextBuilder()
                                     .literal(op)
                                     .literal(": refusing: ")
                                     .literal(written.problem)
                                     .literal("; nothing was written"));
            return out;
        }
        out.value = std::move(written.value);
        out.ok = true;
        out.changed = true;
        out.key = key;
        return out;
    }

    key = key_from_neighbours(here.track, frame);
    //   A half the call left out keeps the motion's own value at that frame, which is the value the insert is pinning.
    SampledController sample;
    sample_controller_track(*cells.motion, name, frame, &sample);
    key.translation = numbers.has_translation ? numbers.translation : sample.offset;
    key.rotation = numbers.has_rotation ? numbers.rotation : sample.rotation;
    land_curves(&key, numbers.curves);
    ControllerKeyWrite write;
    write.model = cells.index;
    write.name = name;
    write.has_track = true;
    write.frame = frame;
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_controller_key_written(edit, write);
    if (!written.landed()) {
        refuse(&out.refusal, TextBuilder()
                                 .literal(op)
                                 .literal(": refusing: ")
                                 .literal(written.problem)
                                 .literal("; nothing was written"));
        return out;
    }
    out.value = std::move(written.value);
    out.ok = true;
    out.changed = true;
    out.inserted = true;
    out.key = key;
    return out;
}

//   A name says which subject, and there is no third answer: the model's own bone first, the controllers its chain plan
//   names second, and a name that is neither is refused with both readings named.
BoneKeyOutcome motion_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                  BoneKeyEditKind kind, const std::string &name, FrameIndex frame,
                                  const BoneKeyNumbers &numbers) {
    if (kind == BoneKeyEditKind::Delete)
        return motion_keys_deleted(edit, cells, op, name, std::vector<FrameIndex>{frame});
    switch (place_of_a_name(*cells.asset, name).kind) {
    case ControllerKind::Bone:
        return bone_key_written(edit, cells, op, name, frame, numbers);
    case ControllerKind::Controller:
        return controller_key_written(edit, cells, op, name, frame, numbers);
    case ControllerKind::Missing:
        break;
    }
    BoneKeyOutcome out;
    out.refusal = name_refused(op, *cells.asset, name, "nothing was written");
    return out;
}

//   A controller track that loses its last key leaves the action: the plan, not the track, is what says this controller
//   exists, so nothing becomes unreachable and an empty track carries nothing a reader could ask for.
EditData controller_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &name) {
    const MotionValue *after = edit.motion_of(model);
    if (after == nullptr)
        return edit;
    const ControllerTrackValue *track = controller_track_named(*after, name);
    if (track == nullptr || !track->keyframes.empty())
        return edit;
    ControllerTrackDrop drop;
    drop.model = model;
    drop.name = name;
    WrittenEdit written = a_controller_track_dropped(edit, drop);
    if (!written.landed())
        return edit;
    return std::move(written.value);
}

//   A run of one track's keys, gone in one write: every frame is judged before the track is rewritten, so a run with one
//   cell this layer cannot delete refuses whole and leaves the value it came in with. The one key a name-addressed door
//   deletes and the whole set a selection deletes both come through here, so both judge a key the same way and both pay
//   the track once instead of once per key.
BoneKeyOutcome motion_keys_deleted(const EditData &edit, const ModelCells &cells, const std::string &op,
                                   const std::string &name, std::vector<FrameIndex> frames) {
    BoneKeyOutcome out;
    const ControllerPlace place = place_of_a_name(*cells.asset, name);
    if (place.kind == ControllerKind::Missing) {
        out.refusal = name_refused(op, *cells.asset, name, "nothing was written");
        return out;
    }
    const bool a_bone = place.kind == ControllerKind::Bone;
    const char *subject = a_bone ? "bone" : "the controller";
    const PersistentKeyMap<BoneKeyframe> *keys = nullptr;
    if (a_bone) {
        const BoneTrackValue *track = bone_track_named(*cells.motion, name);
        keys = track != nullptr ? &track->keyframes : nullptr;
    } else {
        const ControllerTrackValue *track = controller_track_named(*cells.motion, name);
        keys = track != nullptr ? &track->keyframes : nullptr;
    }
    for (const FrameIndex frame : frames) {
        if (const std::string outside = frame_refused(op, frame); !outside.empty()) {
            out.refusal = outside;
            return out;
        }
        const std::size_t records = keys != nullptr ? keys->count_at(frame) : 0;
        if (records >= 2) {
            records_at_one_frame_refused(&out.refusal, subject, name, frame, *keys);
            return out;
        }
        if (records == 0) {
            no_key_to_delete(&out.refusal, subject, name, frame, keys);
            return out;
        }
    }
    TrackKeysDelete write;
    write.model = cells.index;
    write.track = a_bone ? TrackKeys::Bone : TrackKeys::Controller;
    write.name = name;
    write.frames = std::move(frames);
    WrittenEdit written = keys_of_a_track_removed(edit, write);
    if (!written.landed()) {
        refuse(&out.refusal, TextBuilder()
                                 .literal(op)
                                 .literal(": refusing: ")
                                 .literal(written.problem)
                                 .literal("; nothing was written"));
        return out;
    }
    //   A controller track that loses its last key leaves the action; a bone's own track keeps its place, because the
    //   skeleton is what says that bone exists.
    out.value = a_bone ? std::move(written.value)
                       : controller_track_dropped_if_empty(std::move(written.value), cells.index, name);
    out.ok = true;
    out.changed = true;
    out.removed = true;
    return out;
}

//   A morph track that loses its last key leaves the motion: the action goes back to what it was before that key was
//   written, and an empty track is not a thing the file had.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph) {
    const Model *held = edit.model_at(model);
    const MotionValue *after = edit.motion_of(model);
    if (held == nullptr || after == nullptr)
        return edit;
    const MorphTrackValue *track = morph_track_named(*after, morph);
    if (track == nullptr || !track->keyframes.empty())
        return edit;
    MotionWrite write;
    write.model = model;
    write.motion = after->without_morph_track(morph);
    WrittenEdit written = a_motion_written(edit, write);
    if (!written.landed())
        return edit;
    return std::move(written.value);
}

//   The camera track's own two readings: how many records stand at a frame, and where the nearest ones are.
std::size_t camera_keys_at(const EditData &edit, FrameIndex frame) { return edit.camera_keys().count_at(frame); }

}
}
