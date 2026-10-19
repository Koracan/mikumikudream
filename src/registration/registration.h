#pragma once

#include <string>
#include <vector>

#include "operators/registry.h"

namespace mmdm {

struct OperatorModule {
    const char* module;
    std::vector<Operator> (*operators)();
};

const std::vector<OperatorModule>& operator_modules();

std::vector<std::string> install_the_operators();

void install_the_operators_or_stop();

}
