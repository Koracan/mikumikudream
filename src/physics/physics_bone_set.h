#pragma once

#include "core/merkle.h"
#include "core/physics_stepper.h"

#include <string>
#include <vector>

namespace mmdm {

//   What a model's constraint graph reads and writes: the bones a solve writes into (the chain), the bones whose keys
//   it reads (the end, the goal, the pole) and the controllers that drive those constraints. The physics layer defines
//   the shape of the projection, so the graph arrives as names, not as a graph.
struct PhysicsGraphSource {
    std::vector<std::string> writes;
    std::vector<std::string> reads;
    std::vector<std::string> controllers;
};

//   The physical bone set of a scene, one row per model, each row sorted and deduplicated: the bones whose pose the
//   world's read can reach, the morphs that move one of them, and the controllers that drive one of them. A bone the
//   world cannot reach carries no key that can change what the world computed.
struct PhysicsBoneSet {
    std::vector<std::vector<std::string>> bones;
    std::vector<std::vector<std::string>> morphs;
    std::vector<std::vector<std::string>> controllers;
};

//   The leaves the set is a function of: each asset's physics facts and each model's constraint graph. The set is
//   computed when a reader asks for it and remembered against this identity; a write never computes it.
Identity the_physics_bone_set_key(const std::vector<PhysicsModelSource> &models, const std::vector<Identity> &graphs);

PhysicsBoneSet physics_bone_set_of(const std::vector<PhysicsModelSource> &models,
                                   const std::vector<PhysicsGraphSource> &graphs);

}
