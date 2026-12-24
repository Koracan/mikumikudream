module;

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/evaluation_model_sources.h"
#include <memory>
#include "core/gesture_override.h"
#include "core/pose_set.h"
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include <utility>
#include "core/physics_stepper.h"

module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {

bool the_same_pose(const Vec3 &position, const Vec4 &rotation, const Vec3 &other_position, const Vec4 &other_rotation) {
    return position.x == other_position.x && position.y == other_position.y && position.z == other_position.z &&
           rotation.x == other_rotation.x && rotation.y == other_rotation.y && rotation.z == other_rotation.z &&
           rotation.w == other_rotation.w;
}

Mat4 a_world_in_the_pose(const std::vector<ModelEvaluation> &published, const BindingBone &on) {
    if (on.target_model >= published.size() || on.target_bone < 0)
        return Mat4{};
    const std::vector<BonePose> &bones = published[on.target_model].bones;
    if (static_cast<std::size_t>(on.target_bone) >= bones.size())
        return Mat4{};
    return bones[static_cast<std::size_t>(on.target_bone)].world;
}

bool gesture_reaches_fk_pass(const GestureOverride &gesture, int model_identity) {
    if (!gesture.belongs_to(model_identity))
        return false;
    if (gesture.curve.holds() && !gesture.curve.on_camera)
        return true;
    for (const GestureOverrideBone &entry : gesture.bones) {
        if (entry.holds())
            return true;
    }
    for (const GestureOverrideMorph &entry : gesture.morphs) {
        if (entry.holds())
            return true;
    }
    return false;
}

bool a_bone_of_this_model_was_written_back(const PoseChannel &channel) {
    for (const BonePoseSample &sample : channel.bones) {
        if (sample.physics_driven)
            return true;
    }
    return false;
}

}
