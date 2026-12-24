#pragma once

import mmdm.types;
import mmdm.math;
#include "core/gesture_override.h"
#include "core/pose_set.h"
#include "eval/binding_chain.h"
#include "eval/skeleton_evaluator.h"

#include <vector>

namespace mmdm {

//   Whether two poses carry the same numbers in the shape a pose channel holds them: a write-back's sample remembers the
//   pose it was taken from, and the same bytes are the same pose.
bool the_same_pose(const Vec3 &position, const Vec4 &rotation, const Vec3 &other_position, const Vec4 &other_rotation);

//   The world one bone of a pose table stands in, or the identity when that pose table carries no such bone.
Mat4 a_world_in_the_pose(const std::vector<ModelEvaluation> &published, const BindingBone &on);

//   The halves of a candidate pose the FK pass reads: its bone and its morph entries. A controller entry is read by the
//   half that runs after the evaluation, so it never makes this pass run again.
bool gesture_reaches_fk_pass(const GestureOverride &gesture, int model_identity);

//   Whether this beat's physics wrote this model back at all: the pose channel carries a driven sample for the bones the
//   bodies of this model moved.
bool a_bone_of_this_model_was_written_back(const PoseChannel &channel);

}
