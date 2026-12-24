module;

#include <cstring>
#include <cstdint>
#include <string>
#include <cstddef>
#include <vector>
#include "core/evaluation_model_sources.h"
#include <memory>
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/gesture_override.h"
#include <utility>
#include "core/physics_stepper.h"
#include "core/pose_set.h"

module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {

void bone_matrix_stream(const ModelAsset &asset, const std::vector<BonePose> &bones, std::vector<Mat4> *out) {
    std::vector<Vec3> bind_origins;
    bind_origins.reserve(asset.skeleton.bones.size());
    for (const Bone &bone : asset.skeleton.bones)
        bind_origins.push_back(bone.origin);
    const std::vector<Mat4> bind_worlds = bind_world_matrices(bind_origins);
    out->resize(bones.size() + 1);
    for (std::size_t i = 0; i < bones.size(); i++)
        (*out)[i] =
            i < bind_worlds.size() ? mat4_mul(bones[i].world, mat4_inverse_rigid(bind_worlds[i])) : bones[i].world;
    (*out)[bones.size()] = Mat4();
}

SkeletonEvaluator::KeptSkin &SkeletonEvaluator::kept_skin_of(std::size_t model_index) {
    if (model_index >= kept_skin_.size())
        kept_skin_.resize(model_index + 1);
    return kept_skin_[model_index];
}

SkeletonEvaluator::SkinnedModel SkeletonEvaluator::skin_of(std::size_t model_index, const ModelEvaluation &row,
                                                           const ModelAsset &asset) {
    ModelEvaluation &out = results_[model_index];
    const Skeleton &skeleton = asset.skeleton;
    const bool have_bind =
        model_index < bind_worlds_.size() && bind_worlds_[model_index].size() == skeleton.bones.size();
    //   绑定的那一份世界矩阵随骨表来（它只由 rest 位置决定），所以它跟着 bind_origins_ 一起留；
    //   走到这里还没有绑定（没人求值过）时才现算一次。
    std::vector<Mat4> fresh_bind_worlds;
    const std::vector<Mat4> *bind_worlds = nullptr;
    if (have_bind) {
        bind_worlds = &bind_worlds_[model_index];
    } else {
        std::vector<Vec3> bind_origins;
        bind_origins.reserve(skeleton.bones.size());
        for (const Bone &bone : skeleton.bones)
            bind_origins.push_back(bone.origin);
        fresh_bind_worlds = bind_world_matrices(bind_origins);
        bind_worlds = &fresh_bind_worlds;
    }
    if (skin_scratch_.size() <= model_index)
        skin_scratch_.resize(model_index + 1);
    SkinScratch &scratch = skin_scratch_[model_index];
    scratch.grown = 0;
    //   最后那一行是单位矩阵：蒙皮公式对越界的骨下标读的是骨数之后的那一行。
    const std::size_t rows = row.bones.size() + 1;
    grow_to(scratch.worlds, rows, &scratch.grown);
    scratch.worlds.resize(rows);
    for (std::size_t i = 0; i < row.bones.size(); i++) {
        scratch.worlds[i] = i < bind_worlds->size()
                                ? mat4_mul(row.bones[i].world, mat4_inverse_rigid((*bind_worlds)[i]))
                                : row.bones[i].world;
    }
    scratch.worlds[row.bones.size()] = Mat4();
    KeptSkin &kept = kept_skin_of(model_index);
    const bool kept_one_is_this_pose =
        kept.held && kept.asset == &asset && kept.asset_vertices == asset.vertices.size() &&
        kept.asset_morphs == asset.morphs.size() && kept.vertices == out.skinned_positions.size() &&
        kept.vertices == out.skinned_normals.size() && kept.morph_weights == row.morph_weights &&
        kept.bones.size() == scratch.worlds.size() &&
        std::memcmp(kept.bones.data(), scratch.worlds.data(), scratch.worlds.size() * sizeof(Mat4)) == 0;
    if (kept_one_is_this_pose)
        return SkinnedModel{&out.skinned_positions, &out.skinned_normals};
    kept.bones.swap(scratch.worlds);
    kept.morph_weights = row.morph_weights;
    kept.asset = &asset;
    kept.asset_vertices = asset.vertices.size();
    kept.asset_morphs = asset.morphs.size();
    skin_vertices(the_skin_mesh_of(asset, &scratch), kept.bones, kept.morph_weights, out.skinned_positions,
                  out.skinned_normals);
    ModelUsage &usage = usage_of(model_index);
    usage.skins++;
    usage.skinned_vertices += static_cast<long long>(asset.vertices.size());
    usage.skin_containers += scratch.grown;
    kept.serial = usage.skins;
    kept.vertices = asset.vertices.size();
    kept.held = true;
    return SkinnedModel{&out.skinned_positions, &out.skinned_normals};
}

void SkeletonEvaluator::skin(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                             std::size_t model_index) {
    (void)poses;
    if (model_index >= models.size() || model_index >= results_.size())
        return;
    skin_of(model_index, results_[model_index], *models[model_index].asset);
}

}
