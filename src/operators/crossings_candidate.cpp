#include "operators/crossings_candidate.h"

#include "core/bone_hierarchy.h"
#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "eval/append_source.h"
#include "eval/skinning.h"
#include "operators/derived_store.h"
#include "operators/world.h"
#include "session/view_write.h"

#include <algorithm>
#include <cmath>
#include <numeric>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

//   The matrix noise this pipeline carries: one pose taken out through the bone stream and back in again moves a
//   component by up to 2.3e-5, while a turn of one degree moves the same components by about 0.017.
constexpr float kMovedEpsilon = 1e-3f;

//   Tighter than the moved test above, because a pair this close to standing still has its settled reading taken over
//   whole instead of read again: 1e-4 on a ten-unit lever is about a millimetre of depth, still four times the noise.
constexpr float kUnmovedEpsilon = 1e-4f;

//   A bone that turned by less than this did not turn: the pose pipeline itself moves a world matrix's rotation by
//   about a thousandth of a degree, and every increment a caller asks for is a whole degree.
constexpr float kTurnedAtLeast = 0.01f;

//   Two bones whose angles stand within this of each other turned as one: a child inherits its parent's turn, so the
//   bone a candidate actually names has to win the tie against the descendants that turned with it. The first bone of a
//   tie wins, and a skeleton lists a parent before its children.
constexpr float kTurnedAlike = 1e-3f;

//   The angle one bone's world turned through: the sine of the relative rotation R_candidate R_settled^T is its skew
//   part and the cosine is half its trace minus a half, so the angle is the atan2 of the two. The trace alone will not
//   do: read off acos it answers a hundredth of a degree for two matrices that are the same number, because a float
//   rotation matrix is not exactly orthonormal and its own trace is not exactly three. The skew of R R^T is zero
//   whatever R is, so a world that did not move reads as no turn. The sums are taken in double over float values, so
//   the products are exact.
float turned_degrees(const Mat4 &settled, const Mat4 &candidate) {
    const auto at = [](const Mat4 &matrix, int row, int column) {
        return static_cast<double>(matrix.m[column * 4 + row]);
    };
    double trace = 0.0;
    double skew_x = 0.0, skew_y = 0.0, skew_z = 0.0;
    for (int k = 0; k < 3; k++) {
        trace += at(candidate, 0, k) * at(settled, 0, k) + at(candidate, 1, k) * at(settled, 1, k) +
                 at(candidate, 2, k) * at(settled, 2, k);
        skew_x += at(candidate, 2, k) * at(settled, 1, k) - at(candidate, 1, k) * at(settled, 2, k);
        skew_y += at(candidate, 0, k) * at(settled, 2, k) - at(candidate, 2, k) * at(settled, 0, k);
        skew_z += at(candidate, 1, k) * at(settled, 0, k) - at(candidate, 0, k) * at(settled, 1, k);
    }
    const double sine = 0.5 * std::sqrt(skew_x * skew_x + skew_y * skew_y + skew_z * skew_z);
    const double cosine = 0.5 * (trace - 1.0);
    return static_cast<float>(std::atan2(sine, cosine) * 180.0 / static_cast<double>(kPi));
}

bool near_identity(const Mat4 &matrix, float epsilon = kMovedEpsilon) {
    const Mat4 identity;
    for (int i = 0; i < 16; i++) {
        if (std::fabs(matrix.m[i] - identity.m[i]) > epsilon)
            return false;
    }
    return true;
}

void deform_order_of(const DeformSkeleton &skeleton, std::vector<BoneIndex> *out) {
    out->resize(skeleton.bones.size());
    std::iota(out->begin(), out->end(), BoneIndex{0});
    std::stable_sort(out->begin(), out->end(), [&skeleton](BoneIndex a, BoneIndex b) {
        return skeleton.bones[static_cast<std::size_t>(a)].deform_layer <
               skeleton.bones[static_cast<std::size_t>(b)].deform_layer;
    });
}

std::string the_bones_this_skeleton_carries(const ModelAsset &asset) {
    TextBuilder names;
    for (const Bone &bone : asset.skeleton.bones) {
        if (!names.value().empty())
            names.literal(", ");
        names.literal(bone.name);
    }
    return names.take();
}

struct NewPose {
    Vec3 anim_translate;
    Quat anim_rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Quat ic_rotate;
    Vec3 append_translate;
    Quat append_rotate;
    Vec3 initial_translate;
    bool has_append = false;
};

}

CrossingsCandidate the_turns_of_one_candidate(const ModelAsset &asset, const TurnGroups &candidates,
                                              std::size_t group) {
    CrossingsCandidate out;
    for (std::size_t at = candidates.begin_of(group); at < candidates.end_of(group); at++) {
        const Turn &turn = candidates.turns[at];
        const BoneIndex bone = asset.skeleton.find(std::string(turn.bone));
        if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size()) {
            out.turns.clear();
            out.refusal = TextBuilder()
                              .literal("candidate ")
                              .integer(static_cast<long long>(group))
                              .literal(" names a bone this model's skeleton does not carry (")
                              .literal(turn.bone)
                              .literal("); the bones it carries are ")
                              .literal(the_bones_this_skeleton_carries(asset))
                              .take();
            return out;
        }
        const Vec3 axis{static_cast<float>(turn.axis_x), static_cast<float>(turn.axis_y),
                        static_cast<float>(turn.axis_z)};
        const float axis_length = length(axis);
        if (!(axis_length > 0.0f)) {
            out.turns.clear();
            out.refusal = TextBuilder()
                              .literal("candidate ")
                              .integer(static_cast<long long>(group))
                              .literal(" turns ")
                              .literal(turn.bone)
                              .literal(" about an axis of no length")
                              .take();
            return out;
        }
        if (!(turn.angle != 0.0))
            continue;
        const Quat rotation = quat_from_axis_angle(axis * (1.0f / axis_length), static_cast<float>(turn.angle));
        //   Two turns of one group on one bone both apply, in the order the group names them: the later one is laid on
        //   the rotation the earlier one already left.
        CrossingsTurn *already = nullptr;
        for (CrossingsTurn &held : out.turns) {
            if (held.bone == bone)
                already = &held;
        }
        if (already != nullptr) {
            already->rotation = quat_normalize(quat_mul(rotation, already->rotation));
            continue;
        }
        out.turns.push_back(CrossingsTurn{bone, rotation});
    }
    return out;
}

std::vector<CrossingsDependency> the_dependencies_of(const DeformSkeleton &skeleton,
                                                     std::span<const WorldWrittenRow> written_back, std::size_t model,
                                                     std::span<const int> hanging_of_bone) {
    const std::size_t count = skeleton.bones.size();
    std::vector<CrossingsDependency> out(count);
    for (std::size_t i = 0; i < count; i++)
        out[i].append = eats_append(skeleton, i);
    for (std::size_t i = 0; i < count; i++) {
        const BoneIk &ik = skeleton.bones[i].ik;
        if (!ik.enabled)
            continue;
        if (ik.target >= 0 && static_cast<std::size_t>(ik.target) < count)
            out[static_cast<std::size_t>(ik.target)].ik_target = true;
        for (const IkJointLimit &limit : ik.joint_limits) {
            if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < count)
                out[static_cast<std::size_t>(limit.bone)].ik_link = true;
        }
    }
    for (const WorldWrittenRow &row : written_back) {
        if (row.model == model && row.bone >= 0 && static_cast<std::size_t>(row.bone) < count)
            out[static_cast<std::size_t>(row.bone)].physics = true;
    }
    for (std::size_t i = 0; i < count && i < hanging_of_bone.size(); i++)
        out[i].hangs = hanging_of_bone[i] >= 0;
    return out;
}

void compose_the_turns(const ModelAsset &asset, const CrossingsPose &settled,
                       const std::vector<CrossingsDependency> &deps, const std::vector<CrossingsTurn> &turns,
                       CrossingsComposition *out) {
    const std::size_t count = asset.skeleton.bones.size();
    out->world.assign(count, Mat4{});
    out->affected.assign(count, 0);
    out->slow.assign(count, 0);
    out->affected_bones = 0;
    out->slow_bones = 0;
    out->append_bones = 0;
    out->ik_bones = 0;
    out->physics_bones = 0;
    out->plain_bones = 0;
    out->append_source_uncomposed = 0;
    out->fast_path = false;
    if (settled.bones.size() != count)
        return;
    std::vector<Quat> turn_of(count);
    std::vector<char> turned(count, 0);
    for (const CrossingsTurn &turn : turns) {
        if (turn.bone < 0 || static_cast<std::size_t>(turn.bone) >= count)
            continue;
        turned[static_cast<std::size_t>(turn.bone)] = 1;
        turn_of[static_cast<std::size_t>(turn.bone)] = turn.rotation;
    }
    std::vector<BoneIndex> parent(count, -1);
    std::vector<std::vector<BoneIndex>> kids(count);
    for (std::size_t i = 0; i < count; i++) {
        const BoneLink link = bone_link(asset.skeleton, static_cast<BoneIndex>(i));
        parent[i] = link.parent;
        if (link.parent >= 0 && static_cast<std::size_t>(link.parent) < count)
            kids[static_cast<std::size_t>(link.parent)].push_back(static_cast<BoneIndex>(i));
    }
    std::vector<int> source_of(count, -1);
    for (std::size_t i = 0; i < count && i < deps.size(); i++) {
        if (!deps[i].append)
            continue;
        const BoneIndex source = asset.skeleton.bones[i].append.parent;
        if (source >= 0 && static_cast<std::size_t>(source) < count)
            source_of[i] = static_cast<int>(source);
    }
    std::vector<BoneIndex> order;
    deform_order_of(asset.skeleton, &order);
    std::vector<BoneIndex> pending;
    auto reach_subtree = [&](BoneIndex start) {
        pending.push_back(start);
        while (!pending.empty()) {
            const BoneIndex bone = pending.back();
            pending.pop_back();
            const std::size_t at = static_cast<std::size_t>(bone);
            if (out->affected[at] != 0)
                continue;
            out->affected[at] = 1;
            out->affected_bones += 1;
            for (const BoneIndex kid : kids[at])
                pending.push_back(kid);
        }
    };
    for (std::size_t i = 0; i < count; i++) {
        if (turned[i] != 0)
            reach_subtree(static_cast<BoneIndex>(i));
    }
    //   A bone that appends a reached bone is reached by the turn as well, and its subtree with it: its local reads the
    //   numbers of a bone the turn moved.
    for (bool grown = true; grown;) {
        grown = false;
        for (const BoneIndex bone : order) {
            const std::size_t at = static_cast<std::size_t>(bone);
            if (out->affected[at] != 0 || source_of[at] < 0 ||
                out->affected[static_cast<std::size_t>(source_of[at])] == 0)
                continue;
            reach_subtree(bone);
            grown = true;
        }
    }
    for (std::size_t i = 0; i < count; i++) {
        if (out->affected[i] == 0)
            continue;
        const CrossingsDependency &dep = i < deps.size() ? deps[i] : CrossingsDependency{};
        if (dep.append)
            out->append_bones += 1;
        if (dep.ik_link || dep.ik_target)
            out->ik_bones += 1;
        if (dep.physics)
            out->physics_bones += 1;
        if (dep.ik_link || dep.ik_target || dep.physics || dep.hangs) {
            out->slow[i] = 1;
            out->slow_bones += 1;
        }
        if (dep.append && (source_of[i] < 0 || out->affected[static_cast<std::size_t>(source_of[i])] == 0))
            out->append_source_uncomposed += 1;
    }
    //   A bone below a slow bone is slow too: its world is its parent's world times its own local, so a parent that came
    //   from an IK solve or from a physics write-back cannot be composed from the settled pose rigidly. A bone that
    //   appends a slow bone is slow for the same reason one level out.
    for (bool grown = true; grown;) {
        grown = false;
        for (const BoneIndex bone : order) {
            const std::size_t at = static_cast<std::size_t>(bone);
            if (out->slow[at] != 0)
                continue;
            const bool below = parent[at] >= 0 && out->slow[static_cast<std::size_t>(parent[at])] != 0;
            const bool appended =
                source_of[at] >= 0 && out->affected[at] != 0 && out->slow[static_cast<std::size_t>(source_of[at])] != 0;
            if (!below && !appended)
                continue;
            out->slow[at] = 1;
            out->slow_bones += 1;
            grown = true;
        }
    }
    out->plain_bones = out->affected_bones - out->slow_bones;
    out->fast_path = out->slow_bones == 0;

    std::vector<NewPose> pose(count);
    for (std::size_t i = 0; i < count; i++) {
        const BonePose &bone = settled.bones[i];
        pose[i].anim_translate = bone.anim_translate;
        pose[i].anim_rotate = bone.anim_rotate;
        pose[i].base_translate = bone.base_translate;
        pose[i].base_rotate = bone.base_rotate;
        pose[i].ic_rotate = bone.ik_rotate;
        pose[i].append_translate = bone.append_translate;
        pose[i].append_rotate = bone.append_rotate;
        pose[i].initial_translate = bone_rest_offset(asset.skeleton, static_cast<BoneIndex>(i));
        pose[i].has_append = i < deps.size() ? deps[i].append : false;
    }
    for (const BoneIndex bone : order) {
        const std::size_t i = static_cast<std::size_t>(bone);
        if (out->affected[i] == 0) {
            out->world[i] = settled.world[i];
            continue;
        }
        if (turned[i] != 0)
            pose[i].anim_rotate = quat_normalize(quat_mul(turn_of[i], pose[i].anim_rotate));
        if (pose[i].has_append) {
            const BoneAppend &append = asset.skeleton.bones[i].append;
            const std::size_t pi = static_cast<std::size_t>(append.parent);
            if (pi >= count) {
                out->world[i] = settled.world[i];
                continue;
            }
            AppendSourcePose source;
            source.anim_translate = pose[pi].anim_translate;
            source.anim_rotate = pose[pi].anim_rotate;
            source.base_translate = pose[pi].base_translate;
            source.base_rotate = pose[pi].base_rotate;
            source.initial_translate = pose[pi].initial_translate;
            source.append_translate = pose[pi].append_translate;
            source.append_rotate = pose[pi].append_rotate;
            source.ik_rotate = pose[pi].ic_rotate;
            source.parent_has_append = pose[pi].has_append;
            source.parent_is_ik_link = pi < deps.size() ? (deps[pi].ik_link || deps[pi].ik_target) : false;
            pose[i].append_translate = append_translate_from(source, append);
            pose[i].append_rotate = append_rotate_from(source, append);
        }
        const Vec3 translate = pose[i].base_translate + pose[i].anim_translate + pose[i].append_translate;
        Quat rotate = quat_mul(pose[i].anim_rotate, pose[i].base_rotate);
        rotate = quat_mul(pose[i].ic_rotate, rotate);
        rotate = quat_mul(rotate, pose[i].append_rotate);
        const Mat4 local = mat4_from_trs(translate, quat_normalize(rotate));
        out->world[i] = parent[i] >= 0 ? mat4_mul(out->world[static_cast<std::size_t>(parent[i])], local) : local;
    }
}

TheCandidatesOfOneFrame::TheCandidatesOfOneFrame(const EditData &edit, const session::View &view, FrameIndex frame,
                                                 std::size_t model, const ModelAsset &asset, const PoseTableRow *row)
    : edit_(&edit), view_(&view), frame_(frame), model_(model), asset_(&asset), row_(row) {}

std::string TheCandidatesOfOneFrame::the_pose_is_not_this_skeleton(std::size_t bones_answered) const {
    const ModelValue *held = edit_->model_at(model_);
    return TextBuilder()
        .literal("the pose this frame answers does not line up with the skeleton of model #")
        .integer(held == nullptr ? 0 : held->model_identity())
        .literal(" (")
        .integer(static_cast<long long>(bones_answered))
        .literal(" bone(s) against ")
        .integer(static_cast<long long>(asset_->skeleton.bones.size()))
        .literal("): a misaligned pose is worse than no answer at all")
        .take();
}

bool TheCandidatesOfOneFrame::settle(const std::vector<ModelEvaluation> &settled_poses, std::string *refusal) {
    if (model_ >= settled_poses.size() || settled_poses[model_].bones.size() != asset_->skeleton.bones.size()) {
        *refusal =
            the_pose_is_not_this_skeleton(model_ < settled_poses.size() ? settled_poses[model_].bones.size() : 0);
        return false;
    }
    const ModelEvaluation &row = settled_poses[model_];
    settled_.bones = row.bones;
    settled_.morph_weights = row.morph_weights;
    settled_.world.clear();
    settled_.anim_rotate.clear();
    settled_.world.reserve(row.bones.size());
    settled_.anim_rotate.reserve(row.bones.size());
    for (const BonePose &bone : row.bones) {
        settled_.world.push_back(bone.world);
        settled_.anim_rotate.push_back(bone.anim_rotate);
    }
    bone_matrix_stream(*asset_, row.bones, &settled_.bone_matrix);
    std::span<const WorldWrittenRow> written_back;
    if (row_ != nullptr)
        written_back = row_->written_back;
    std::span<const int> hanging;
    const SkeletonEvaluator *machine = derived_store().rig.machine.get();
    if (machine != nullptr && machine->external_parent_plan().hangs_anything())
        hanging = machine->external_parent_plan().hanging_of_bone(model_);
    deps_ = the_dependencies_of(asset_->skeleton, written_back, model_, hanging);
    return true;
}

bool TheCandidatesOfOneFrame::pose_through_the_door(const std::vector<CrossingsTurn> &turns, CrossingsPose *out,
                                                    std::string *refusal) {
    const ModelValue *held = edit_->model_at(model_);
    GestureOverride candidate;
    candidate.frame = frame_;
    candidate.model_identity = held == nullptr ? 0 : held->model_identity();
    for (const CrossingsTurn &turn : turns) {
        if (turn.bone < 0 || static_cast<std::size_t>(turn.bone) >= settled_.anim_rotate.size())
            continue;
        GestureOverrideBone entry;
        entry.bone = turn.bone;
        entry.has_rotation = true;
        entry.rotation =
            quat_normalize(quat_mul(turn.rotation, settled_.anim_rotate[static_cast<std::size_t>(turn.bone)]));
        candidate.put(entry);
    }
    const session::View under =
        session::write_candidate(session::write_preview(*view_, session::kPreviewExport), candidate);
    DerivedStore &store = derived_store();
    //   The pose in hand goes first, exactly as the settled read does it: a pose the previous candidate left may already
    //   carry that candidate's write-back, and deriving this one on top of it would fold another candidate's rows into
    //   this answer. Deriving it again from the motion makes every candidate a function of the frame and its own turns
    //   alone, and then the fold lands on it once.
    store.the_pose_no_longer_stands();
    store.pose_at(*edit_, under, frame_);
    if (row_ != nullptr && !row_->written_back.empty())
        write_back_folded_into_the_pose(*edit_, under, frame_, row_->written_back);
    const std::vector<ModelEvaluation> &poses = store.pose_at(*edit_, under, frame_);
    if (model_ >= poses.size() || poses[model_].bones.size() != asset_->skeleton.bones.size()) {
        *refusal = the_pose_is_not_this_skeleton(model_ < poses.size() ? poses[model_].bones.size() : 0);
        return false;
    }
    const ModelEvaluation &posed = poses[model_];
    out->bones = posed.bones;
    out->morph_weights = posed.morph_weights;
    out->world.clear();
    out->anim_rotate.clear();
    out->world.reserve(posed.bones.size());
    out->anim_rotate.reserve(posed.bones.size());
    for (const BonePose &bone : posed.bones) {
        out->world.push_back(bone.world);
        out->anim_rotate.push_back(bone.anim_rotate);
    }
    bone_matrix_stream(*asset_, posed.bones, &out->bone_matrix);
    return true;
}

bool TheCandidatesOfOneFrame::pose_of(const CrossingsGeometry &geometry, const std::vector<CrossingsTurn> &turns,
                                      CrossingsPose *out, std::string *refusal) {
    if (turns.empty()) {
        *out = settled_;
        return true;
    }
    compose_the_turns(*asset_, settled_, deps_, turns, &composition_);
    if (composition_.slow_bones != 0 || composition_.append_source_uncomposed != 0)
        return pose_through_the_door(turns, out, refusal);
    *out = settled_;
    for (std::size_t b = 0; b < composition_.world.size() && b < geometry.bind_inverse.size(); b++) {
        out->world[b] = composition_.world[b];
        out->bone_matrix[b] = mat4_mul(out->world[b], geometry.bind_inverse[b]);
    }
    return true;
}

void prepare_candidate(const CrossingsFixture &fixture, const CrossingsPose &settled, const CrossingsPose &candidate,
                       CrossingsDelta *out) {
    const std::size_t bones = settled.bone_matrix.size();
    out->delta.assign(bones, Mat4{});
    out->moved.assign(bones, 0);
    out->displacement = 0.0f;
    out->changed_bones = 0;
    out->displacement_of_bone.assign(bones, 0.0f);
    for (std::size_t b = 0; b < bones; b++) {
        out->delta[b] = mat4_mul(candidate.bone_matrix[b], mat4_inverse_rigid(settled.bone_matrix[b]));
        if (near_identity(out->delta[b]))
            continue;
        out->moved[b] = 1;
        out->changed_bones += 1;
        if (b >= fixture.has_box.size() || fixture.has_box[b] == 0)
            continue;
        //   How far this bone's own box can have moved: the corners bound it, because the displacement of a rigid
        //   motion over a box is convex and so takes its largest value at a corner.
        const Vec3 &lo = fixture.box_lo[b];
        const Vec3 &hi = fixture.box_hi[b];
        const Vec3 corners[8] = {vec3(lo.x, lo.y, lo.z), vec3(hi.x, lo.y, lo.z), vec3(lo.x, hi.y, lo.z),
                                 vec3(hi.x, hi.y, lo.z), vec3(lo.x, lo.y, hi.z), vec3(hi.x, lo.y, hi.z),
                                 vec3(lo.x, hi.y, hi.z), vec3(hi.x, hi.y, hi.z)};
        float moved_far = 0.0f;
        for (const Vec3 &corner : corners) {
            const Vec3 moved = mat4_transform_point(out->delta[b], corner);
            moved_far = std::max(moved_far, length(moved - corner));
        }
        out->displacement_of_bone[b] = moved_far;
        out->displacement = std::max(out->displacement, moved_far);
    }
}

CrossingsPoseCost the_pose_cost_of(const CrossingsPose &settled, const CrossingsPose &candidate) {
    CrossingsPoseCost cost;
    const std::size_t bones = std::min(settled.world.size(), candidate.world.size());
    double total = 0.0;
    for (std::size_t bone = 0; bone < bones; bone++) {
        const float degrees = turned_degrees(settled.world[bone], candidate.world[bone]);
        if (!(degrees > kTurnedAtLeast))
            continue;
        cost.turned_bones += 1;
        total += degrees;
        if (degrees > cost.max_degrees + kTurnedAlike)
            cost.worst_bone = static_cast<BoneIndex>(bone);
        cost.max_degrees = std::max(cost.max_degrees, degrees);
    }
    if (cost.turned_bones != 0)
        cost.mean_degrees = static_cast<float>(total / static_cast<double>(cost.turned_bones));
    return cost;
}

namespace {

//   One direction of one touched pair: what the candidate reads there now against what this frame read there, kept as
//   one record and folded into the running sums. A direction that reads zero in both is not an answer to anything.
void note_one_direction(CrossingsCandidateReading *out, std::uint32_t from, std::uint32_t to,
                        const CrossingsReading &fresh, const CrossingsReading &before) {
    if (fresh.inside_points == 0 && before.inside_points == 0)
        return;
    out->pairs_touched += 1;
    out->touched_hits += fresh.inside_points;
    out->touched_deepest += fresh.deepest;
    out->delta_hits += static_cast<long long>(fresh.inside_points) - static_cast<long long>(before.inside_points);
    out->delta_depth += fresh.deepest - before.deepest;
    out->pairs.push_back(CrossingsPairRecord{from, to, fresh});
}

}

void measure_candidate(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                       float reach, float min_depth, CrossingsCandidateReading *out) {
    const std::size_t bones = geometry.bones();
    out->pairs.clear();
    out->pairs_touched = 0;
    out->touched_hits = 0;
    out->touched_deepest = 0.0f;
    out->delta_hits = 0;
    out->delta_depth = 0.0f;
    if (candidate.changed_bones == 0)
        return;
    forget_the_moved_point_boxes(&fixture, candidate);
    const float reach_squared = reach * reach;
    std::vector<Vec3> moved_lo(bones), moved_hi(bones);
    for (std::size_t b = 0; b < bones; b++) {
        if (candidate.moved[b] == 0 || fixture.has_box[b] == 0)
            continue;
        transform_box(candidate.delta[b], fixture.box_lo[b], fixture.box_hi[b], &moved_lo[b], &moved_hi[b]);
    }
    for (std::size_t b = 0; b < bones; b++) {
        if (candidate.moved[b] == 0 || fixture.has_box[b] == 0)
            continue;
        //   How far a pair can be closed: the two boxes have moved by at most these, so a pair the settled frame found
        //   farther apart than the reach plus both moves cannot be within the reach now.
        const float near_enough = reach + candidate.displacement_of_bone[b];
        const float loose_squared = (near_enough + candidate.displacement) * (near_enough + candidate.displacement);
        for (std::uint32_t at = fixture.prune_start[b]; at < fixture.prune_start[b + 1]; at++) {
            const CrossingsPruneEntry &row = fixture.prune[at];
            if (row.squared_distance > loose_squared)
                break;
            const std::size_t s = row.partner;
            if (candidate.moved[s] != 0 && s < b)
                continue;
            const bool s_moved = candidate.moved[s] != 0;
            const float bound = near_enough + (s_moved ? candidate.displacement_of_bone[s] : 0.0f);
            if (row.squared_distance > bound * bound)
                continue;
            Vec3 lo = moved_lo[b], hi = moved_hi[b];
            bool stands_where_the_frame_left_it = false;
            if (s_moved) {
                const Mat4 relative = mat4_mul(mat4_inverse_rigid(candidate.delta[s]), candidate.delta[b]);
                if (near_identity(relative, kUnmovedEpsilon)) {
                    stands_where_the_frame_left_it = true;
                    lo = fixture.box_lo[b];
                    hi = fixture.box_hi[b];
                } else {
                    transform_box(relative, fixture.box_lo[b], fixture.box_hi[b], &lo, &hi);
                }
            }
            const bool within_the_reach =
                squared_distance_between_boxes(lo, hi, fixture.box_lo[s], fixture.box_hi[s]) <= reach_squared;
            const CrossingsReading before_forward =
                settled_reading_of(fixture, geometry, static_cast<std::uint32_t>(b), static_cast<std::uint32_t>(s));
            const CrossingsReading before_backward =
                settled_reading_of(fixture, geometry, static_cast<std::uint32_t>(s), static_cast<std::uint32_t>(b));
            CrossingsReading fresh_forward;
            CrossingsReading fresh_backward;
            if (within_the_reach) {
                if (stands_where_the_frame_left_it) {
                    fresh_forward = before_forward;
                    fresh_backward = before_backward;
                } else {
                    read_pair(fixture, geometry, candidate, static_cast<int>(b), static_cast<int>(s), reach, min_depth,
                              nullptr, &fresh_forward, &fresh_backward);
                }
            }
            note_one_direction(out, static_cast<std::uint32_t>(b), static_cast<std::uint32_t>(s), fresh_forward,
                               before_forward);
            note_one_direction(out, static_cast<std::uint32_t>(s), static_cast<std::uint32_t>(b), fresh_backward,
                               before_backward);
        }
    }
}

}
}
