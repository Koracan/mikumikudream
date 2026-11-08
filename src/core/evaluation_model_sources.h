#pragma once

#include "core/scene.h"

#include <vector>

namespace mmdm {

//   One model as an evaluation call reads it, aligned with the model index: the shared asset the skeleton, the
//   morphs and the vertices come from, the motion value that call samples, and the static transform it places the
//   model by. A caller builds this table per call out of what it owns and keeps none of it; nothing here is a
//   copy of a key table or of a pose.
struct EvaluationModelSource {
    const ModelAsset *asset = nullptr;
    const MotionValue *motion = nullptr;
    InstanceTransform transform;
};

inline std::vector<EvaluationModelSource> evaluation_model_sources_of(const Scene &scene) {
    std::vector<EvaluationModelSource> models;
    models.reserve(scene.models.size());
    for (const ModelInstance &model : scene.models) {
        EvaluationModelSource row;
        row.asset = model.asset.get();
        row.motion = &model.motion;
        row.transform = model.transform;
        models.push_back(row);
    }
    return models;
}

}
