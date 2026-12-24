module;
#include "core/display_options.h"

#include <string>
#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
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

std::string TimelineFrameIdentity::text() const {
    return TextBuilder()
        .literal("frame:")
        .integer(frame)
        .literal("/start:")
        .integer(start_frame)
        .literal("/preview:")
        .literal(preview)
        .literal("/view:")
        .literal(view.hex())
        .literal("/open:")
        .integer(sequence)
        .literal("/edit:")
        .literal(edit_version.hex())
        .literal("/bones:")
        .integer(static_cast<long long>(bones))
        .literal("/vertices:")
        .integer(static_cast<long long>(vertices))
        .take();
}

} // namespace values
}
