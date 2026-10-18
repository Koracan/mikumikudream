#include "operators/interface_layer_operators.h"

//   这个前端**没有界面层**：它组合进来的那份算子清单是**空的**。
//
//   于是截图与窗口读数这两个名字在它的注册表里**根本不在** —— 不是"在，但拒绝"：机读出口不报它们，
//   控制端口问它们得到的是注册表那一句"没有这条算子"，命令行与脚本同理。这正是这条切割线要的形状：
//   "能问什么"由这一版程序说了算，而不是由一次运行期的能力检查说了算。
//
//   组合是**编译期**的：这一份定义只链进不链 Qt 的那些目标（mmdm.exe 与那几个没有界面层的器械，
//   见 src/cli/CMakeLists.txt 与那几处 add_executable 的源文件列表）。窗口那个前端链的是 src/gui
//   那一份。与它同形的先例是控制端口那一半（src/cli/control_port_interface.cpp）：两处都是
//   "这个前端交进来的界面层那一份"，两处都只在这一个前端里编。

namespace mmdm {

std::vector<Operator> interface_layer_operators()
{
    return {};
}

}  // namespace mmdm
