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

import mmdm.types;
import mmdm.math;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {

Quat key_space_rotation(const Quat &local, const Quat &append, const Quat &base) {
    return quat_normalize(quat_mul(local, quat_mul(quat_conjugate(append), quat_conjugate(base))));
}

Vec3 key_space_translate(const Vec3 &local, const Vec3 &base_translate, const Vec3 &append_translate) {
    return local - base_translate - append_translate;
}

Vec3 key_space_translate(const BonePose &pose) { return pose.anim_translate; }

Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }

}
