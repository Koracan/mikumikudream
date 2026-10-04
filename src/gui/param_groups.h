#pragma once

#include "gui/entries.h"

#include <initializer_list>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 一条**参数组** = 若干入口共享的一组参数，一个名字一个含义一个默认值。
//
// 声明只有这一份（本目录的 param_groups.cpp）：入口把它拼进自己的参数表，帮助渲染与 argv 解析
// 都只读**拼出来的那张表**。于是「同一个名字在另一个入口里是另一个意思、另一个默认值」这件事在结构上
// 不可能发生 —— 判据只需要把几张拼出来的表逐字比一遍，不需要相信任何一份散文。
//
//   **会话来源**分三层，分层的依据只有一条：**哪一族真的实现了它**（不是按名字分组，也不是按
//   哪个族先解析）。拼了某一层的入口渲染出来的那几行逐字相同；一层都不拼的族在 tests/test_89 的
//   NOT_A_TIER 里逐个点名并写清理由，于是「为什么它没有这一项」也是被看着的清单，不是记忆。
//     session_source_params  三族（时间轴 / 脚本 / 视口 / 手柄）都实现：几何、动作、起始帧。
//     session_range_params   时间轴 / 脚本 / 手柄那三族实现（视口只看一帧：没有末帧，也没有物理）。
//     session_load_params    只有时间轴 / 脚本那一族实现（工程装载、帧缓存、相机宽高比）。
//   声明里**没有**「这个入口可不可以没有它」：必填是每个入口自己的事实，由那个入口在取值期点名
//   拒绝（见 gui/viewport_cli.cpp），不是一个所有族共用的 bool —— 那会把「这个入口没有模型就跑不了」
//   这条真实事实藏进一句共同的措辞里。
//   请求序列 scrub_params / play_params：这一次要走哪一串帧请求（擦洗 / 顺序播放）。
//   输出 output_params：这一次要把会话写成什么 —— 工程文件、动作字节、约束图文本。
//   视口 viewport_params：装配与拾取用的那一对画面宽高（手柄与视口两族是同一个意思、同一对数）。
const std::vector<EntryParam>& session_source_params();
const std::vector<EntryParam>& session_range_params();
const std::vector<EntryParam>& session_load_params();
const std::vector<EntryParam>& scrub_params();
const std::vector<EntryParam>& play_params();
const std::vector<EntryParam>& output_params();
const std::vector<EntryParam>& viewport_params();

// 把「入口自己那几项」与若干份参数组按声明顺序拼成一张参数表。参数组之间不重叠（重叠会让同一行
// 渲染两次），所以哪一族接哪几层就是「它接哪几层」。
//
//   **某一层里的那一项**（member_param）：给「只实现了某一层里的一项」的族用 —— 窗口探针实现了
//   --profile，没实现同一层的 substeps / end / ik-graph，所以它接不了整层；但它**实现的那一项**
//   不许自己抄一句话：member_param 返回的就是那份共享声明里的那一行（名字、吃不吃值、必填、
//   那句话一个字都不在调用点重写）。「必填 / 名称 / 帮助句」因此在**每一个**声明它的入口里
//   逐字相同；能被豁免的只有「整层」，豁免要写理由。
EntryParam member_param(const std::string& tier, const std::string& member);

template <typename... Rest>
std::vector<EntryParam> entry_params(std::initializer_list<EntryParam> own, Rest... groups)
{
    std::vector<EntryParam> all(own);
    (all.insert(all.end(), groups.begin(), groups.end()), ...);
    return all;
}

}  // namespace gui
}  // namespace mmdm
