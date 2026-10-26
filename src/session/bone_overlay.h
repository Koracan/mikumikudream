#pragma once

namespace mmdm {
namespace gui {
namespace bone_overlay {

// 标记的尺寸是逻辑像素：它跟着窗口的缩放走，不跟着相机远近走。一根骨只有一个标记，三层同心——外描边、
// 一圈空隙、中间那块实心。拾取量的是外半径，于是"画多大"与"点多大"是同一个数。
constexpr float kOuterRadiusLogicalPixels = 7.5f;
constexpr float kStrokeLogicalPixels = 2.0f;
constexpr float kGapLogicalPixels = 2.0f;
constexpr float kSolidDiameterLogicalPixels = 7.0f;
constexpr float kBoneLineWidthLogicalPixels = 1.0f;

} // namespace bone_overlay
} // namespace gui
} // namespace mmdm
