#pragma once

#include <string>
#include <vector>

#include "cpu_render/renderer.h"
#include "operators/registry.h"

namespace mmdm {

struct OperatorModule {
    const char* module;
    std::vector<Operator> (*operators)();
};

//   渲染器那张表的一行 —— 与上面的算子清单同形：模块名（问题清单点名用）+ 返回这一份渲染器的函数。
struct RendererModule {
    const char* module;
    std::vector<cpu_render::Renderer> (*renderers)();
};

const std::vector<OperatorModule>& operator_modules();

//   渲染器那张表：与上面那张同形，也只在组合根装一次。
const std::vector<RendererModule>& renderer_modules();

std::vector<std::string> install_the_operators();

void install_the_operators_or_stop();

}
