module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include "core/switch.h"
#include <algorithm>
#include <optional>
#include <string>
#include <vector>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include <utility>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

const char *param_type_name(ParamType type) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Texts:
        return "texts";
    case ParamType::TextGroups:
        return "groups";
    case ParamType::Integer:
        return "integer";
    case ParamType::Number:
        return "number";
    case ParamType::Switch:
        return switch_type_name();
    case ParamType::Numbers:
        return "numbers";
    case ParamType::ChannelCurves:
        return "curves";
    case ParamType::PoseGroups:
        return "poses";
    }
    return "text";
}

bool is_a_promised_name(std::string_view name) { return !name.empty() && name.front() != '_'; }

}
}
