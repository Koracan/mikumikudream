#pragma once

#include "cpu_render/display_options.h"
#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {
namespace render {

//   render_frame 的并集参数表（唯一一份，两半都读它）。哪个参数在哪条路上真的被履行，由参数自己的
//   ways 那一格说：框架那句"这个参数属于另一条路"读的就是它。
std::vector<OperatorParam> render_frame_params();

//   那条算子的一句人话：两半的 summary 必须逐字相同（安装期会判），所以它同样只有一份。
extern const char *const kRenderFrameSummary;

//   两句答案共用的形状：一条答案的人读那一行（路径 / 字节数 / 摘要 / 尺寸 / 谁画的）与人读那一句里的
//   字段拼法。两半逐字同形，所以它只有一份 —— 两条路各拼一份，读的人就得学会两套。
struct FrameImageOutcome;
std::string render_frame_answer_line(const FrameImageOutcome &outcome);

//   显示声明那三个开关（gizmo / grid / axes）那一段：值由开关那个类型读（core/switch.h）。
//   空串 = 认了（*out 写好了）；非空 = **一句**具名理由（这一句就是那一次拒绝的全部说法）。
std::string render_frame_display_options(const Params &params, cpu_render::DisplayOptions *out);

//   --bones 不在显示声明里：它问的是这一跑要不要求骨骼叠加层，而画得了它的只有 gpu 渲染器。
//   renderer 是这一跑点名（或缺省）的渲染器名；*asked 是读了之后那一格自己的值（认了才写）。
//   空串 = 认了；非空 = **一句**具名理由。
std::string render_frame_bones(const Params &params, const std::string &renderer, bool *asked);

} // namespace render
} // namespace mmdm
