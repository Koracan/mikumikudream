module;

#include <cstddef>
#include <vector>
#include <cstdint>
#include <string>
#include "core/evaluation_model_sources.h"
#include <memory>
#include "core/gesture_override.h"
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
#include "core/pose_set.h"

module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.text;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {
namespace {

//  求解器读的初值与它交回来的姿态都是"每根骨一个世界变换"：与求值器交出来的那份姿态同形。
std::vector<IkBoneTransform> draft_of(const ModelEvaluation &pose) {
    std::vector<IkBoneTransform> draft;
    draft.reserve(pose.bones.size());
    for (const BonePose &bone : pose.bones)
        draft.push_back(
            IkBoneTransform{Vec3{bone.world.m[3], bone.world.m[7], bone.world.m[11]}, quat_from_mat4(bone.world)});
    return draft;
}

}

Quat ik_value_of_turn(const Quat &turn, const Mat4 &parent_world) {
    const Quat frame = quat_normalize(quat_from_mat4(parent_world));
    return quat_normalize(quat_mul(quat_mul(quat_conjugate(frame), turn), frame));
}

bool ik_turn_keeping_the_shown_pose(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, const IkConstraint &constraint,
                                    const ModelEvaluation &pose, FrameIndex frame, const Vec3 &goal, Quat *out,
                                    std::string &problem, const HangingWorld *hanging) {
    const std::size_t end = static_cast<std::size_t>(constraint.end_bone);
    if (constraint.end_bone < 0 || end >= pose.bones.size()) {
        refuse(&problem, TextBuilder()
                             .literal("the end bone of the constraint '")
                             .literal(constraint.name)
                             .literal("' stands in no row of this frame's pose"));
        return false;
    }
    //  极向量与目标同一条读法：非骨控制器按捕获骨把它那一格搬到世界，读不到就当这一帧没有极向量。
    IkPole pole;
    if (constraint.has_pole()) {
        Vec3 position;
        if (controller_world_position(model_identity, asset, motion, planned, pose.bones, frame, GestureOverride{},
                                      constraint.pole_controller, &position, nullptr, hanging)) {
            pole.has = true;
            pole.position = position;
        }
    }
    std::vector<IkBoneTransform> draft = draft_of(pose);
    IkConstraint one = constraint;
    one.goal_bone = -1;
    one.goal_bone_name.clear();
    one.goal_position = goal;
    IkSolveResult solved;
    if (!solve_internal_ik(asset.skeleton, one, draft, pole, IkTurn{}, solved)) {
        TextBuilder why;
        why.literal("the constraint '").literal(constraint.name).literal("' cannot be solved on this frame");
        for (const IkSolveWarning &warning : solved.warnings)
            why.literal("; ").literal(warning.code).literal(": ").literal(warning.message);
        refuse(&problem, why);
        return false;
    }
    //  位置解算把末端转成了"它自己的答案乘上画面那一份朝向"：补回来的转是这两者之间的那一段，而它作用在末端自己的头上，
    //  所以位置一个字节也不动。
    const Quat shown = quat_normalize(quat_from_mat4(pose.bones[end].world));
    const Quat solved_rotation = quat_normalize(draft[end].rotation);
    *out = quat_normalize(quat_mul(shown, quat_conjugate(solved_rotation)));
    return true;
}

}
