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
//   固定轴那一档的叉：两条斜杠的宽度，与它们从圆心伸到哪儿——描边的内缘（外径减描边，5.5），于是叉与
//   外圈之间不留缝，中心那块实心不再画。
constexpr float kCrossStrokeLogicalPixels = 2.0f;
constexpr float kCrossReachLogicalPixels = kOuterRadiusLogicalPixels - kStrokeLogicalPixels;
constexpr float kBoneLineWidthLogicalPixels = 1.0f;
//   锥口的两点沿垂直于父→子方向各偏外半径，于是锥口宽 = 外径；没有子骨可连时那对线沿这根骨的轴悬在
//   这个长度处。
constexpr float kConeTipLengthLogicalPixels = 25.0f;

//   四族颜色（sRGB 0..1，与参考图同一组数）：普通、选中、选中骨线、IK。骨线与标记的红是两支，不合并。
constexpr float kPlainColour[3] = {100.0f / 255.0f, 100.0f / 255.0f, 230.0f / 255.0f};
constexpr float kSelectedColour[3] = {237.0f / 255.0f, 20.0f / 255.0f, 91.0f / 255.0f};
constexpr float kSelectedLineColour[3] = {255.0f / 255.0f, 50.0f / 255.0f, 50.0f / 255.0f};
constexpr float kIkColour[3] = {255.0f / 255.0f, 155.0f / 255.0f, 0.0f / 255.0f};

//   骨两档：能平移的骨是方，不能平移的是圆；两者都在屏幕平面上，所以形状本身就是那个多边形。
//   中间那块的记号另有一档：资产写下了固定轴的骨画一个叉，没写的画那块实心（session/selection.cpp 填这一位，
//   画它的仍是同一处）。控制器自成一档（菱形：转了 45 度的方）。画出来的那一处（gpu_render/render_core.cpp）
//   与点得中的那一处（session/selection.cpp）读的都是这两个函数，于是"画多大、画成什么样"与"点多大、点到什么"
//   是同一个数。
enum class BoneMarkerShape { Circle, Square, Diamond };
constexpr BoneMarkerShape marker_shape_of(bool movable) {
    return movable ? BoneMarkerShape::Square : BoneMarkerShape::Circle;
}
constexpr BoneMarkerShape kControllerMarkerShape = BoneMarkerShape::Diamond;
const char *marker_shape_name(BoneMarkerShape shape);

//   一个非骨控制器在这一层上的那一份：名字是它的身份（0029），位置是它这一帧的世界位置。
struct BoneOverlayControllerFacts {
    std::string name;
    Vec3 position;
};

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
    //   资产写下的那一根轴（PMX 的固定轴位）：它只换中间那块记号，形状仍只读能不能平移。
    bool fixed_axis = false;
    bool movable = false;
    bool ik_bone = false;
    bool ik_link = false;
};

//   一层的事实：每根骨的那几格，加上整组的一份（哪几根标成选中、主选中是哪一根）与本拍自己数出来的那几格。
struct BoneOverlayFacts {
    std::vector<BoneOverlayBoneFacts> bones;
    //   这一层上的非骨控制器：每一条控制器轨道一个标记，形状是 kControllerMarkerShape。
    std::vector<BoneOverlayControllerFacts> controllers;
    //   整组选中里被画出来的那几个号：被滤掉的骨不在这一层，也不算标成选中。
    std::vector<int> selected;
    //   选中的那一个控制器（名字；空 = 没有控制器被选中）。
    std::string selected_controller;
    int main = -1;
    int drawn = 0;
    int filtered = 0;
    int circles = 0;
    int squares = 0;
    //   画了叉的那几根（固定轴的骨）：它们没有中间那块实心，于是 crosses 与 solids 加起来才是画出来的标记数。
    int crosses = 0;
    int diamonds = 0;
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

//   反证缝：把"带固定轴的骨"那一档的叉丢掉，画与读数一起退回一块实心（拾取不受影响，它只读外半径）。
//   默认不在；注入时自己报一行，值只认 "1"。
bool cross_markers_dropped_by_injection(std::string *warn_line);

//   反证缝：把"模板加实例"退回成每 draw 在 CPU 上现展开。画出来的三角形逐字相同，换的只是这一拍
//   由谁来展开。默认不在；注入时自己报一行，值只认 "1"。
bool expand_every_draw_by_injection(std::string *warn_line);

} // namespace mmdm
