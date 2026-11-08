#pragma once

#include "core/physics_profile.h"

#include <string>
#include <vector>

namespace mmdm {

//   Reading a profile file. The file may also declare a gravity: that is not a setting of the profile but a value
//   the file imports into the document's own gravity cell, so it travels beside the profile, not inside it.
struct PhysicsProfileLoad {
    PhysicsProfile profile;
    bool declares_gravity = false;
    Vec3 gravity;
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
