#pragma once

#include "eval/math.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   标记的尺寸是逻辑像素：它跟着窗口的缩放走，不跟着相机远近走。一根骨只有一个标记，三层同心——外描边、
//   一圈空隙、中间那块实心。拾取量的是外半径，于是"画多大"与"点多大"是同一个数。
constexpr float kOuterRadiusLogicalPixels = 7.5f;
constexpr float kStrokeLogicalPixels = 2.0f;
constexpr float kGapLogicalPixels = 2.0f;
constexpr float kSolidDiameterLogicalPixels = 7.0f;
constexpr float kBoneLineWidthLogicalPixels = 1.0f;
//   锥口的两点沿垂直于父→子方向各偏外半径，于是锥口宽 = 外径；没有子骨可连时那对线沿这根骨的轴悬在
//   这个长度处。
constexpr float kConeTipLengthLogicalPixels = 25.0f;

//   四族颜色（sRGB 0..1，与参考图同一组数）：普通、选中、选中骨线、IK。骨线与标记的红是两支，不合并。
constexpr float kPlainColour[3] = {100.0f / 255.0f, 100.0f / 255.0f, 230.0f / 255.0f};
constexpr float kSelectedColour[3] = {237.0f / 255.0f, 20.0f / 255.0f, 91.0f / 255.0f};
constexpr float kSelectedLineColour[3] = {255.0f / 255.0f, 50.0f / 255.0f, 50.0f / 255.0f};
constexpr float kIkColour[3] = {255.0f / 255.0f, 155.0f / 255.0f, 0.0f / 255.0f};

//   形状只有一档：能平移的骨是方，不能平移的是圆；两者都在屏幕平面上，所以形状本身就是那个多边形。
enum class BoneMarkerShape { Circle, Square };
constexpr BoneMarkerShape marker_shape_of(bool movable) {
    return movable ? BoneMarkerShape::Square : BoneMarkerShape::Circle;
}

//   这一层只留一条荒唐值上界：超过它的骨架不是"这一层装不下"，是这个模型坏了。
constexpr std::size_t kAbsurdBoneCount = 65536;

//   一句被拒的叠加层：点名骨数、这一层、与那条上界，并且说清是谁坏了。
inline std::string bone_overlay_refusal(std::size_t bones) {
    if (bones <= kAbsurdBoneCount)
        return std::string();
    return "the bone overlay was not drawn: this model has " + std::to_string(bones) + " bones to mark, past the " +
           std::to_string(kAbsurdBoneCount) +
           " this layer will ever draw at once; this model is broken, not the layer too small";
}

//   一根骨交给绘制处的那几格：头位置、朝子骨的那一点（没有子骨时只有轴）、能不能平移、IK 两档。
struct BoneOverlayBoneFacts {
    //   骨架里的号：拾取、选中组与"主选中是哪一根"读的都是这同一个号。
    int bone = -1;
    Vec3 head;
    Vec3 child_head;
    bool has_child = false;
    Vec3 axis;
    bool movable = false;
    bool ik_bone = false;
    bool ik_link = false;
};

//   一层的事实：每根骨的那几格，加上整组的一份（哪几根标成选中、主选中是哪一根）与本拍自己数出来的那几格。
struct BoneOverlayFacts {
    std::vector<BoneOverlayBoneFacts> bones;
    //   整组选中里被画出来的那几个号：被滤掉的骨不在这一层，也不算标成选中。
    std::vector<int> selected;
    int main = -1;
    int drawn = 0;
    int filtered = 0;
    int circles = 0;
    int squares = 0;
    int solids = 0;
    int cone_lines = 0;
    int ik_fills = 0;
    int ik_bones = 0;
    int ik_links = 0;
    //   非空 = 这一层被拒了（只有那条荒唐值上界会写这一格）。
    std::string refusal;
};

//   交给绘制处的这一批事实：装配在交出场景之后、渲染器入口之前把它放进来，离屏那一帧从这一格取走
//   （RenderRequest 不带这一层，绘制处也没有第二个来源）。窗口那一侧的视口读它自己手上那一批。
void hand_the_bone_overlay_facts(const BoneOverlayFacts &facts);
const BoneOverlayFacts &the_handed_bone_overlay_facts();

} // namespace mmdm
