#pragma once

#include "session/edit_data.h"
#include "core/merkle.h"
#include "physics/physics_bone_set.h"
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"

#include <cstdint>
#include <vector>

namespace mmdm {
namespace values {

//   The two keys a world is addressed by: the digest of its physics inputs (the profile, the frame rate, the
//   substeps, the gravity, the solver, the damping, the pre-roll steps and curve, each model's static identity, and
//   the frame the run is seeded at -- a run seeded elsewhere is another world) and the evaluation projected on the
//   physical bone set. Both are values: comparing them needs no position and no record of what was written when.
struct WorldKey {
    std::uint64_t inputs = 0;
    Identity evaluation;

    bool operator==(const WorldKey &other) const { return inputs == other.inputs && evaluation == other.evaluation; }
    bool operator!=(const WorldKey &other) const { return !(*this == other); }
};

//   The evaluation the world reads, projected on the physical bone set: the identities of the track leaves that set
//   names, one model at a time. A key on a bone the world cannot reach moves not one byte of it.
Identity evaluation_world_reads(const EditData &edit, const PhysicsBoneSet &set);

//   The canonical content identity of an asset's physical static data: the skeleton bones that place rest poses and
//   resolve the master bone, the rigid bodies and the joints. Poses of every non-static bone come from the evaluated
//   pose channel and are keyed per frame instead.
Identity physics_asset_content_identity(const ModelAsset &asset);

//   The identity of everything fixed for a world run: the physics switch, the profile numbers the solver reads,
//   the effective frame rate, substep count and gravity, the seed frame, the effective pre-roll settings and curve,
//   and each model's identity, order and asset content. Motion values and candidates are not part of it.
Identity physics_configuration_identity(const PhysicsProfile &profile, int substeps, bool physics_enabled,
                                        const Vec3 &gravity, FrameIndex seed_frame,
                                        const PhysicsPrerollSettings &preroll,
                                        const std::vector<EvaluationModelSource> &models);

//   The identity of the pre-physics pose inputs the world consumes on one frame: the transform of every rigid body's
//   host bone, always its position and rotation, for every model whose pose row is aligned to its skeleton. The master
//   bone is added when include_master is set, which is the seed frame of a pre-roll that reads its stance.
Identity physics_frame_input_identity(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                                      FrameIndex frame, bool include_master);

//   One step of the causal input prefix chain: the identity of every input from the configuration through this frame.
//   The first step extends the configuration identity at the seed frame; each later step extends the previous frame.
Identity physics_prefix_extend(const Identity &prefix_before, FrameIndex frame, const Identity &frame_input);

}
}
