module;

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

import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {
namespace {

long long sum_of(const std::vector<SkeletonEvaluator::ModelUsage> &rows,
                 long long SkeletonEvaluator::ModelUsage::*field) {
    long long total = 0;
    for (const SkeletonEvaluator::ModelUsage &row : rows)
        total += row.*field;
    return total;
}

}

SkeletonEvaluator::ModelUsage &SkeletonEvaluator::usage_of(std::size_t model_index) {
    if (model_index >= model_usage_.size())
        model_usage_.resize(model_index + 1);
    return model_usage_[model_index];
}

long long SkeletonEvaluator::runtime_builds() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.runtime_builds;
    return total;
}

long long SkeletonEvaluator::sampler_builds() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.sampler_builds;
    return total;
}

void SkeletonEvaluator::note_pose_half_wrote(std::size_t model_index) {
    if (model_index >= results_.size())
        return;
    ModelEvaluation &row = results_[model_index];
    row.skinned_positions.clear();
    row.skinned_normals.clear();
    row.pose_serial += 1;
}

long long SkeletonEvaluator::pose_serial() const {
    long long total = 0;
    for (const ModelEvaluation &result : results_)
        total += result.pose_serial;
    return total;
}

long long SkeletonEvaluator::skins() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skins;
    return total;
}

long long SkeletonEvaluator::skinned_vertices() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skinned_vertices;
    return total;
}

long long SkeletonEvaluator::skin_containers() const {
    long long total = 0;
    for (const ModelUsage &usage : model_usage_)
        total += usage.skin_containers;
    return total;
}

long long SkeletonEvaluator::fk_passes() const { return sum_of(model_usage_, &ModelUsage::fk_passes); }

long long SkeletonEvaluator::world_matrix_updates() const {
    return sum_of(model_usage_, &ModelUsage::world_matrix_updates);
}

long long SkeletonEvaluator::after_physics_world_matrix_updates() const {
    return sum_of(model_usage_, &ModelUsage::after_physics_world_matrix_updates);
}

}
