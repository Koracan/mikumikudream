#pragma once

#include "cpu_render/renderer.h"
#include "session/bone_overlay.h"

#include <functional>
#include <string>

namespace mmdm {
namespace gui {

//   一张离屏图：自己建设备与渲染目标，画的是 gpu_render/render_core 那一份画法，回读成 RGBA8 交回去。
//   骨骼叠加层的事实是第二个参数：RenderRequest 不带这一层，它由挂上来的那一格 provider 交。
cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request,
                                                    const session::BoneOverlayFacts &bones);

//   空串 = 此刻画得出来；非空 = 一句具名理由（真的建一次设备，不看属性）。
std::string the_gpu_cannot_draw_now();

//   离屏那一帧的叠加层事实从哪来：有会话的那一侧挂上这一格，渲染器表里的那一个 lambda 取它。
//   不挂 = 这一帧的叠加层是空的（没有会话就没有这一层的事实）。
using BoneOverlayFactsProvider = std::function<session::BoneOverlayFacts()>;
void set_the_bone_overlay_facts_provider(BoneOverlayFactsProvider provider);
session::BoneOverlayFacts the_bone_overlay_facts();

} // namespace gui
} // namespace mmdm
