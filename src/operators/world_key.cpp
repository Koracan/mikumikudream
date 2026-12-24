module;
#include "core/display_options.h"

#include "physics/master_bone.h"
#include <algorithm>
#include <vector>
#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <cstdint>
#include <cstddef>
#include "core/gesture_override.h"
#include "core/camera.h"
#include "core/editor_camera.h"
#include <iterator>
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/project_value.h"

module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace values {

Identity physics_asset_content_identity(const ModelAsset &asset) {
    CanonicalBytes bytes;
    bytes.text(asset.name);
    bytes.size(asset.skeleton.bones.size());
    for (const Bone &bone : asset.skeleton.bones) {
        bytes.text(bone.name);
        bytes.i64(bone.parent);
        bytes.vec3(bone.origin);
    }
    bytes.size(asset.rigid_bodies.size());
    for (const RigidBody &body : asset.rigid_bodies) {
        bytes.text(body.name);
        bytes.text(body.name_en);
        bytes.i64(body.bone);
        bytes.i64(body.collision_group);
        bytes.u64(body.collision_mask);
        bytes.i64(static_cast<long long>(body.shape));
        bytes.vec3(body.size);
        bytes.vec3(body.origin);
        bytes.vec3(body.orientation);
        bytes.f32(body.mass);
        bytes.f32(body.linear_damping);
        bytes.f32(body.angular_damping);
        bytes.f32(body.restitution);
        bytes.f32(body.friction);
        bytes.i64(static_cast<long long>(body.mode));
    }
    bytes.size(asset.joints.size());
    for (const Joint &joint : asset.joints) {
        bytes.text(joint.name);
        bytes.text(joint.name_en);
        bytes.i64(joint.rigid_body_a);
        bytes.i64(joint.rigid_body_b);
        bytes.vec3(joint.origin);
        bytes.vec3(joint.orientation);
        bytes.vec3(joint.linear_lower_limit);
        bytes.vec3(joint.linear_upper_limit);
        bytes.vec3(joint.angular_lower_limit);
        bytes.vec3(joint.angular_upper_limit);
        bytes.vec3(joint.linear_stiffness);
        bytes.vec3(joint.angular_stiffness);
        bytes.i64(static_cast<long long>(joint.type));
        bytes.i64(joint.type_byte);
    }
    return merkle_identity("physics.asset-content", nullptr, 0, bytes.value());
}

Identity physics_configuration_identity(const PhysicsProfile &profile, int substeps, bool physics_enabled,
                                        const Vec3 &gravity, FrameIndex seed_frame,
                                        const PhysicsPrerollSettings &preroll,
                                        const std::vector<EvaluationModelSource> &models) {
    CanonicalBytes bytes;
    bytes.flag(physics_enabled);
    bytes.f32(profile.frame_rate);
    bytes.i64(substeps > 0 ? substeps : 1);
    bytes.i64(profile.solver.iterations);
    bytes.flag(profile.solver.split_impulse);
    bytes.f32(profile.solver.split_impulse_penetration_threshold);
    bytes.f32(profile.erp);
    bytes.f32(profile.erp2);
    bytes.f32(profile.sleeping.linear_threshold);
    bytes.f32(profile.sleeping.angular_threshold_deg);
    bytes.flag(profile.sleeping.disable_deactivation);
    bytes.flag(profile.additional_damping.enabled);
    bytes.f32(profile.additional_damping.factor);
    bytes.f32(profile.additional_damping.linear_threshold_sqr);
    bytes.f32(profile.additional_damping.angular_threshold_sqr);
    bytes.flag(profile.joints.disable_collisions_between_linked_bodies);
    bytes.vec3(gravity);
    bytes.i64(seed_frame);
    bytes.i64(static_cast<long long>(preroll.seed));
    bytes.i64(preroll.blend_steps_in_effect());
    bytes.i64(preroll.hold_steps);
    bytes.u64(preroll.curve.x1);
    bytes.u64(preroll.curve.y1);
    bytes.u64(preroll.curve.x2);
    bytes.u64(preroll.curve.y2);
    bytes.size(models.size());
    for (const EvaluationModelSource &source : models) {
        bytes.i64(source.model_identity);
        bytes.flag(source.asset != nullptr);
        if (source.asset != nullptr)
            bytes.identity(physics_asset_content_identity(*source.asset));
    }
    return merkle_identity("physics.configuration", nullptr, 0, bytes.value());
}

Identity physics_frame_input_identity(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                                      FrameIndex frame, bool include_master) {
    CanonicalBytes bytes;
    bytes.i64(frame);
    bytes.size(models.size());
    for (std::size_t model = 0; model < models.size(); model++) {
        const EvaluationModelSource &source = models[model];
        bytes.i64(source.model_identity);
        bytes.flag(source.asset != nullptr);
        if (source.asset == nullptr)
            continue;
        const ModelAsset &asset = *source.asset;
        const Skeleton &skeleton = asset.skeleton;
        const std::size_t bone_count = skeleton.bones.size();
        std::vector<BoneIndex> hosts;
        for (const RigidBody &body : asset.rigid_bodies) {
            if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= bone_count)
                continue;
            hosts.push_back(body.bone);
        }
        if (include_master) {
            const BoneIndex master = master_bone_of(skeleton);
            if (master >= 0 && static_cast<std::size_t>(master) < bone_count)
                hosts.push_back(master);
        }
        std::sort(hosts.begin(), hosts.end());
        hosts.erase(std::unique(hosts.begin(), hosts.end()), hosts.end());
        const bool aligned = model < poses.size() && poses.at(model).aligned(bone_count);
        bytes.flag(aligned);
        bytes.size(hosts.size());
        const PoseChannel *channel = aligned ? &poses.at(model) : nullptr;
        for (const BoneIndex bone : hosts) {
            bytes.i64(bone);
            if (channel == nullptr)
                continue;
            const BonePoseSample &sample = channel->bones[static_cast<std::size_t>(bone)];
            bytes.vec3(sample.position);
            bytes.vec4(sample.rotation);
        }
    }
    return merkle_identity("physics.frame-input", nullptr, 0, bytes.value());
}

Identity physics_prefix_extend(const Identity &prefix_before, FrameIndex frame, const Identity &frame_input) {
    CanonicalBytes payload;
    payload.i64(frame);
    const Identity children[2] = {prefix_before, frame_input};
    return merkle_identity("physics.prefix", children, 2, payload.value());
}

}
}
