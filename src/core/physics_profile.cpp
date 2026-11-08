#include "core/physics_profile.h"

#include <cstdio>

namespace mmdm {

const char *const kPhysicsProfileSchema = "mmdm.physics.profile/3";

const char *PhysicsProfile::origin_name() const {
    switch (origin) {
    case Origin::BuiltinDefault:
        return "builtin-default";
    case Origin::FilePath:
        return "file-path";
    case Origin::EnvProfilesDir:
        return "MMDM_PROFILES_DIR";
    case Origin::ExeRelativeProfilesDir:
        return "exe-relative-profiles";
    }
    return "?";
}

bool PhysicsProfile::allows_substeps(int substeps_value) const {
    for (int allowed : allowed_substeps) {
        if (allowed == substeps_value)
            return true;
    }
    return false;
}

std::string PhysicsProfile::allowed_substeps_text() const {
    std::string out = "[";
    for (std::size_t i = 0; i < allowed_substeps.size(); ++i) {
        if (i != 0)
            out += ", ";
        out += std::to_string(allowed_substeps[i]);
    }
    out += "]";
    return out;
}

double PhysicsProfile::step_seconds(int substeps_value) const {
    return 1.0 / (static_cast<double>(frame_rate) * static_cast<double>(substeps_value));
}

const PhysicsProfile &builtin_physics_profile() {
    static const PhysicsProfile profile = [] {
        PhysicsProfile p;
        p.schema = kPhysicsProfileSchema;
        p.name = "stable";
        p.version = "3.0.0";
        p.solver.split_impulse = false;
        p.origin = PhysicsProfile::Origin::BuiltinDefault;
        return p;
    }();
    return profile;
}

std::string builtin_profile_canonical_text(const PhysicsProfile &profile) {
    char buffer[1024];
    std::snprintf(
        buffer, sizeof(buffer),
        "mmdm.builtin.physics.profile/3\nname=%s\nversion=%s\nframe_rate=%.9g\nsubsteps.default=%d\n"
        "gravity=%.9g,%.9g,%.9g\nsolver.iterations=%d\nsolver.split_impulse=%d\n"
        "solver.split_impulse_penetration_threshold=%.9g\nerp=%.9g\nerp2=%.9g\n"
        "sleeping.linear_threshold=%.9g\nsleeping.angular_threshold_deg=%.9g\n"
        "sleeping.disable_deactivation=%d\nadditional_damping.enabled=%d\n"
        "additional_damping.factor=%.9g\nadditional_damping.linear_threshold_sqr=%.9g\n"
        "additional_damping.angular_threshold_sqr=%.9g\n"
        "joints.disable_collisions_between_linked_bodies=%d\n"
        "preroll.blend_steps=%d\npreroll.hold_steps=%d\n",
        profile.name.c_str(), profile.version.c_str(), static_cast<double>(profile.frame_rate), profile.substeps,
        static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
        static_cast<double>(profile.gravity.z), profile.solver.iterations, profile.solver.split_impulse ? 1 : 0,
        static_cast<double>(profile.solver.split_impulse_penetration_threshold), static_cast<double>(profile.erp),
        static_cast<double>(profile.erp2), static_cast<double>(profile.sleeping.linear_threshold),
        static_cast<double>(profile.sleeping.angular_threshold_deg), profile.sleeping.disable_deactivation ? 1 : 0,
        profile.additional_damping.enabled ? 1 : 0, static_cast<double>(profile.additional_damping.factor),
        static_cast<double>(profile.additional_damping.linear_threshold_sqr),
        static_cast<double>(profile.additional_damping.angular_threshold_sqr),
        profile.joints.disable_collisions_between_linked_bodies ? 1 : 0, profile.preroll.blend_steps,
        profile.preroll.hold_steps);
    return std::string(buffer);
}

bool is_documented_builtin_profile_name(const std::string &name_or_path) {
    return name_or_path == "stable" || name_or_path == "builtin" || name_or_path == "builtin-mmd";
}


}
