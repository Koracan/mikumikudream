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

// 骨骼叠加层的三个颜色：关节、IK 目标、选中的那一档。三格都不与坐标轴那三格同色：
// 叠加层关掉时画面里还剩什么，读的人要说得清。
constexpr float kBoneJointColour[3] = {0.20f, 0.95f, 0.95f};
constexpr float kBoneIkTargetColour[3] = {1.00f, 0.85f, 0.20f};
constexpr float kBoneSelectedColour[3] = {1.00f, 0.15f, 0.85f};

// 关节标记是画在相机平面里的圆或方，它到关节有多远（MMD 单位，一单位约 8cm）：整组选中的骨比普通标记
// 大一圈，主选中那一根再大一圈，于是它在整组里认得出是哪一根。
constexpr float kBoneJointRadius = 0.4f;
constexpr float kBoneSelectedRadius = 0.6f;
constexpr float kBoneMainRadius = 1.0f;

// 骨骼叠加层这一条线层的顶点上限：一份两百多根骨、几乎每根都画的骨架（圆圈十二段、方框四段）
// 连它的三分之一都用不到，而七百根全是圆圈的骨架进不来 —— 进不来时整层按名拒绝，不画一半。
constexpr std::size_t kMaxBoneOverlayVertices = 16384;

struct DisplayOptions {
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
    // 缺省关：这一层不是场景里的几何，而是画在它上面的一层读数；要它的人点名，一帧的缺省画面里没有它。
    bool bones = false;
};

} // namespace cpu_render
} // namespace mmdm
