#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "eval/math.h"

#include <vector>

namespace mmdm {
namespace cpu_render {

// 世界坐标的一条线段。网格与坐标轴的线段只在这一处生成。
std::vector<LineSegment> overlay_segments(const DisplayOptions &display);

// 这一族线段（网格与坐标轴）的身份：只有这两个开关在里面。没变就留着上一拍那一份线，变了才重建。
std::size_t world_line_identity_of(const DisplayOptions &display);

// 三角形加深度缓冲，无背面剔除，两面 lambert，无多重采样；网格与坐标轴开深度测试。
RenderImage raster_the_frame(const RenderRequest &request);

} // namespace cpu_render
} // namespace mmdm
