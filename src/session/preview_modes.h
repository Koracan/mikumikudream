#pragma once

#include "operators/session_state.h"   // 两个预览名字（它们是会话状态那一格的两个取值）

#include <string>

// 预览模式的两个名字，以及"这一会话缺省跑哪一份"的那一条规则。
//
// 两个名字的**定义在算子层**（operators/session_state.h）：它们是会话状态里那一格的两个取值，
// 而算子层持着会话 —— 会话上那些动作的声明表、入口参数表（gui/entries.cpp、param_groups.cpp）与这一层
// 引的都是那一份。这里只把它们搬到 gui 这个名字下（上面那两行 using），不另立一份。
//
// 这一份头本身不引 Qt："这一会话缺省跑哪一份"是个与窗口有关的事实，而两个名字与 Qt 无关 ——
// 入口参数表与声明表都要说出它们，两边引同一份，谁都不许再写一遍。

namespace mmdm {
namespace gui {

using mmdm::kPreviewExport;
using mmdm::kPreviewRealTime;

// 这一会话缺省跑哪一份预览：有真窗口**且**这个平台真的画得出来 ⇒ 实时预览，否则 ⇒ 导出预览。
// 没有真窗口的会话（离屏 / 数据路径）因此与从前逐字节相同 —— 那条路上的既有判据一个数都不用改。
std::string default_preview_name(bool real_window_that_can_draw);

}  // namespace gui
}  // namespace mmdm
