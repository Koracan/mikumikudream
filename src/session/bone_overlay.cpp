module;

#include "core/env.h"

module mmdm.gizmo;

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
