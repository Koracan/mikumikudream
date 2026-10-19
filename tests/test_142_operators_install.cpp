// 安装函数是唯一的合成点与校验点；机读出口已冻结，所以装不上只能从这个进程的 stdout 具名报出
#include "operators/registry.h"
#include "registration/registration.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

// 两条路那一位的顺序固定（机读）；一条路都没有也要打出来，不能与没打这一行混同
const char* ways_of(bool the_headless_way, bool the_interactive_way) {
    if (the_headless_way && the_interactive_way) return "execute,invoke";
    if (the_headless_way) return "execute";
    if (the_interactive_way) return "invoke";
    return "none";
}

}

int main() {
    const std::vector<std::string> problems = mmdm::install_the_operators();
    for (const std::string& problem : problems) std::printf("PROBLEM %s\n", problem.c_str());

    for (const mmdm::OperatorModule& module : mmdm::operator_modules()) {
        const std::vector<mmdm::Operator> declaration_list = module.operators();
        std::printf("MODULE name=%s declarations=%zu\n", module.module, declaration_list.size());
        for (const mmdm::Operator& declaration : declaration_list) {
            std::printf("DECLARATION module=%s name=%s ways=%s\n", module.module, declaration.name.c_str(),
                        ways_of(declaration.execute != nullptr, declaration.invoke != nullptr));
        }
    }

    const mmdm::Registry& registry = mmdm::Registry::instance();
    for (const std::string& name : registry.names()) {
        const mmdm::Operator* op = registry.find(name);
        if (op == nullptr) continue;
        std::printf("OPERATOR name=%s ways=%s context=%u visibility=%s writes_edit_data=%d"
                    " answer_carries_data=%d params=%zu\n",
                    name.c_str(), ways_of(op->execute != nullptr, op->invoke != nullptr),
                    op->context_requirements,
                    op->declaration.visibility == mmdm::OperatorVisibility::Internal ? "internal" : "visible",
                    op->declaration.writes_edit_data ? 1 : 0, op->declaration.answer_carries_data ? 1 : 0,
                    op->params.size());
    }
    return 0;
}
