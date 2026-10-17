#pragma once

#include <vector>

#include "operators/registry.h"

namespace mmdm {

//   runtime 这一模块的算子清单：**声明**，不注册、不落静态副作用 —— 注册只发生在组合根那一次安装。
//
//   这一模块答的是"这一份安装、这一台机器上，这个程序自己是什么样"：数据根在哪、用哪一份 Python，
//   以及这里这一条 —— 它是哪个版本、谁编的、链的哪一份 Bullet。version 那条算子因此住在这里，而不是
//   住在算子 API 那个库里：它读的是这一份构建自己烘进去的那几个常量（MMDM_VERSION / BT_BULLET_VERSION），
//   而那些常量与那一棵 Bullet 是这个模块的依赖，不是算子声明的依赖。
std::vector<Operator> runtime_operators();

}  // namespace mmdm
