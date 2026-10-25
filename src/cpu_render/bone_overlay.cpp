#include "cpu_render/bone_overlay.h"
#include "cpu_render/bone_marker.h"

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

void add_the_outline(std::vector<OverlaySegment> *segments, const BoneOverlayBone &bone, float radius,
                     const BoneOverlayRequest &request, const float *colour) {
    Vec3 points[kBoneMarkerCircleVertices];
    const std::size_t count = bone_marker_outline_segments(bone.movable);
    bone_marker_outline(bone.joint, radius, bone.movable, request.camera_right, request.camera_up, points);
    for (std::size_t at_corner = 0; at_corner < count; at_corner++)
        add_segment(segments, points[at_corner], points[(at_corner + 1) % count], colour);
}

//   中间那块实心：不可平移的骨是一块圆盘，能平移的骨是一块方块。
void add_the_solid(std::vector<OverlaySegment> *segments, const BoneOverlayBone &bone,
                   const BoneOverlayRequest &request, const float *colour) {
    if (!(bone.inner_radius > 0.0f))
        return;
    if (bone.movable) {
        Vec3 rows[2 * kBoneSolidFillRows];
        bone_marker_solid_square(bone.joint, bone.inner_radius, request.camera_right, request.camera_up, rows);
        for (int at = 0; at < kBoneSolidFillRows; at++)
            add_segment(segments, rows[2 * at], rows[2 * at + 1], colour);
        return;
    }
    Vec3 rays[2 * kBoneMarkerDotDiameters];
    bone_marker_disc(bone.joint, bone.inner_radius, request.camera_right, request.camera_up, rays);
    for (int at = 0; at < kBoneMarkerDotDiameters; at++)
        add_segment(segments, rays[2 * at], rays[2 * at + 1], colour);
}

//  一根骨的标记：外描边、一圈空隙、中间那块实心。颜色只分"在不在选中组里"，形状与尺寸与它无关。
void add_joint_marker(std::vector<OverlaySegment> *segments, const BoneOverlayBone &bone,
                      const BoneOverlayRequest &request, const float *colour) {
    for (int at = 0; at < kBoneMarkerStrokeOutlines; at++) {
        const float radius = bone.marker_radius -
                             bone.stroke * static_cast<float>(at) / static_cast<float>(kBoneMarkerStrokeOutlines - 1);
        add_the_outline(segments, bone, radius, request, colour);
    }
    add_the_solid(segments, bone, request, colour);
}

//  带 IK 那根骨：外描边与中间那块实心之间那条空隙填黄。IK 与"只是能平移"的分别只有它，方块本身还是
//  标记那一族的颜色。
void add_the_ik_gap(std::vector<OverlaySegment> *segments, const BoneOverlayBone &bone,
                    const BoneOverlayRequest &request) {
    Vec3 rows[2 * kBoneMarkerGapSegments];
    bone_marker_gap_fill(bone.joint, bone.marker_radius - bone.stroke, bone.inner_radius, request.camera_right,
                         request.camera_up, rows);
    for (int at = 0; at < kBoneMarkerGapSegments; at++)
        add_segment(segments, rows[2 * at], rows[2 * at + 1], kBoneIkFillColour);
}

bool the_direction_is_drawable(const BoneOverlayBone &bone) {
    const float length =
        bone.direction.x * bone.direction.x + bone.direction.y * bone.direction.y + bone.direction.z * bone.direction.z;
    return length > 0.0f && bone.line_length > 0.0f;
}

//  朝子骨那条骨线：从轮廓边上出去，长度是装配按像素换出来的世界长度。它一直是那一族的蓝：参考图里
//  选中那一根旁边的链线也不跟着变红，于是"哪一根被选中"只由那个标记自己说。
void add_direction(std::vector<OverlaySegment> *segments, const BoneOverlayBone &bone) {
    add_segment(segments, bone.joint + bone.direction * bone.marker_radius,
                bone.joint + bone.direction * (bone.marker_radius + bone.line_length), kBoneJointColour);
}

bool the_bone_is_inside(const BoneOverlayRequest &request, int index) {
    return index >= 0 && static_cast<std::size_t>(index) < request.count;
}

//   标成选中的那一组：越界的那几个是别的一条骨架的号，这一层里没有它们，于是不算。
std::vector<int> the_selected_group(const BoneOverlayRequest &request) {
    std::vector<int> group;
    for (std::size_t at = 0; at < request.selected_count; at++) {
        const int index = request.selected[at];
        if (the_bone_is_inside(request, index))
            group.push_back(index);
    }
    return group;
}

std::size_t segments_of_one_marker(const BoneOverlayBone &bone) {
    std::size_t segments = bone_marker_stroke_segments(bone.movable) + 1; // 两圈描边 + 那条骨线
    segments +=
        bone.movable ? static_cast<std::size_t>(kBoneSolidFillRows) : static_cast<std::size_t>(kBoneMarkerDotDiameters);
    if (bone.ik)
        segments += static_cast<std::size_t>(kBoneMarkerGapSegments);
    return segments;
}

} // namespace

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request) {
    BoneOverlay overlay;
    overlay.budget = kMaxBoneOverlayVertices;
    overlay.chord_ratio = bone_marker_circle_chord_ratio();
    if (request.bones == nullptr || request.count == 0)
        return overlay;
    const std::vector<int> selected = the_selected_group(request);
    overlay.selected = selected.size();
    std::vector<bool> is_selected(request.count, false);
    for (const int index : selected)
        is_selected[static_cast<std::size_t>(index)] = true;
    std::size_t segments = 0;
    for (std::size_t at = 0; at < request.count; at++) {
        segments += segments_of_one_marker(request.bones[at]);
        if (request.bones[at].movable)
            overlay.squares += 1;
        else
            overlay.circles += 1;
    }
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
        //   关节在相机背后的那一根没有屏幕尺寸，于是它连标记都没有：画出来会跑到别处去。
        if (!(bone.marker_radius > 0.0f))
            continue;
        const float *colour = is_selected[at] ? kBoneSelectedColour : kBoneJointColour;
        add_joint_marker(&overlay.segments, bone, request, colour);
        overlay.solids += 1;
        if (bone.ik) {
            add_the_ik_gap(&overlay.segments, bone, request);
            overlay.ik_fills += 1;
        }
        if (the_direction_is_drawable(bone)) {
            add_direction(&overlay.segments, bone);
            overlay.directions += 1;
        }
    }
    overlay.vertices = overlay.segments.size() * 2;
    return overlay;
}

} // namespace cpu_render
} // namespace mmdm
