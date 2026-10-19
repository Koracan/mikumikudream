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

struct RendererModule {
    const char* module;
    std::vector<cpu_render::Renderer> (*renderers)();
};

const std::vector<OperatorModule>& operator_modules();

const std::vector<RendererModule>& renderer_modules();
std::vector<std::string> install_the_operators();

void install_the_operators_or_stop();

}
