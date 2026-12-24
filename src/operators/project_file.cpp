module;
#include "core/display_options.h"

#include <filesystem>
#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>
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

std::string project_relative_reference(const std::string &from_file, const std::string &target) {
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    const std::filesystem::path absolute = std::filesystem::absolute(target).lexically_normal();
    const std::filesystem::path relative = absolute.lexically_relative(from_dir);
    return (relative.empty() ? absolute : relative).generic_string();
}

std::string project_resolve_reference(const std::string &from_file, const std::string &reference) {
    std::filesystem::path text = std::filesystem::path(reference).lexically_normal();
    if (text.is_absolute())
        return text.make_preferred().string();
    const std::filesystem::path from_dir = std::filesystem::absolute(from_file).lexically_normal().parent_path();
    std::filesystem::path resolved = (from_dir / text).lexically_normal();
    return resolved.make_preferred().string();
}

}
}
