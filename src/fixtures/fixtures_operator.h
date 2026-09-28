// generate_fixtures 算子（票 02）的工厂声明。
// 注册方式照抄票 01：本模块的 .cpp 里静态注册，声明放自己的头文件（不动 operators/registry.h）。
#pragma once

#include "operators/registry.h"

namespace mmdm {

Operator make_generate_fixtures_operator();

}  // namespace mmdm
