#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {
namespace gui {

//  窗口自己那三件事：在窗口控制台里跑一段 Python、走退出流程关窗、让时间轴跑 n 拍。
std::vector<Operator> interface_action_operators();

}
}
