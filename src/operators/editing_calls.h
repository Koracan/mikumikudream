#pragma once

#include "core/key_types.h"
#include "core/physics_profile.h"
#include "eval/camera_components.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "operators/answer.h"
#include "operators/gesture_writes.h"
#include "operators/text_lists.h"
#include "session/selection.h"

#include <array>
#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

std::string editing_draft_curve_help();
std::string editing_preroll_curve_help();
std::vector<std::string> editing_preroll_seeds();

struct BoneCurves {
    std::array<std::optional<std::array<double, 4>>, kBoneCurveChannelCount> channels;
    auto &operator[](BoneCurveChannel channel) { return channels[static_cast<std::size_t>(channel)]; }
    const auto &operator[](BoneCurveChannel channel) const { return channels[static_cast<std::size_t>(channel)]; }
};

}
}
