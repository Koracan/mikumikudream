#include "core/physics_profile.h"

#include "core/text_builder.h"

namespace mmdm {

namespace {

//   The three names a start is written under: the profile field, the reading cell and the manifest all spell it here.
struct SeedName {
    const char *name;
    PrerollSeed seed;
};

constexpr SeedName kPrerollSeedNames[3] = {
    {"rest", PrerollSeed::RestPose},
    {"stance", PrerollSeed::Stance},
    {"start_frame_pose", PrerollSeed::StartFramePose},
};

}

const char *preroll_seed_name(PrerollSeed seed) {
    for (const SeedName &known : kPrerollSeedNames) {
        if (known.seed == seed)
            return known.name;
    }
    return "?";
}

std::string preroll_seed_names_text() {
    TextBuilder out;
    for (std::size_t i = 0; i < 3; ++i) {
        if (i != 0)
            out.literal(", ");
        out.literal(kPrerollSeedNames[i].name);
    }
    return out.take();
}

bool preroll_seed_named(const std::string &name, PrerollSeed *out) {
    for (const SeedName &known : kPrerollSeedNames) {
        if (name == known.name) {
            if (out != nullptr)
                *out = known.seed;
            return true;
        }
    }
    return false;
}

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
    TextBuilder out;
    out.literal("[");
    for (std::size_t i = 0; i < allowed_substeps.size(); ++i) {
        if (i != 0)
            out.literal(", ");
        out.integer(allowed_substeps[i]);
    }
    out.literal("]");
    return out.take();
}

double PhysicsProfile::step_seconds(int substeps_value) const {
    return 1.0 / (static_cast<double>(frame_rate) * static_cast<double>(substeps_value));
}

const PhysicsProfile &builtin_physics_profile() {
    static const PhysicsProfile profile = [] {
        PhysicsProfile p;
        p.name = "stable";
        p.solver.split_impulse = false;
        p.origin = PhysicsProfile::Origin::BuiltinDefault;
        return p;
    }();
    return profile;
}

std::string builtin_profile_canonical_text(const PhysicsProfile &profile) {
    TextBuilder out;
    out.literal("mmdm.builtin.physics.profile\nname=")
        .literal(profile.name)
        .literal("\nframe_rate=")
        .number(static_cast<double>(profile.frame_rate))
        .literal("\nsubsteps.default=")
        .integer(profile.substeps)
        .literal("\nsolver.iterations=")
        .integer(profile.solver.iterations)
        .literal("\nsolver.split_impulse=")
        .integer(profile.solver.split_impulse ? 1 : 0)
        .literal("\nsolver.split_impulse_penetration_threshold=")
        .number(static_cast<double>(profile.solver.split_impulse_penetration_threshold))
        .literal("\nerp=")
        .number(static_cast<double>(profile.erp))
        .literal("\nerp2=")
        .number(static_cast<double>(profile.erp2))
        .literal("\nsleeping.linear_threshold=")
        .number(static_cast<double>(profile.sleeping.linear_threshold))
        .literal("\nsleeping.angular_threshold_deg=")
        .number(static_cast<double>(profile.sleeping.angular_threshold_deg))
        .literal("\nsleeping.disable_deactivation=")
        .integer(profile.sleeping.disable_deactivation ? 1 : 0)
        .literal("\nadditional_damping.enabled=")
        .integer(profile.additional_damping.enabled ? 1 : 0)
        .literal("\nadditional_damping.factor=")
        .number(static_cast<double>(profile.additional_damping.factor))
        .literal("\nadditional_damping.linear_threshold_sqr=")
        .number(static_cast<double>(profile.additional_damping.linear_threshold_sqr))
        .literal("\nadditional_damping.angular_threshold_sqr=")
        .number(static_cast<double>(profile.additional_damping.angular_threshold_sqr))
        .literal("\njoints.disable_collisions_between_linked_bodies=")
        .integer(profile.joints.disable_collisions_between_linked_bodies ? 1 : 0)
        .literal("\npreroll.seed=")
        .literal(preroll_seed_name(profile.preroll.seed))
        .literal("\npreroll.blend_steps=")
        .integer(profile.preroll.blend_steps)
        .literal("\npreroll.hold_steps=")
        .integer(profile.preroll.hold_steps)
        .literal("\npreroll.curve_x1=")
        .integer(static_cast<int>(profile.preroll.curve.x1))
        .literal("\npreroll.curve_y1=")
        .integer(static_cast<int>(profile.preroll.curve.y1))
        .literal("\npreroll.curve_x2=")
        .integer(static_cast<int>(profile.preroll.curve.x2))
        .literal("\npreroll.curve_y2=")
        .integer(static_cast<int>(profile.preroll.curve.y2))
        .literal("\n");
    return out.take();
}

bool is_documented_builtin_profile_name(const std::string &name_or_path) {
    return name_or_path == "stable" || name_or_path == "builtin" || name_or_path == "builtin-mmd";
}

}
