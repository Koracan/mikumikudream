#pragma once

#include "core/physics_stepper.h"
#include "core/scene.h"

#include <vector>

namespace mmdm {

//   The table one physics call reads, taken from the scene it stands for: one row per model index, holding the two
//   pointers and the one copied value and nothing else. Reading it is what a call does; no stepper keeps it.
inline std::vector<PhysicsModelSource> physics_model_sources_of(const Scene &scene) {
    std::vector<PhysicsModelSource> models;
    models.reserve(scene.models.size());
    for (const ModelInstance &model : scene.models) {
        PhysicsModelSource row;
        row.asset = model.asset.get();
        row.motion = &model.motion;
        row.transform = model.transform;
        models.push_back(row);
    }
    return models;
}

}
