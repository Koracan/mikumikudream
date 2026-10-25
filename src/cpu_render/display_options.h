#pragma once

#include <cstddef>
#include <cstdint>

namespace mmdm {
namespace cpu_render {

constexpr std::uint8_t kBackgroundRed = 63;
constexpr std::uint8_t kBackgroundGreen = 63;
constexpr std::uint8_t kBackgroundBlue = 63;

// 每一格多少单位、每一侧多少格主格。
constexpr float kGridMinorStep = 1.0f;
constexpr float kGridMajorStep = 10.0f;
constexpr int kGridMajorExtent = 50;

constexpr float kGridMinorLevel = 0.40f;
constexpr float kGridMajorLevel = 0.60f;

constexpr float kAxisXColour[3] = {0.86f, 0.18f, 0.18f};
constexpr float kAxisYColour[3] = {0.20f, 0.82f, 0.20f};
constexpr float kAxisZColour[3] = {0.22f, 0.42f, 0.95f};

// 视图旋转那一格没有轴向，单给它一个颜色；三个轴向手柄读的就是上面那三格。
constexpr float kHandleViewColour[3] = {0.95f, 0.86f, 0.32f};
// 平移手柄端点那个方块的半边（像素）。
constexpr float kHandleTipPixels = 4.0f;

// 骨骼叠加层的颜色：不在选中组里的骨一棵蓝、在选中组里的骨一棵红、带 IK 那根骨的空隙是黄的。
// 那份读数把这三组数照原样报出来，于是"这一族用的是哪一组数"只有这一处来源。
constexpr float kBoneJointColour[3] = {0.392f, 0.392f, 0.902f};
constexpr float kBoneSelectedColour[3] = {0.929f, 0.078f, 0.357f};
constexpr float kBoneIkFillColour[3] = {1.00f, 0.6078f, 0.00f};

// 标记的尺寸是逻辑像素：它跟着窗口的缩放走，不跟着相机远近走。一个标记是三层——外描边、一圈空隙、
// 中间那块实心；尺寸只有这里一处，窗口把自己的 device pixel ratio 交进来，读数据此另报一份设备像素。
constexpr float kBoneMarkerDiameterLogicalPixels = 15.0f;
constexpr float kBoneMarkerRadiusLogicalPixels = kBoneMarkerDiameterLogicalPixels * 0.5f;
constexpr float kBoneMarkerStrokeLogicalPixels = 2.0f;
constexpr float kBoneMarkerInnerRadiusLogicalPixels = 3.5f;
constexpr float kBoneMarkerDirectionLogicalPixels = 18.0f;
// 中间那块实心与 IK 那条空隙都是几条线拼出来的：各几行说在这里。
constexpr int kBoneSolidFillRows = 5;
constexpr int kBoneIkFillRows = 3;
// 标记画在相机的右轴与上轴张成的平面里，描边是一条一像素宽的线：一条边用两圈轮廓拼出它的宽度。
constexpr int kBoneMarkerStrokeOutlines = 3;

// 骨骼叠加层这一条线层的顶点上限：一份两百多根骨、几乎每根都画的骨架（圆是三十二边的两层轮廓加一块
// 实心）用掉它一半上下，而九百根全是圆圈的骨架进不来 —— 进不来时整层按名拒绝，不画一半。
constexpr std::size_t kMaxBoneOverlayVertices = 65536;

struct DisplayOptions {
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
    // 缺省关：这一层不是场景里的几何，而是画在它上面的一层读数；要它的人点名，一帧的缺省画面里没有它。
    bool bones = false;
};

} // namespace cpu_render
} // namespace mmdm
