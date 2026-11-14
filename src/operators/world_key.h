#pragma once

#include "session/edit_data.h"
#include "core/merkle.h"
#include "physics/physics_bone_set.h"

#include <cstdint>

namespace mmdm {
namespace values {

//   The two keys a world is addressed by: the digest of its physics inputs (the profile, the frame rate, the
//   substeps, the gravity, the solver, the damping, the pre-roll steps, each model's static identity, and the frame
//   the run is seeded at -- a run seeded elsewhere is another world) and the evaluation projected on the physical
//   bone set. Both are values: comparing them needs no position and no record of what was written when.
struct WorldKey {
    std::uint64_t inputs = 0;
    Identity evaluation;

    bool operator==(const WorldKey &other) const { return inputs == other.inputs && evaluation == other.evaluation; }
    bool operator!=(const WorldKey &other) const { return !(*this == other); }
};

//   The evaluation the world reads, projected on the physical bone set: the identities of the track leaves that set
//   names, one model at a time, plus the constraint graph leaf of each model that carries one. A key on a bone the
//   world cannot reach moves not one byte of it.
Identity the_evaluation_the_world_reads(const EditData &edit, const PhysicsBoneSet &set);

}
}
