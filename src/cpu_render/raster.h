#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "eval/math.h"

#include <vector>

namespace mmdm {
namespace cpu_render {

// 世界坐标的一条线段。网格与坐标轴的线段只在这一处生成。
struct OverlaySegment {
    Vec3 from;
    Vec3 to;
    float colour[3];
};

std::vector<OverlaySegment> overlay_segments(const DisplayOptions &display);

// 三角形加深度缓冲，无背面剔除，两面 lambert，无多重采样；叠加层同样开深度测试。
RenderImage raster_the_frame(const RenderRequest &request);

}  // namespace cpu_render
}  // namespace mmdm
