#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {
namespace gui {

//  窗口接输入的那几件事：按身份点结构视图的一行、按一个结构视图的键、把一次指针事件交给视口、把手柄上的
//  指针事件交上去、按一个视口的键、按一个菜单项。
std::vector<Operator> interface_input_operators();

}
}
