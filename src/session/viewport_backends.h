#pragma once

//   渲染后端的**接受集合**：这一版认得哪几个名字，只有这一份。
//
//   为什么它住在会话库（一个不链 Qt 的库）而不是界面层：读它的有两个读者，而它们分居两层。
//   * 界面层（gui/entries.cpp 的 --backend 那句帮助、gui/viewport_cli.cpp 的具名拒绝、
//     gui/viewport_rhi.cpp 的"名字 -> QRhiWidget::Api"映射）—— 它要**画**，所以要那份映射；
//   * 算子层（session/viewport_dump_operator.cpp）—— 它**一个像素都不画**，但它照样要按同一份
//     集合拒绝一个拼错的名字（那条读数从前是窗口程序的一条内部入口，拒绝的语义随它一起搬过来）。
//   这份名单是**名字**（几串文本），不是渲染逻辑：谁把哪几个名字映射到 QRhi 的哪几个 API 仍然只有
//   界面层那一处（gui/viewport_rhi.cpp 的 rhi_api_for_name）。名字在这里、映射在那里，一条事实一处。
//
//   从前它住在 gui/viewport_rhi.cpp 的一行字面量里，于是命令行那个程序（不链界面层）就"看不见
//   这一版接受哪几个名字"—— 那正是这条算子的 --backend 判决要读的东西。搬到这一层之后，界面层那份
//   声明（gui/rhi_names.h）成了一个薄壳，两层的读者读的仍是同一个符号。
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

const std::vector<std::string>& rhi_names();

}  // namespace gui
}  // namespace mmdm
