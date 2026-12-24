module;

#include "core/env.h"
#include <cstring>
#include <cstddef>
#include <string>
#include <vector>
#include "core/camera.h"
#include "core/gesture_override.h"
#include <array>

module mmdm.gizmo;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.eval;
import mmdm.math;
import mmdm.model;
import mmdm.motion;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace values {

const char *marker_shape_name(BoneMarkerShape shape) {
    switch (shape) {
    case BoneMarkerShape::Square:
        return "square";
    case BoneMarkerShape::Circle:
        break;
    }
    return "circle";
}

} // namespace values
} // namespace mmdm
