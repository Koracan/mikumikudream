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
//   会话来源 session_source_params：会话是从哪儿来的 —— 模型、动作、工程装载、profile、子步、
//     起止帧、约束图、帧缓存、画面宽高比。时间轴、手柄、视口三族共用这一份（同义、同默认值）。
//   请求序列 scrub_params / play_params：这一次要走哪一串帧请求（擦洗 / 顺序播放）。
//   输出 output_params：这一次要把会话写成什么 —— 工程文件、动作字节、约束图文本。
//   视口 viewport_params：装配与拾取用的那一对画面宽高（手柄与视口两族是同一个意思、同一对数）。
const std::vector<EntryParam>& session_source_params();
const std::vector<EntryParam>& scrub_params();
const std::vector<EntryParam>& play_params();
const std::vector<EntryParam>& output_params();
const std::vector<EntryParam>& viewport_params();

// 会话来源那组的参数名（判据与派发都要按名字问这一份，不许手抄第二份名单）。
const std::vector<std::string>& session_source_names();

// 帮助里那一段「还没迁成入口的那几族仍然按 flag 收」的行：名字与含义从上面那一份声明渲染，
// still_plain_flags 只是「还有哪个族按 flag 收它」这一个事实（那几族各自迁走后它变短到空）。
std::string session_source_flag_lines(const std::vector<std::string>& still_plain_flags);

// 把「入口自己那几项」与若干份参数组按声明顺序拼成一张参数表。
template <typename... Rest>
std::vector<EntryParam> entry_params(std::initializer_list<EntryParam> own, Rest... groups)
{
    std::vector<EntryParam> all(own);
    (all.insert(all.end(), groups.begin(), groups.end()), ...);
    return all;
}

}  // namespace gui
}  // namespace mmdm
