#pragma once

#include "core/scene.h"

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

struct PhysicsPrerollSettings {
    int blend_steps = 20;
    int hold_steps = 200;
};

extern const char *const kPhysicsProfileSchema;

struct PhysicsProfile {
    std::string schema;
    std::string name;
    std::string version;
    std::string notes;

    float frame_rate = 30.0f;
    int substeps = 2;
    std::vector<int> allowed_substeps{1, 2, 4};

    Vec3 gravity{0.0f, -98.0f, 0.0f};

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

struct PhysicsProfileLoad {
    PhysicsProfile profile;
    std::vector<std::string> log;
    std::vector<std::string> errors;
    bool ok() const { return errors.empty(); }
};

PhysicsProfileLoad resolve_physics_profile(const std::string &name_or_path);

PhysicsProfileLoad resolve_physics_profile_from(const std::string &name_or_path, const std::string &exe_dir,
                                                const std::string &env_profiles_dir);

PhysicsProfileLoad load_physics_profile_file(const std::string &path);

bool parse_preroll_override(const std::string &text, int &blend_steps, int &hold_steps, std::string &error);

std::string current_executable_dir();

}
