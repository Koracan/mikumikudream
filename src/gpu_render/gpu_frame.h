#pragma once

#include "cpu_render/renderer.h"

#include <functional>
#include <string>

namespace mmdm {
namespace gui {

class OffscreenFrame;

//   一张离屏图：画的是 gpu_render/render_core 那一份画法，回读成 RGBA8 交回去。设备不是这里建的，也不是这里放的：
//   它由这一跑的前端持有（一扇窗口一台），front end 把自己那一格装进来，渲染器表是函数表，挂不住设备。
//   空 = 这一跑的前端没有那一台（命令行那一版就是），于是"此刻画不出来"有一句实话。
using OffscreenFrameProvider = std::function<OffscreenFrame *()>;
void set_the_offscreen_frame_provider(OffscreenFrameProvider provider);
OffscreenFrame *the_offscreen_frame_in_hand();

//   一帧离屏图。骨骼叠加层的事实随 RenderRequest 走（它是装配交出来的那一批的一部分）。
cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request);

//   空串 = 此刻画得出来；非空 = 一句具名理由（真的建一次设备，不看属性）。
std::string the_gpu_cannot_draw_now();

}
}
