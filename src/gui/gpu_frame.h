#pragma once

#include "cpu_render/renderer.h"

#include <string>

namespace mmdm {
namespace gui {

//   一张离屏图：自己建设备与渲染目标，画的是 gui/render_core 那一份画法，回读成 RGBA8 交回去。
cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request);

//   空串 = 此刻画得出来；非空 = 一句具名理由（真的建一次设备，不看属性）。
std::string the_gpu_cannot_draw_now();

} // namespace gui
} // namespace mmdm
