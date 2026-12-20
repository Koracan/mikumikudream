#pragma once

#include "session/edit_data.h"
#include "core/merkle.h"
#include "physics/physics_bone_set.h"
#include "core/evaluation_model_sources.h"
#include "core/gesture_override.h"
#include "core/physics_profile.h"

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

//   The canonical content identity of the parts of an asset that evaluation and physics read: skeleton bones,
//   rigid bodies, joints, morphs that move bones or material values, and the base material colours.
Identity physics_asset_content_identity(const ModelAsset &asset);

//   The identity of everything fixed for a world run: the physics switch, the profile numbers the solver reads,
//   the effective frame rate, substep count and gravity, the seed frame, the effective pre-roll settings and curve,
//   and each model's identity, order and asset content. Motion values and candidates are not part of it.
Identity physics_configuration_identity(const PhysicsProfile &profile, int substeps, bool physics_enabled,
                                        const Vec3 &gravity, FrameIndex seed_frame,
                                        const PhysicsPrerollSettings &preroll,
                                        const std::vector<EvaluationModelSource> &models);

//   The identity of the inputs evaluation and physics actually consume at one frame, sampled rather than taken from
//   track identities: effective bone pose samples after interpolation and candidate overrides, every sampled morph
//   weight after candidate overrides, IK switch states, effective controller samples, and the external-parent bindings
//   bound at this frame. A key outside the spans this frame samples moves not one byte of it.
Identity physics_frame_input_identity(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                      const GestureOverride &candidate);

//   One step of the causal input prefix chain: the identity of every input from the configuration through this frame.
//   The first step extends the configuration identity at the seed frame; each later step extends the previous frame.
Identity physics_prefix_extend(const Identity &prefix_before, FrameIndex frame, const Identity &frame_input);

}
}
