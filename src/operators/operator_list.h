#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {

//   operators 这一模块的算子清单：**声明**，不注册、不落静态副作用 —— 注册只发生在组合根那一次安装。
std::vector<Operator> operators_operators();

}  // namespace mmdm
