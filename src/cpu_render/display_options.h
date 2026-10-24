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

// 骨骼叠加层的四个颜色：关节、父子连线、IK 目标、选中的那一根。四格都不与坐标轴那三格同色：
// 叠加层关掉时画面里还剩什么，读的人要说得清。
constexpr float kBoneJointColour[3] = {0.20f, 0.95f, 0.95f};
constexpr float kBoneLinkColour[3] = {0.30f, 0.95f, 0.45f};
constexpr float kBoneIkTargetColour[3] = {1.00f, 0.55f, 0.10f};
constexpr float kBoneSelectedColour[3] = {1.00f, 0.15f, 0.85f};

// 关节那个十字三条臂各到多远（MMD 单位，一单位约 8cm）；选中的那一根画得更大，好在别的十字里认出来。
constexpr float kBoneJointHalfLength = 0.4f;
constexpr float kBoneSelectedHalfLength = 0.8f;

// 骨骼叠加层这一条线层的顶点上限：一份模型两百根骨（每根三段十字、一条连线）加几十个 IK 目标还在它
// 一半以内，而一个上万根的骨架进不来 —— 进不来时整层按名拒绝，不画一半。
constexpr std::size_t kMaxBoneOverlayVertices = 4096;

struct DisplayOptions {
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
    // 缺省关：这一层不是场景里的几何，而是画在它上面的一层读数；要它的人点名，一帧的缺省画面里没有它。
    bool bones = false;
};

} // namespace cpu_render
} // namespace mmdm
