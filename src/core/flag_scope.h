#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {

std::string report_flag_scope_error(const Params &params, Way way);

std::string bake_flag_scope_error(const Params &params, Way way);
std::string dump_bones_flag_scope_error(const Params &params, Way way);
std::string physics_probe_flag_scope_error(const Params &params, Way way);

std::string physics_selftest_profile_warning(const Params &params);

}
