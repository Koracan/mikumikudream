#include "cpu_render/bone_overlay.h"

#include <string>

namespace mmdm {
namespace cpu_render {
namespace {

// 关节画成十字：这一版只有一像素宽的线，没有点或球的图元，三条与轴平行的线段是它在任何视角下都还认得出
// 是一个关节的那种画法。
void add_cross(std::vector<OverlaySegment> *segments, const Vec3 &at, float half_length, const float *colour) {
    const Vec3 arms[3] = {vec3(half_length, 0.0f, 0.0f), vec3(0.0f, half_length, 0.0f), vec3(0.0f, 0.0f, half_length)};
    for (const Vec3 &arm : arms) {
        OverlaySegment segment;
        segment.from = at - arm;
        segment.to = at + arm;
        segment.colour[0] = colour[0];
        segment.colour[1] = colour[1];
        segment.colour[2] = colour[2];
        segments->push_back(segment);
    }
}

void add_link(std::vector<OverlaySegment> *segments, const Vec3 &from, const Vec3 &to, const float *colour) {
    OverlaySegment segment;
    segment.from = from;
    segment.to = to;
    segment.colour[0] = colour[0];
    segment.colour[1] = colour[1];
    segment.colour[2] = colour[2];
    segments->push_back(segment);
}

bool the_target_is_inside(const BoneOverlayRequest &request, int target) {
    return target >= 0 && static_cast<std::size_t>(target) < request.count;
}

std::size_t segments_needed(const BoneOverlayRequest &request) {
    std::size_t segments = 0;
    for (std::size_t at = 0; at < request.count; at++) {
        const BoneOverlayBone &bone = request.bones[at];
        segments += 3;
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < request.count)
            segments += 1;
        if (bone.has_ik)
            segments += 3;
    }
    if (request.selected >= 0 && static_cast<std::size_t>(request.selected) < request.count)
        segments += 3;
    return segments;
}

} // namespace

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request) {
    BoneOverlay overlay;
    overlay.budget = kMaxBoneOverlayVertices;
    if (request.bones == nullptr || request.count == 0)
        return overlay;
    const std::size_t segments = segments_needed(request);
    overlay.vertices = segments * 2;
    if (overlay.vertices > overlay.budget) {
        overlay.refusal = "bone overlay: bones " + std::to_string(request.count) + ", line vertices " +
                          std::to_string(overlay.vertices) + ", budget " + std::to_string(overlay.budget) +
                          ", nothing was drawn";
        return overlay;
    }
    overlay.segments.reserve(segments);
    for (std::size_t at = 0; at < request.count; at++) {
        const BoneOverlayBone &bone = request.bones[at];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < request.count)
            add_link(&overlay.segments, request.bones[bone.parent].joint, bone.joint, kBoneLinkColour);
        add_cross(&overlay.segments, bone.joint, kBoneJointHalfLength, kBoneJointColour);
        // IK 目标画在目标骨身上；目标没给（-1）就落在这一根骨自己身上，于是"这根骨带着 IK"仍是一眼可见的。
        if (bone.has_ik) {
            const Vec3 at_joint =
                the_target_is_inside(request, bone.ik_target) ? request.bones[bone.ik_target].joint : bone.joint;
            add_cross(&overlay.segments, at_joint, kBoneJointHalfLength, kBoneIkTargetColour);
        }
    }
    if (request.selected >= 0 && static_cast<std::size_t>(request.selected) < request.count)
        add_cross(&overlay.segments, request.bones[request.selected].joint, kBoneSelectedHalfLength,
                  kBoneSelectedColour);
    overlay.vertices = overlay.segments.size() * 2;
    return overlay;
}

} // namespace cpu_render
} // namespace mmdm
