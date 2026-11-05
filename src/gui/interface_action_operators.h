#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {
namespace gui {

//  窗口自己那几件事：帮助那两条、在窗口控制台里跑一段 Python、关窗、让时间轴跑 n 拍。
std::vector<Operator> interface_action_operators();

}
}
