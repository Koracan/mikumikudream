#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "operators/registry.h"   // log_line
#include "physics/math.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_text.h"

#include <btBulletDynamicsCommon.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>


#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

// 预滚（世界种子的一部分）：profile 说开着才跑混合段 + 保持段，关掉（两段都是 0）时世界就是种子
// 那一刻本身。它是建世界的一步，也是公共结构单独交出的一口 —— 谁要"把世界重新种一遍"都走同一条路。
void BulletPhysicsStepper::Impl::preroll(Scene& scene, const PhysicsProfile& profile,
                                         PhysicsRunReport& report) {
    const bool preroll_on = profile.preroll.blend_steps > 0 || profile.preroll.hold_steps > 0;
    if (preroll_on) {
        run_preroll(scene, profile, report);
        return;
    }
    // 预滚关闭 = 长度 0 + 0：世界就是种子那一刻（刚体摆在建世界那一刻的姿态、速度为零），
    // 所以"预滚结束帧"的快照就是种子本身，而收敛残差是"没跑过"，不是"量到 0"。
    report.settling.blend_steps = 0;
    report.settling.hold_steps = 0;
    report.settling.steps = 0;
    for (const auto& binding : bindings) {
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;
        }
        ++report.settling.dynamic_bodies;
    }
    report.preroll_end.frame = static_cast<long long>(seed_frame);
    report.preroll_end.boxes = current_box_snapshot(scene);
    report.has_preroll_end = true;
}

// 公共结构那一口：预滚是建世界的一步，也可以单独要一次（世界已经建起来、只想重新种一遍）。
void BulletPhysicsStepper::preroll(Scene& scene) { impl_->preroll(scene, seeded_profile(), report_); }

void BulletPhysicsStepper::Impl::place_kinematic_bodies() {
    for (const auto& binding : bindings) {
        if (binding->kinematic_state == nullptr) continue;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨（建世界时已警告）：保持刚体自己的初始变换
        }
        const btTransform bone_world = bone_pose[binding->model][static_cast<std::size_t>(binding->bone)];
        binding->kinematic_state->set_world(bone_world * binding->offset);
    }
}

void BulletPhysicsStepper::Impl::capture_blend_target(Scene& scene) {
    blend_target = rest_pose;
    for (std::size_t model = 0; model < scene.models.size() && model < rest_pose.size(); ++model) {
        const ModelInstance& instance = scene.models[model];
        const PoseChannel& channel = instance.pose;
        // 没有姿态通道（physics_probe 这类直接驱动物理世界的调用方）：目标就是静置态，
        // 于是缓动是恒等、预滚只剩下保持段 —— 那正是"世界从静置态起跑"的字面意思。
        // 反证开关让它"看起来也没有通道"，见 no_pose_seed_red_arm()。
        if (bullet_stepper_detail::no_pose_seed_red_arm() || !channel.aligned(instance.skeleton.bones.size())) continue;
        for (std::size_t bone = 0; bone < rest_pose[model].size() && bone < channel.bones.size(); ++bone) {
            blend_target[model][bone] = bullet_stepper_detail::channel_bone_world(instance, bone);
        }
    }
}

void BulletPhysicsStepper::Impl::apply_blend_pose(double progress) {
    const btScalar t = static_cast<btScalar>(progress);
    for (std::size_t model = 0; model < bone_pose.size(); ++model) {
        for (std::size_t bone = 0; bone < bone_pose[model].size(); ++bone) {
            const btTransform& from = rest_pose[model][bone];
            const btTransform& to = blend_target[model][bone];
            btTransform pose;
            pose.setOrigin(from.getOrigin().lerp(to.getOrigin(), t));
            pose.setRotation(from.getRotation().slerp(to.getRotation(), t));
            bone_pose[model][bone] = pose;
        }
    }
}

void BulletPhysicsStepper::Impl::run_preroll(Scene& scene, const PhysicsProfile& profile,
                                             PhysicsRunReport& report) {
    const int blend_steps = profile.preroll.blend_steps;
    const int hold_steps = profile.preroll.hold_steps;
    const double dt = profile.step_seconds(substeps > 0 ? substeps : 1);

    std::vector<const bullet_stepper_detail::BodyBinding*> dynamic;
    for (const auto& binding : bindings) {
        if (binding->mode == RigidBodyMode::Physics || binding->mode == RigidBodyMode::PhysicsAndBone) {
            dynamic.push_back(binding.get());
        }
    }
    std::vector<btVector3> previous(dynamic.size());
    for (std::size_t i = 0; i < dynamic.size(); ++i) {
        previous[i] = dynamic[i]->body->getWorldTransform().getOrigin();
    }

    PhysicsSettlingReport settling;
    settling.blend_steps = blend_steps;
    settling.hold_steps = hold_steps;
    settling.dynamic_bodies = static_cast<int>(dynamic.size());
    const auto step_once = [&]() {
        // 与可见帧同一个固定步长、同一句"显式推进一次"：绝不让 Bullet 走 maxSubSteps 的累加路。
        world->stepSimulation(static_cast<btScalar>(dt), 1, static_cast<btScalar>(dt));
        ++steps;
        report.steps = steps;
        double moved = 0.0;
        for (std::size_t i = 0; i < dynamic.size(); ++i) {
            const btVector3 now = dynamic[i]->body->getWorldTransform().getOrigin();
            moved = bullet_stepper_detail::max_of(moved, static_cast<double>((now - previous[i]).length()));
            previous[i] = now;
        }
        settling.max_step_displacement =
            bullet_stepper_detail::max_of(settling.max_step_displacement, static_cast<float>(moved));
    };

    // 混合段：两端速度为零的缓动（s(0) = 0、s(1) = 1、s'(0) = s'(1) = 0），形状固定、不可传参。
    for (int step = 1; step <= blend_steps; ++step) {
        const double t = static_cast<double>(step) / static_cast<double>(blend_steps);
        apply_blend_pose(t * t * (3.0 - 2.0 * t));
        place_kinematic_bodies();
        step_once();
    }
    // 保持段：控制骨完全不动，固定长度、不自动延长。
    for (int step = 0; step < hold_steps; ++step) {
        apply_blend_pose(1.0);
        place_kinematic_bodies();
        step_once();
    }
    apply_blend_pose(1.0);
    place_kinematic_bodies();

    for (const bullet_stepper_detail::BodyBinding* binding : dynamic) {
        settling.max_linear_velocity =
            bullet_stepper_detail::max_of(settling.max_linear_velocity, static_cast<float>(binding->body->getLinearVelocity().length()));
        settling.max_angular_velocity = bullet_stepper_detail::max_of(
            settling.max_angular_velocity, static_cast<float>(binding->body->getAngularVelocity().length()));
    }
    settling.steps = static_cast<long long>(blend_steps) + static_cast<long long>(hold_steps);
    report.settling = settling;
    report.preroll_end.frame = static_cast<long long>(seed_frame);
    report.preroll_end.boxes = current_box_snapshot(scene);
    report.has_preroll_end = true;
}

JointBoxSnapshot BulletPhysicsStepper::Impl::current_box_snapshot(Scene& scene) {
    box_bodies.assign(scene.models.size(), {});
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        box_bodies[model].assign(scene.models[model].rigid_bodies.size(), JointBoxBody{});
    }
    for (const auto& binding : bindings) {
        if (binding->model >= box_bodies.size()) continue;
        if (binding->rigid_body_index < 0 ||
            static_cast<std::size_t>(binding->rigid_body_index) >= box_bodies[binding->model].size()) {
            continue;
        }
        const btTransform& world = binding->body->getWorldTransform();
        JointBoxBody& entry = box_bodies[binding->model][static_cast<std::size_t>(binding->rigid_body_index)];
        entry.present = true;
        entry.position = bullet_stepper_detail::to_vec3(world.getOrigin());
        entry.rotation = bullet_stepper_detail::to_vec4(world.getRotation());
    }
    return joint_box_snapshot(scene, box_bodies);
}

void BulletPhysicsStepper::Impl::refresh_bone_poses(Scene& scene) {
    //    通道里这一帧每根骨的世界变换都是**本帧**的 FK 值（求值器第一遍算全部骨，第二遍才只重算
    //    deform_after_physics 的骨）—— 物理从这里拿宿主骨的本帧姿态，不沿用上一帧写回的姿态。
    for (std::size_t model = 0; model < scene.models.size() && model < bone_pose.size(); ++model) {
        const DeformSkeleton& skeleton = scene.models[model].skeleton;
        const PoseChannel& channel = scene.models[model].pose;
        const bool posed = !bullet_stepper_detail::no_pose_seed_red_arm() && channel.aligned(skeleton.bones.size());
        for (std::size_t bone = 0; bone < skeleton.bones.size() && bone < bone_pose[model].size(); ++bone) {
            btTransform& pose = bone_pose[model][bone];
            if (posed) {
                // 单位实例变换必须**逐位**走回旧路径：旧代码是 setRotation(通道里的四元数)，
                //   而「乘单位变换再 getRotation()」会把四元数从矩阵里重新提取、再按 length2 归一化一次，
                pose = bullet_stepper_detail::channel_bone_world(scene.models[model], bone);
                driven_position[model][bone] = 0;   // 通道是本帧的权威：上一帧的写回不延续
                driven_rotation[model][bone] = 0;
            } else {
                if (!driven_position[model][bone]) {
                    pose.setOrigin(to_bt(instance_transform_point(scene.models[model].transform,
                                                                  skeleton.bones[bone].origin)));
                }
                if (!driven_rotation[model][bone]) {
                    if (instance_transform_is_identity(scene.models[model].transform)) {
                        pose.setRotation(btQuaternion(0.0f, 0.0f, 0.0f, 1.0f));
                    } else {
                        pose.setRotation(instance_of(model).getRotation());
                    }
                }
            }
        }
    }
}
}  // namespace mmdm
