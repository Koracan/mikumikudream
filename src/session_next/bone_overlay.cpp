#include "session_next/bone_overlay.h"

#include "core/env.h"

#include <cstring>

namespace mmdm {
namespace values {

const char *marker_shape_name(BoneMarkerShape shape) {
    switch (shape) {
    case BoneMarkerShape::Square:
        return "square";
    case BoneMarkerShape::Diamond:
        return "diamond";
    case BoneMarkerShape::Circle:
        break;
    }
    return "circle";
}

} // namespace values
} // namespace mmdm
