#include "operators/crossings_pose.h"

#include "core/gesture_override.h"
#include "core/text_builder.h"
#include "eval/skeleton_evaluator.h"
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
    : edit_(&edit), view_(&view), frame_(frame), model_(model), asset_(&asset), row_(row) {}

void TheCandidatePoses::prepare(const CrossingsMesh &mesh, const std::vector<CrossingsTurn> &turns, double reach) {
    turns_ = turns;
    //   The reach is what narrows this set once a candidate is read off the bones it turns alone; a judgement over the
    //   whole model has no smaller set that is still exact.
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

bool TheCandidatePoses::skin(std::string *refusal) {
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
    const std::size_t bones = asset_->skeleton.bones.size();
    if (model_ >= posed.size() || posed[model_].bones.size() != bones) {
        *refusal = TextBuilder()
                       .literal("the pose this frame answers does not line up with the skeleton of model #")
                       .integer(held == nullptr ? 0 : held->model_identity())
                       .literal(" (")
                       .integer(static_cast<long long>(model_ < posed.size() ? posed[model_].bones.size() : 0))
                       .literal(" bone(s) against ")
                       .integer(static_cast<long long>(bones))
                       .literal("): a misaligned pose is worse than no answer at all")
                       .take();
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
    return true;
}

}
}
