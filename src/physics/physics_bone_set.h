#pragma once

#include "core/merkle.h"
#include "core/physics_stepper.h"

#include <cstddef>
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
//   world's read can reach - the ones its bodies and its chains read, and the ones a node of another model hangs on,
//   wherever that chain of edges leads - the morphs that move one of them, and the controllers that drive one of them. A
//   bone the world cannot reach carries no key that can change what the world computed.
struct PhysicsBoneSet {
    std::vector<std::vector<std::string>> bones;
    std::vector<std::vector<std::string>> morphs;
    std::vector<std::vector<std::string>> controllers;

    //   Whether the world's read reaches one node of one model: a bone whose pose it reads, or a controller one of that
    //   model's chains names. A node it reaches answers with keys and records that move what the world computed.
    bool reaches(std::size_t model, const std::string &node) const;
};

//   The set, read off a table of models and of their graphs. The numbers are what each row answers by in the action -
//   the number a binding record names a model with - because an edge is read by number and never by position.
PhysicsBoneSet physics_bone_set_of(const std::vector<PhysicsModelSource> &models,
                                   const std::vector<PhysicsGraphSource> &graphs,
                                   const std::vector<int> &model_numbers);

}
