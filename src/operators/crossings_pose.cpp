#include "operators/crossings_pose.h"

#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "eval/skinning.h"
#include "operators/derived_store.h"
#include "operators/world.h"
#include "session/view_write.h"

namespace mmdm {
namespace operators {

namespace {

std::string the_bones_this_skeleton_carries(const ModelAsset &asset) {
    TextBuilder names;
    for (const Bone &bone : asset.skeleton.bones) {
        if (!names.value().empty())
            names.literal(", ");
        names.literal(bone.name);
    }
    return names.take();
}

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
        //   Two turns of one group on one bone both apply, in the order the group names them: the later one is laid on the
        //   rotation the earlier one already left, which is what a bone carrying two increments does in one pose.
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

TheCandidatePoses::TheCandidatePoses(const EditData &edit, const session::View &view, FrameIndex frame,
                                     std::size_t model, const ModelAsset &asset, const PoseTableRow *row)
    : edit_(&edit), view_(&view), frame_(frame), model_(model), asset_(&asset), row_(row) {
    read_the_weights();
}

void TheCandidatePoses::read_the_weights() {
    const std::size_t bones = asset_->skeleton.bones.size();
    weighted_start_.assign(bones + 1, 0);
    for (const Vertex &vertex : asset_->vertices) {
        for (int at = 0; at < vertex.num_bone_weights && at < kMaxVertexBoneWeights; at++) {
            const VertexBoneWeight &weight = vertex.bone_weights[at];
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bones || !(weight.weight > 0.0f))
                continue;
            weighted_start_[static_cast<std::size_t>(weight.bone) + 1] += 1;
        }
    }
    for (std::size_t bone = 0; bone < bones; bone++)
        weighted_start_[bone + 1] += weighted_start_[bone];
    weighted_.assign(weighted_start_[bones], 0);
    std::vector<std::uint32_t> cursor(weighted_start_.begin(), weighted_start_.begin() + bones);
    for (std::size_t point = 0; point < asset_->vertices.size(); point++) {
        const Vertex &vertex = asset_->vertices[point];
        for (int index = 0; index < vertex.num_bone_weights && index < kMaxVertexBoneWeights; index++) {
            const VertexBoneWeight &weight = vertex.bone_weights[index];
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bones || !(weight.weight > 0.0f))
                continue;
            weighted_[cursor[static_cast<std::size_t>(weight.bone)]++] = static_cast<std::uint32_t>(point);
        }
    }
    moved_round_of_point_.assign(asset_->vertices.size(), 0);
}

void TheCandidatePoses::prepare(const CrossingsMesh &mesh, const std::vector<CrossingsTurn> &turns, double reach) {
    turns_ = turns;
    composed_turns_.clear();
    composed_turns_.reserve(turns_.size());
    for (const CrossingsTurn &turn : turns_)
        composed_turns_.push_back(ComposedTurn{turn.bone, turn.rotation});
    //   The reach narrows nothing here: a turn moves the whole subtree under the bone it names, so the points a candidate
    //   can move are the ones its closure names, and what the reach leaves out it leaves out after the skin.
    (void)reach;
    point_start_.assign(mesh.bones() + 1, 0);
    points_.clear();
    points_.reserve(mesh.vertices.size());
    for (std::size_t bone = 0; bone < mesh.bones(); bone++) {
        const std::span<const std::uint32_t> run = mesh.vertices_of(bone);
        points_.insert(points_.end(), run.begin(), run.end());
        point_start_[bone + 1] = static_cast<std::uint32_t>(points_.size());
    }
}

std::span<const std::uint32_t> TheCandidatePoses::points_of(std::size_t bone) const {
    if (bone + 1 >= point_start_.size())
        return {};
    return std::span<const std::uint32_t>(points_.data() + point_start_[bone],
                                          point_start_[bone + 1] - point_start_[bone]);
}

std::string TheCandidatePoses::the_pose_is_not_this_skeleton(std::size_t bones_answered) const {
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

//   The frame's own pose and the three reverse dependencies read off this skeleton and this frame's write-back. Both are
//   properties of the call and not of a candidate, so a call about twenty candidates reads them once.
bool TheCandidatePoses::settle_the_frame(std::string *refusal) {
    if (settled_)
        return true;
    const SettledFramePose settled = the_settled_pose_of_a_frame(*edit_, *view_, frame_);
    if (settled.poses == nullptr) {
        *refusal = settled.refusal;
        return false;
    }
    if (model_ >= settled.poses->size() || settled.poses->at(model_).bones.size() != asset_->skeleton.bones.size()) {
        *refusal =
            the_pose_is_not_this_skeleton(model_ < settled.poses->size() ? settled.poses->at(model_).bones.size() : 0);
        return false;
    }
    const ModelEvaluation &row = settled.poses->at(model_);
    settled_bones_ = row.bones;
    settled_morph_weights_ = row.morph_weights;
    std::span<const WorldWrittenRow> written_back;
    if (row_ != nullptr)
        written_back = row_->written_back;
    std::span<const int> hanging;
    const SkeletonEvaluator *machine = derived_store().rig.machine.get();
    if (machine != nullptr && machine->external_parent_plan().hangs_anything())
        hanging = machine->external_parent_plan().hanging_of_bone(model_);
    reverse_ = the_reverse_dependencies_of(asset_->skeleton, written_back, model_, hanging);
    settled_ = true;
    return true;
}

bool TheCandidatePoses::pose_through_the_door(std::string *refusal) {
    const ModelValue *held = edit_->model_at(model_);
    GestureOverride candidate;
    candidate.frame = frame_;
    candidate.model_identity = held == nullptr ? 0 : held->model_identity();
    for (const CrossingsTurn &turn : turns_)
        candidate.put(GestureOverrideBone{turn.bone, false, Vec3{}, true, turn.rotation});
    //   The rule the table's rows were walked under, with this candidate laid on it: the caller's own drag is not part of
    //   this call, and the export preview is the one the rows belong to.
    const session::View under =
        session::write_candidate(session::write_preview(*view_, session::kPreviewExport), candidate);
    DerivedStore &store = derived_store();
    store.the_pose_no_longer_stands();
    const std::vector<ModelEvaluation> &posed = store.pose_at(*edit_, under, frame_);
    if (model_ >= posed.size() || posed[model_].bones.size() != asset_->skeleton.bones.size()) {
        *refusal = the_pose_is_not_this_skeleton(model_ < posed.size() ? posed[model_].bones.size() : 0);
        return false;
    }
    if (row_ != nullptr && !row_->written_back.empty())
        write_back_folded_into_the_pose(*edit_, under, frame_, row_->written_back);
    const ModelEvaluation &settled = store.pose_at(*edit_, under, frame_)[model_];
    bone_matrix_stream(*asset_, settled.bones, &worlds_);
    if (positions_.size() != asset_->vertices.size())
        positions_.resize(asset_->vertices.size());
    if (normals_.size() != asset_->vertices.size())
        normals_.resize(asset_->vertices.size());
    skin_vertices(*asset_, worlds_, settled.morph_weights, positions_, &normals_, &scratch_, &points_);
    the_skin_stands_as_the_frame_left_it_ = false;
    return true;
}

//   The same points the frame's own pose skins: the ones the mesh files under a bone, which is what every later skin of
//   this call starts from. A point no bone carries is left where it stands, as the frame leaves it.
bool TheCandidatePoses::lay_the_frame_skin(std::string *refusal) {
    if (frame_skin_laid_)
        return true;
    if (!settle_the_frame(refusal))
        return false;
    bone_matrix_stream(*asset_, settled_bones_, &worlds_);
    if (positions_.size() != asset_->vertices.size())
        positions_.resize(asset_->vertices.size());
    if (normals_.size() != asset_->vertices.size())
        normals_.resize(asset_->vertices.size());
    skin_vertices(*asset_, worlds_, settled_morph_weights_, positions_, &normals_, &scratch_, &points_);
    frame_positions_ = positions_;
    frame_normals_ = normals_;
    frame_skin_laid_ = true;
    the_skin_stands_as_the_frame_left_it_ = true;
    return true;
}

void TheCandidatePoses::collect_the_moved_points() {
    moved_points_.clear();
    moved_round_ += 1;
    for (std::size_t bone = 0; bone < composed_.moved.size() && bone + 1 < weighted_start_.size(); bone++) {
        if (composed_.moved[bone] == 0)
            continue;
        for (std::uint32_t at = weighted_start_[bone]; at < weighted_start_[bone + 1]; at++) {
            const std::uint32_t point = weighted_[at];
            if (moved_round_of_point_[point] == moved_round_)
                continue;
            moved_round_of_point_[point] = moved_round_;
            moved_points_.push_back(point);
        }
    }
}

bool TheCandidatePoses::skin(std::string *refusal) {
    if (!lay_the_frame_skin(refusal))
        return false;
    compose_the_candidate_pose(asset_->skeleton, settled_bones_, composed_turns_, reverse_, &composed_);
    if (composed_.from_the_door != 0)
        return pose_through_the_door(refusal);
    composed_bones_ = settled_bones_;
    for (std::size_t bone = 0; bone < composed_bones_.size() && bone < composed_.world.size(); bone++)
        composed_bones_[bone].world = composed_.world[bone];
    bone_matrix_stream(*asset_, composed_bones_, &worlds_);
    if (!the_skin_stands_as_the_frame_left_it_) {
        positions_ = frame_positions_;
        normals_ = frame_normals_;
        the_skin_stands_as_the_frame_left_it_ = true;
    }
    collect_the_moved_points();
    if (moved_points_.empty())
        return true;
    skin_vertices(*asset_, worlds_, settled_morph_weights_, positions_, &normals_, &scratch_, &moved_points_);
    the_skin_stands_as_the_frame_left_it_ = false;
    return true;
}

}
}
