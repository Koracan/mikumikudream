#include "physics/physics_stepper_impl.h"

#include "core/curve_eval.h"
#include "core/log_line.h"
#include "physics/master_bone.h"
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

void BulletPhysicsStepper::Impl::preroll(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                                         PhysicsRunReport &report) {
    const bool preroll_on = profile.preroll.is_on();
    if (preroll_on) {
        run_preroll(models, profile, report);
        return;
    }
    report.settling.blend_steps = 0;
    report.settling.hold_steps = 0;
    report.settling.steps = 0;
    for (const auto &binding : bindings) {
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;
        }
        ++report.settling.dynamic_bodies;
    }
    reach_preroll_end(models);
}

void BulletPhysicsStepper::preroll(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
    (void)poses;
    impl_->preroll(models, seeded_profile(), report_);
}

void BulletPhysicsStepper::Impl::place_kinematic_bodies() {
    for (const bullet_stepper_detail::BodyBinding *binding : kinematic_bindings) {
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= bone_pose[binding->model].size()) {
            continue;
        }
        const btTransform bone_world = bone_pose[binding->model][static_cast<std::size_t>(binding->bone)];
        binding->kinematic_state->set_world(bone_world * binding->offset);
    }
}

//   跟随骨的锚只由姿态通道决定：通道此刻那一份逐位没动，锚就一次也不摆（body 自己记着上次摆的那一份）。
void BulletPhysicsStepper::Impl::place_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
    if (!built)
        return;
    for (const bullet_stepper_detail::BodyBinding *binding : kinematic_bindings) {
        if (binding->bone < 0 || binding->model >= models.size() || binding->model >= poses.size())
            continue;
        const PhysicsModelSource &instance = models[binding->model];
        const PoseChannel &channel = poses.at(binding->model);
        const std::size_t bone = static_cast<std::size_t>(binding->bone);
        if (!channel.aligned(instance.asset->skeleton.bones.size()) || bone >= channel.bones.size())
            continue;
        const btTransform wanted = bullet_stepper_detail::channel_bone_world(channel, bone) * binding->offset;
        btTransform held;
        binding->kinematic_state->getWorldTransform(held);
        if (held.getOrigin() == wanted.getOrigin() && held.getRotation() == wanted.getRotation())
            continue;
        binding->kinematic_state->set_world(wanted);
    }
}

void BulletPhysicsStepper::Impl::capture_blend_target(const std::vector<PhysicsModelSource> &models,
                                                      const PoseSet &poses) {
    blend_target = rest_pose;
    for (std::size_t model = 0; model < models.size() && model < rest_pose.size(); ++model) {
        if (model >= poses.size())
            continue;
        const PhysicsModelSource &instance = models[model];
        const PoseChannel &channel = poses.at(model);
        if (!channel.aligned(instance.asset->skeleton.bones.size()))
            continue;
        for (std::size_t bone = 0; bone < rest_pose[model].size() && bone < channel.bones.size(); ++bone) {
            blend_target[model][bone] = bullet_stepper_detail::channel_bone_world(channel, bone);
        }
    }
}

void BulletPhysicsStepper::Impl::apply_blend_pose(double progress) {
    const btScalar t = static_cast<btScalar>(progress);
    const auto blend_one = [&](std::size_t model, std::size_t bone) {
        const btTransform &from = rest_pose[model][bone];
        const btTransform &to = blend_target[model][bone];
        btTransform pose;
        pose.setOrigin(from.getOrigin().lerp(to.getOrigin(), t));
        pose.setRotation(from.getRotation().slerp(to.getRotation(), t));
        bone_pose[model][bone] = pose;
        ++preroll_bone_reads;
    };
    // 世界不驱动的那几根骨不在这里插值：它们留在建世界时那份种子上，报告问 refresh 它们该是什么姿态。
    for (std::size_t model = 0; model < bone_pose.size(); ++model) {
        if (model >= host_bones.size())
            continue;
        for (BoneIndex bone : host_bones[model])
            blend_one(model, static_cast<std::size_t>(bone));
    }
}

void BulletPhysicsStepper::Impl::run_preroll(const std::vector<PhysicsModelSource> &models,
                                             const PhysicsProfile &profile, PhysicsRunReport &report) {
    const int blend_steps = profile.preroll.blend_steps_in_effect();
    const int hold_steps = profile.preroll.hold_steps;
    const double dt = profile.step_seconds(substeps > 0 ? substeps : 1);

    std::vector<const bullet_stepper_detail::BodyBinding *> dynamic;
    for (const auto &binding : bindings) {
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

    for (int step = 1; step <= blend_steps; ++step) {
        const float time = static_cast<float>(step) / static_cast<float>(blend_steps);
        apply_blend_pose(static_cast<double>(curve_fraction(profile.preroll.curve, time)));
        place_kinematic_bodies();
        step_once();
    }
    for (int step = 0; step < hold_steps; ++step) {
        apply_blend_pose(1.0);
        place_kinematic_bodies();
        step_once();
    }
    apply_blend_pose(1.0);
    place_kinematic_bodies();

    for (const bullet_stepper_detail::BodyBinding *binding : dynamic) {
        settling.max_linear_velocity = bullet_stepper_detail::max_of(
            settling.max_linear_velocity, static_cast<float>(binding->body->getLinearVelocity().length()));
        settling.max_angular_velocity = bullet_stepper_detail::max_of(
            settling.max_angular_velocity, static_cast<float>(binding->body->getAngularVelocity().length()));
    }
    settling.steps = static_cast<long long>(blend_steps) + static_cast<long long>(hold_steps);
    report.settling = settling;
    reach_preroll_end(models);
}

void BulletPhysicsStepper::Impl::capture_box_poses(const std::vector<PhysicsModelSource> &models,
                                                   JointBoxBodies &out) const {
    out.assign(models.size(), {});
    for (std::size_t model = 0; model < models.size(); ++model) {
        out[model].assign(models[model].asset->rigid_bodies.size(), JointBoxBody{});
    }
    for (const auto &binding : bindings) {
        if (binding->model >= out.size())
            continue;
        if (binding->rigid_body_index < 0 ||
            static_cast<std::size_t>(binding->rigid_body_index) >= out[binding->model].size()) {
            continue;
        }
        const btTransform &world = binding->body->getWorldTransform();
        JointBoxBody &entry = out[binding->model][static_cast<std::size_t>(binding->rigid_body_index)];
        entry.present = true;
        entry.position = bullet_stepper_detail::to_vec3(world.getOrigin());
        entry.rotation = bullet_stepper_detail::to_vec4(world.getRotation());
    }
}

void BulletPhysicsStepper::Impl::reach_preroll_end(const std::vector<PhysicsModelSource> &models) {
    capture_box_poses(models, preroll_end_poses);
    preroll_end_reached = true;
    preroll_end_boxes = JointBoxSnapshot{};
    preroll_end_boxes_built = false;
}

void BulletPhysicsStepper::Impl::reach_start_frame(const std::vector<PhysicsModelSource> &models) {
    capture_box_poses(models, start_frame_poses);
    start_frame_reached = true;
    start_frame_boxes = JointBoxSnapshot{};
    start_frame_boxes_built = false;
}

const JointBoxStatic &BulletPhysicsStepper::Impl::joint_geometry(const std::vector<PhysicsModelSource> &models) {
    static const JointBoxStatic none;
    if (!built)
        return none;
    const std::uint64_t assets = joint_box_assets_digest(models);
    if (joint_geometry_holds && assets == joint_assets) {
        ++joint_geometry_reuses;
        return joint_geometry_cache;
    }
    joint_geometry_cache = joint_box_static_geometry(models);
    joint_assets = assets;
    joint_geometry_holds = true;
    ++joint_geometry_builds;
    return joint_geometry_cache;
}

const JointBoxSnapshot &BulletPhysicsStepper::Impl::built_boxes(const std::vector<PhysicsModelSource> &models,
                                                                PhysicsBoxPoint point) {
    const bool start = point == PhysicsBoxPoint::StartFrame;
    const JointBoxBodies &poses = start ? start_frame_poses : preroll_end_poses;
    JointBoxSnapshot &boxes = start ? start_frame_boxes : preroll_end_boxes;
    bool &built_boxes = start ? start_frame_boxes_built : preroll_end_boxes_built;
    if (!built_boxes) {
        boxes = joint_box_snapshot(joint_geometry(models), poses);
        built_boxes = true;
        ++box_snapshots;
    }
    return boxes;
}

PhysicsFeasibilitySnapshot BulletPhysicsStepper::Impl::feasibility(const std::vector<PhysicsModelSource> &models,
                                                                   PhysicsBoxPoint point) {
    PhysicsFeasibilitySnapshot out;
    const bool reached = point == PhysicsBoxPoint::StartFrame ? start_frame_reached : preroll_end_reached;
    if (!reached)
        return out;
    out.recorded = true;
    out.frame = static_cast<long long>(seed_frame);
    out.boxes = built_boxes(models, point);
    return out;
}

btTransform BulletPhysicsStepper::Impl::pose_a_refresh_would_write(const std::vector<PhysicsModelSource> &models,
                                                                   const PoseSet &poses, std::size_t model,
                                                                   std::size_t bone, bool posed) const {
    if (posed)
        return bullet_stepper_detail::channel_bone_world(poses.at(model), bone);
    btTransform pose = bone_pose[model][bone];
    const btTransform &rest = rest_pose[model][bone];
    if (!driven_position[model][bone])
        pose.setOrigin(rest.getOrigin());
    if (!driven_rotation[model][bone])
        pose.setRotation(rest.getRotation());
    return pose;
}

void BulletPhysicsStepper::Impl::seed_bone_poses(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
    walk_bone_poses(models, poses, true);
}

//   The stance of one model: the bone that carries it, at the pose the channel has it on the seed frame, over the same
//   bone at rest. Every bone of that model's rest pose is moved by it, so the model starts the pre-roll standing where it
//   will be seen - and the bodies built after this still take their offsets from the rest pose, which is what they are
//   relative to.
void BulletPhysicsStepper::Impl::seed_by_preroll_start(const std::vector<PhysicsModelSource> &models,
                                                       const PoseSet &poses, PrerollSeed start) {
    if (start == PrerollSeed::RestPose)
        return;
    if (start == PrerollSeed::StartFramePose) {
        seed_bone_poses(models, poses);
        return;
    }
    for (std::size_t model = 0; model < models.size() && model < bone_pose.size(); ++model) {
        const DeformSkeleton &skeleton = models[model].asset->skeleton;
        const BoneIndex master = master_bone_of(skeleton);
        if (master < 0 || !channel_poses_model(models, poses, model))
            continue;
        const PoseChannel &channel = poses.at(model);
        const std::size_t bone = static_cast<std::size_t>(master);
        if (bone >= channel.bones.size() || bone >= skeleton.bones.size())
            continue;
        const btTransform stance = bullet_stepper_detail::channel_bone_world(channel, bone) *
                                   translation_transform(skeleton.bones[bone].origin).inverse();
        for (btTransform &pose : bone_pose[model])
            pose = stance * pose;
    }
}

void BulletPhysicsStepper::Impl::refresh_bone_poses(const std::vector<PhysicsModelSource> &models,
                                                    const PoseSet &poses) {
    walk_bone_poses(models, poses, false);
}

void BulletPhysicsStepper::Impl::walk_bone_poses(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                                 bool whole_storage) {
    for (std::size_t model = 0; model < models.size() && model < bone_pose.size(); ++model) {
        const DeformSkeleton &skeleton = models[model].asset->skeleton;
        const bool posed = channel_poses_model(models, poses, model);
        const auto write_one = [&](std::size_t bone) {
            bone_pose[model][bone] = pose_a_refresh_would_write(models, poses, model, bone, posed);
            if (posed) {
                driven_position[model][bone] = 0;
                driven_rotation[model][bone] = 0;
            }
        };
        if (whole_storage) {
            const std::size_t bones =
                skeleton.bones.size() < bone_pose[model].size() ? skeleton.bones.size() : bone_pose[model].size();
            for (std::size_t bone = 0; bone < bones; ++bone)
                write_one(bone);
            continue;
        }
        if (model >= host_bones.size())
            continue;
        for (BoneIndex bone : host_bones[model])
            write_one(static_cast<std::size_t>(bone));
    }
}
}
