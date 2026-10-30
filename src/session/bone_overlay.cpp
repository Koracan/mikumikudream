#include "session/bone_overlay.h"

#include "core/env.h"

#include <cstring>

namespace mmdm {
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

bool cross_markers_dropped_by_injection(std::string *warn_line) {
    const char *text = mmdm::environment("MMDM_OVERLAY_SKIP_CROSSES");
    const bool dropped = (text != nullptr && std::strcmp(text, "1") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (dropped) {
            *warn_line =
                "[WARN] overlay: $MMDM_OVERLAY_SKIP_CROSSES=1 is injected: a bone that wrote down a fixed axis is"
                " drawn and counted as if it had none (a centre solid, no cross), so 'a fixed axis has its own"
                " mark' must go red in the reading and in the pixels. This is a TEST INJECTION, not a normal path.";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] overlay: $MMDM_OVERLAY_SKIP_CROSSES='") + text +
                         "' is not recognised (only '1' is); treated as NOT injected - a mistyped injection must"
                         " never take effect silently.";
        }
    }
    return dropped;
}

bool expand_every_draw_by_injection(std::string *warn_line) {
    const char *text = mmdm::environment("MMDM_OVERLAY_EXPAND_EVERY_DRAW");
    const bool expanded = (text != nullptr && std::strcmp(text, "1") == 0);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (expanded) {
            *warn_line =
                "[WARN] overlay: $MMDM_OVERLAY_EXPAND_EVERY_DRAW=1 is injected: the layer expands its whole template"
                " into one vertex stream on the CPU on every draw instead of uploading one record per bone, so 'a"
                " beat whose inputs did not change rebuilds nothing' must go red in the reading (the triangles"
                " themselves are the same ones, byte for byte). This is a TEST INJECTION, not a normal path.";
        } else if (text != nullptr && *text != '\0') {
            *warn_line = std::string("[WARN] overlay: $MMDM_OVERLAY_EXPAND_EVERY_DRAW='") + text +
                         "' is not recognised (only '1' is); treated as NOT injected - a mistyped injection must"
                         " never take effect silently.";
        }
    }
    return expanded;
}

void hand_the_bone_overlay_facts(const BoneOverlayFacts &facts) { g_handed_facts = facts; }

const BoneOverlayFacts &the_handed_bone_overlay_facts() { return g_handed_facts; }

} // namespace mmdm
