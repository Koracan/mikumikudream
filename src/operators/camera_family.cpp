module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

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

namespace mmdm::operators {

std::string camera_interpolation_help() {
    return TextBuilder()
        .literal("the curves this call writes, as a dict of channel name to its four numbers,"
                 " each in ")
        .literal(curve_range_text())
        .literal(" in the VMD order x1,y1,x2,y2: {'rotation': [x1, y1, x2, y2]} writes that one"
                 " channel. A channel it does not name keeps the key's own curve")
        .take();
}

namespace {

VerdictWith<EditData> camera_key_set(const op::camera_set_key &params, const EditData &edit, const session::View &,
                                     const session::EditStack &) {
    return camera_key_written(params.operator_id, params, edit);
}

}

MMDM_BIND(camera_set_key, camera_key_set, nullptr, declare_nothing,
          "insert or replace one camera key of the scene's track at one frame, leaving every other camera key "
          "untouched. The camera track belongs to the scene and not to any model")

}
