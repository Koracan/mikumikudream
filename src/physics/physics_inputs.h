#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {

// 重建世界的判据必须是世界输入，不是帧号：帧号只说「从头跑到哪一帧」。

constexpr std::uint64_t kPhysicsDigestSeed = 14695981039346656037ULL;

inline std::uint64_t digest_mix_bytes(std::uint64_t hash, const void *bytes, std::size_t size) {
    const unsigned char *data = static_cast<const unsigned char *>(bytes);
    for (std::size_t i = 0; i < size; ++i) {
        hash ^= static_cast<std::uint64_t>(data[i]);
        hash *= 1099511628211ULL;
    }
    return hash;
}

inline std::uint64_t digest_mix_u64(std::uint64_t hash, std::uint64_t value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_text(std::uint64_t hash, const std::string &text) {
    const std::uint64_t size = static_cast<std::uint64_t>(text.size());
    return digest_mix_bytes(digest_mix_u64(hash, size), text.data(), text.size());
}

inline std::uint64_t digest_mix_double(std::uint64_t hash, double value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_float(std::uint64_t hash, float value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_vec3(std::uint64_t hash, const Vec3 &value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y), value.z);
}

inline std::uint64_t digest_mix_vec4(std::uint64_t hash, const Vec4 &value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y), value.z),
                            value.w);
}

inline std::uint64_t physics_instance_identity_digest(const std::vector<PhysicsModelSource> &models) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(models.size()));
    for (const PhysicsModelSource &model : models) {
        hash = digest_mix_text(hash, model.asset->name);
        hash = digest_mix_vec3(hash, model.transform.translation);
        hash = digest_mix_vec4(hash, model.transform.rotation);
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->skeleton.bones.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->rigid_bodies.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->joints.size()));
    }
    return hash;
}

struct ResolvedPhysicsInputs {
    bool physics = false;
    int substeps = 1;
    double frame_rate = 0.0;
    double step_seconds = 0.0;
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    std::string gravity_source;
    std::uint64_t inputs_digest = 0;
};

inline std::uint64_t physics_inputs_digest_of(const PhysicsProfile &profile, const ResolvedPhysicsInputs &inputs) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "physics-inputs");
    hash = digest_mix_text(hash, profile.schema);
    hash = digest_mix_text(hash, profile.name);
    hash = digest_mix_text(hash, profile.version);
    hash = digest_mix_text(hash, profile.origin_name());
    hash = digest_mix_text(hash, profile.source_path);
    hash = digest_mix_double(hash, inputs.frame_rate);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(inputs.substeps));
    hash = digest_mix_double(hash, inputs.step_seconds);
    hash = digest_mix_vec3(hash, inputs.gravity);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(profile.solver.iterations));
    hash = digest_mix_u64(hash, profile.solver.split_impulse ? 1u : 0u);
    hash = digest_mix_float(hash, profile.solver.split_impulse_penetration_threshold);
    hash = digest_mix_float(hash, profile.erp);
    hash = digest_mix_float(hash, profile.erp2);
    hash = digest_mix_float(hash, profile.sleeping.linear_threshold);
    hash = digest_mix_float(hash, profile.sleeping.angular_threshold_deg);
    hash = digest_mix_u64(hash, profile.sleeping.disable_deactivation ? 1u : 0u);
    hash = digest_mix_u64(hash, profile.additional_damping.enabled ? 1u : 0u);
    hash = digest_mix_float(hash, profile.additional_damping.factor);
    hash = digest_mix_float(hash, profile.additional_damping.linear_threshold_sqr);
    hash = digest_mix_float(hash, profile.additional_damping.angular_threshold_sqr);
    hash = digest_mix_u64(hash, profile.joints.disable_collisions_between_linked_bodies ? 1u : 0u);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(profile.preroll.blend_steps));
    return digest_mix_u64(hash, static_cast<std::uint64_t>(profile.preroll.hold_steps));
}

inline std::uint64_t physics_world_digest(const ResolvedPhysicsInputs &inputs,
                                          const std::vector<PhysicsModelSource> &models) {
    return digest_mix_u64(inputs.inputs_digest, physics_instance_identity_digest(models));
}

inline ResolvedPhysicsInputs resolve_physics_inputs(const PhysicsProfile &profile, int substeps,
                                                    const Vec3 *gravity_override = nullptr,
                                                    const char *override_source = "project") {
    ResolvedPhysicsInputs inputs;
    inputs.physics = true;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(profile.frame_rate);
    inputs.step_seconds = profile.step_seconds(inputs.substeps);
    inputs.gravity = gravity_override != nullptr ? *gravity_override : profile.gravity;
    inputs.gravity_source = gravity_override != nullptr ? override_source : "profile";
    inputs.inputs_digest = physics_inputs_digest_of(profile, inputs);
    return inputs;
}

inline ResolvedPhysicsInputs resolve_physics_inputs_without_physics(int substeps) {
    ResolvedPhysicsInputs inputs;
    inputs.physics = false;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(kTimelineFPS);
    inputs.step_seconds = 1.0 / (inputs.frame_rate * static_cast<double>(inputs.substeps));
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "no-physics");
    hash = digest_mix_double(hash, inputs.frame_rate);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(inputs.substeps));
    inputs.inputs_digest = digest_mix_double(hash, inputs.step_seconds);
    return inputs;
}

}
