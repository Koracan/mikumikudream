#include "session/bone_overlay.h"

#include "core/env.h"

#include <cstring>

namespace mmdm {
namespace session {
namespace {

//   一次一帧：装出场景的那一侧放进来，画这一帧的那一侧取走，同一条线程上一前一后。
BoneOverlayFacts g_handed_facts;

} // namespace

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

void hand_the_bone_overlay_facts(const BoneOverlayFacts &facts) { g_handed_facts = facts; }

const BoneOverlayFacts &the_handed_bone_overlay_facts() { return g_handed_facts; }

} // namespace session
} // namespace mmdm
