#pragma once

#include "session/session_state.h"   // 两个预览名字（它们是会话状态那一格的两个取值）

#include <string>

// 预览模式的两个名字：**定义在会话那一层**（session/session_state.h）—— 它们是会话状态里那一格的
// 两个取值，而那一份形状就住在会话实现这一层 —— 会话上那些动作的声明表、入口参数表
// （gui/entries.cpp、param_groups.cpp）与这一层引的都是那一份。这里只把它们搬到 gui 这个名字下
// （下面那两行 using），不另立一份。
//
// 这一份头本身不引 Qt：两个名字与 Qt 无关，而入口参数表与声明表都要说出它们，两边引同一份，
// 谁都不许再写一遍。
//
// "这一会话缺省跑哪一份"**不在这里**：它是会话自己那一格（AppSession，初值 = 导出预览），
// 真有窗口的宿主在**自己启动时**显式把它说成实时预览 —— 那条规则因此只有一处，而且会话库不链 Qt
// 也读得到它（从前这里那个按平台推的缺省已经收掉了）。

namespace mmdm {
namespace gui {

using mmdm::kPreviewExport;
using mmdm::kPreviewRealTime;

}  // namespace gui
}  // namespace mmdm
