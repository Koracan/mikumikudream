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

SkeletonEvaluator::MotionIdentity SkeletonEvaluator::MotionIdentity::of(const EvaluationModelSource &source) {
    MotionIdentity identity;
    identity.asset = source.asset;
    identity.held = source.motion;
    identity.motion = source.motion->identity();
    return identity;
}

bool SkeletonEvaluator::MotionIdentity::holds(const EvaluationModelSource &source) const {
    return asset == source.asset && held == source.motion && motion == source.motion->identity();
}

SkeletonEvaluator::SamplerCache::SamplerCache(const EvaluationModelSource &source)
    : sampler(*source.asset, *source.motion), identity(MotionIdentity::of(source)) {}

bool SkeletonEvaluator::samplers_hold(const std::vector<EvaluationModelSource> &models) const {
    if (samplers_.size() < models.size())
        return false;
    for (std::size_t i = 0; i < models.size(); i++) {
        if (samplers_[i] == nullptr || !samplers_[i]->matches(models[i]))
            return false;
    }
    return true;
}

}
