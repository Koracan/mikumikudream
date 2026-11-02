#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {
namespace session {
struct ViewNavigationEvent;
}

namespace gui {

//  窗口接输入的那几件事：按身份点结构视图的一行、按一个结构视图的键、把一次指针事件交给视口、把手柄上的
//  指针事件交上去、按一个视口的键、按一个菜单项。
std::vector<Operator> interface_input_operators();

//  一次真实的指针输入该走哪一条算子、带哪几个参数。参数由这个文件写：读这一份参数的就是下面那几条算子，
//  于是"手按的"与"探针驱动的"是同一串调用 —— 左键是拾取 / 手柄那一路，其余按钮与滚轮是导航那一路
//  （哪一类手势是导航由会话那张表说）。
struct ThePointerCall {
    const char *name;
    Params params;
};
ThePointerCall the_pointer_call_of(const session::ViewNavigationEvent &event);

}
}
