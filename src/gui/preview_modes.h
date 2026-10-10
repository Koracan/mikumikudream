#pragma once

#include <string>

// 预览模式的两个名字，以及"这一会话缺省跑哪一份"的那一条规则。
//
// 为什么单独一份 Qt 无关的头：会话命令的声明表（cli/embedded_python.cpp）与入口参数表
// （gui/entries.cpp、param_groups.cpp）都要说出这两个名字，而那一层刻意不引 Qt。常量住在
// 这里，两边引的是同一份，而不是各写一遍。

namespace mmdm {
namespace gui {

// 导出预览：世界从起始帧连续跑到你站的那一帧，逐位可复现（交付与判据读的那一份）。
constexpr const char *kPreviewExport = "export";
// 实时预览：世界带着此刻的状态继续走，不可复现（编辑时看的那一份）。
constexpr const char *kPreviewRealTime = "real-time";

// 这一会话缺省跑哪一份预览：有真窗口**且**这个平台真的画得出来 ⇒ 实时预览，否则 ⇒ 导出预览。
// 没有真窗口的会话（离屏 / 数据路径）因此与从前逐字节相同 —— 那条路上的既有判据一个数都不用改。
std::string default_preview_name(bool real_window_that_can_draw);

}  // namespace gui
}  // namespace mmdm
