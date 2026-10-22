#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {
namespace gui {

//  窗口接输入那五件事：点大纲第几行、把一次指针事件交给视口、把手柄上的指针事件交上去、按一个视口的键、
//  按一个菜单项。
std::vector<Operator> interface_input_operators();

}
}
