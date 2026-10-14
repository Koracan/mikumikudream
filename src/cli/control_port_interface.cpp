#include "control/control_port_interface.h"

//   这个前端**没有界面层**：它组合进来的那一半是**空的**（给一个空指针，没有一张表）。
//
//   于是它的端口表里没有窗口读数 / 活控件读数 / 分相累计那三条 —— 不是"在但拒绝"，也不是一格
//   空值：派发用的是同一张组合表（control_port_declaration.cpp 的 control_port_ops()），那几条
//   连一行都没有，所以一条这样的请求得到的是"没有这条请求"那句**具名拒绝**（它顺带报出这台宿主
//   服务哪些请求）。机读出口也不报第二张表（缺席就是"没有这一层"，不是一张空表）。
//
//   组合是**编译期**的：这一份定义只链进那个不链 Qt 的前端（src/cli/CMakeLists.txt），窗口那个
//   前端链的是 src/gui 那一份。所以"这台宿主能收什么"是这一版二进制的事实 —— 不随谁启动了它而
//   变，也不随启动方式而变形。

namespace mmdm {

const ControlPortInterfaceHalf* control_port_interface_half()
{
    return nullptr;
}

}  // namespace mmdm
