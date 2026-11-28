#pragma once

#include "core/key_types.h"

#include <string>
#include <vector>

namespace mmdm {

struct PhysicsSolverSettings {
    int iterations = 10;
    bool split_impulse = true;
    float split_impulse_penetration_threshold = -0.02f;
};

struct PhysicsSleepingSettings {
    float linear_threshold = 0.01f;
    float angular_threshold_deg = 0.1f;
    bool disable_deactivation = true;
};

struct PhysicsAdditionalDampingSettings {
    bool enabled = true;
    float factor = 0.005f;
    float linear_threshold_sqr = 0.01f;
    float angular_threshold_sqr = 0.01f;
};

struct PhysicsJointSettings {
    bool disable_collisions_between_linked_bodies = true;
};

//   预滚曲线默认那一组：两端速度为零、缓入缓出。四个数只写在这里，其余都是它的读者。
inline constexpr InterpolationCurve kPrerollCurve = {53, 0, 74, 127};

struct PhysicsPrerollSettings {
    int blend_steps = 20;
    int hold_steps = 200;
    InterpolationCurve curve = kPrerollCurve;
};

struct PhysicsProfile {
    std::string name;

    float frame_rate = 30.0f;
    int substeps = 2;
    std::vector<int> allowed_substeps{1, 2, 4};

    PhysicsSolverSettings solver;
    float erp = 0.2f;
    float erp2 = 0.1f;

    PhysicsSleepingSettings sleeping;

    PhysicsAdditionalDampingSettings additional_damping;

    PhysicsJointSettings joints;

    PhysicsPrerollSettings preroll;

    enum class Origin { BuiltinDefault, FilePath, EnvProfilesDir, ExeRelativeProfilesDir };
    Origin origin = Origin::BuiltinDefault;
    std::string source_path;

    const char *origin_name() const;
    bool is_named_file() const { return origin != Origin::BuiltinDefault; }

    bool allows_substeps(int substeps_value) const;
    std::string allowed_substeps_text() const;
    double step_seconds(int substeps_value) const;
};

const PhysicsProfile &builtin_physics_profile();

std::string builtin_profile_canonical_text(const PhysicsProfile &profile);

bool is_documented_builtin_profile_name(const std::string &name_or_path);

}
