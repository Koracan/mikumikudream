#include "cpu_render/bone_overlay.h"
#include "cpu_render/bone_marker.h"

#include <cmath>
#include <string>

namespace mmdm {
namespace cpu_render {
namespace {

void add_segment(std::vector<OverlaySegment> *segments, const Vec3 &from, const Vec3 &to, const float *colour) {
    OverlaySegment segment;
    segment.from = from;
    segment.to = to;
    segment.colour[0] = colour[0];
    segment.colour[1] = colour[1];
    segment.colour[2] = colour[2];
    segments->push_back(segment);
}

//   关节标记：不可平移的骨画圆圈，可平移的画方框；轮廓只从 bone_marker.h 那一处来。
void add_joint_marker(std::vector<OverlaySegment> *segments, const Vec3 &at, float radius, bool movable,
                      const BoneOverlayRequest &request, const float *colour) {
    Vec3 points[kBoneMarkerCircleVertices];
    const std::size_t count = bone_marker_vertex_count(movable);
    bone_marker_outline(at, radius, movable, request.camera_right, request.camera_up, points);
    for (std::size_t at_corner = 0; at_corner < count; at_corner++)
        add_segment(segments, points[at_corner], points[(at_corner + 1) % count], colour);
}

// IK 目标那一个叉：两条对角线也在相机平面里，于是它既不是圆圈也不是方框，任何视角下都还认得出是个标记。
void add_target_marker(std::vector<OverlaySegment> *segments, const Vec3 &at, float radius,
                       const BoneOverlayRequest &request, const float *colour) {
    const float reach = radius * kBoneTargetDiagonal;
    add_segment(segments, bone_marker_point(at, request.camera_right, request.camera_up, reach, 1.0f, 1.0f),
                bone_marker_point(at, request.camera_right, request.camera_up, reach, -1.0f, -1.0f), colour);
    add_segment(segments, bone_marker_point(at, request.camera_right, request.camera_up, reach, 1.0f, -1.0f),
                bone_marker_point(at, request.camera_right, request.camera_up, reach, -1.0f, 1.0f), colour);
}

bool the_target_is_inside(const BoneOverlayRequest &request, int target) {
    return target >= 0 && static_cast<std::size_t>(target) < request.count;
}

//   标成选中的那一组：越界的那几个是别的一条骨架的号，这一层里没有它们，于是不算。
std::vector<int> the_selected_group(const BoneOverlayRequest &request) {
    std::vector<int> group;
    for (std::size_t at = 0; at < request.selected_count; at++) {
        const int index = request.selected[at];
        if (the_target_is_inside(request, index))
            group.push_back(index);
    }
    return group;
}

constexpr std::size_t kTargetSegments = 2;

} // namespace

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request) {
    BoneOverlay overlay;
    overlay.budget = kMaxBoneOverlayVertices;
    if (request.bones == nullptr || request.count == 0)
        return overlay;
    const std::vector<int> selected = the_selected_group(request);
    overlay.selected = selected.size();
    overlay.main_selected = the_target_is_inside(request, request.main_selected) ? request.main_selected : -1;
    std::size_t segments = 0;
    for (std::size_t at = 0; at < request.count; at++) {
        segments += bone_marker_vertex_count(request.bones[at].movable);
        if (request.bones[at].movable)
            overlay.squares += 1;
        else
            overlay.circles += 1;
        if (request.bones[at].has_ik)
            segments += kTargetSegments;
    }
    for (const int index : selected)
        segments += bone_marker_vertex_count(request.bones[index].movable);
    if (overlay.main_selected >= 0)
        segments += bone_marker_vertex_count(request.bones[overlay.main_selected].movable);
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
        add_joint_marker(&overlay.segments, bone.joint, bone_marker_radius(BoneMarkerTier::Normal), bone.movable,
                         request, kBoneJointColour);
        // IK 目标画在目标骨身上；目标没给（-1）就落在这一根骨自己身上，于是"这根骨带着 IK"仍是一眼可见的。
        if (bone.has_ik) {
            const Vec3 at_joint =
                the_target_is_inside(request, bone.ik_target) ? request.bones[bone.ik_target].joint : bone.joint;
            add_target_marker(&overlay.segments, at_joint, bone_marker_radius(BoneMarkerTier::Normal), request,
                              kBoneIkTargetColour);
        }
    }
    //   整组选中的骨：同一档颜色，比普通标记大一圈（同一个半径上会与普通标记那条线重合）。
    for (const int index : selected) {
        const BoneOverlayBone &bone = request.bones[index];
        add_joint_marker(&overlay.segments, bone.joint, bone_marker_radius(BoneMarkerTier::Selected), bone.movable,
                         request, kBoneSelectedColour);
    }
    //   主选中那一根：还是这一档颜色，再大一圈。
    if (overlay.main_selected >= 0) {
        const BoneOverlayBone &bone = request.bones[overlay.main_selected];
        add_joint_marker(&overlay.segments, bone.joint, bone_marker_radius(BoneMarkerTier::Main), bone.movable, request,
                         kBoneSelectedColour);
    }
    overlay.vertices = overlay.segments.size() * 2;
    return overlay;
}

} // namespace cpu_render
} // namespace mmdm
