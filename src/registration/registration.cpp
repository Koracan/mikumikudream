#include "registration/registration.h"
#include "core/env.h"

#include <cstdio>
#include <cstdlib>
#include <utility>

#include "cpu_render/image_decode.h"
#include "cpu_render/interface_layer_image_decoder.h"
#include "cpu_render/interface_layer_renderers.h"
#include "cpu_render/renderer_registry.h"
#include "eval/operator_list.h"
#include "fixtures/operator_list.h"
#include "operators/interface_layer_operators.h"
#include "render/operator_list.h"
#include "runtime/operator_list.h"
#include "session/operator_list.h"

namespace mmdm {
namespace {

void check_the_installed_declaration(const Operator &op, std::vector<std::string> &problems) {
    if (op.name.empty()) {
        problems.push_back("a declaration carries no name at all (an entry nobody can call)");
    }
    if (op.reads && op.does) {
        problems.push_back(op.name + ": it carries both halves of an answer (one that reads the session and one that"
                                     " changes it), and one name is one operator with one of the two)");
    }
    const int implementations = (op.execute ? 1 : 0) + (op.reads ? 1 : 0) + (op.does ? 1 : 0);
    if (implementations != 1) {
        problems.push_back(op.name + ": it carries " + std::to_string(implementations) +
                           " implementation(s), and one name carries exactly one (the headless one, the one that"
                           " reads the session, or the one that changes it)");
    }
}

//   贴图解码器那张表与渲染器表同一件事的另一半：宿主自带的那一套认得哪些格式，也是"这一版程序有什么"。
void install_the_image_decoder_once() { cpu_render::set_host_image_decoder(interface_layer_image_decoder()); }

//   渲染器那张表也在这里装一次（同一个装法，同一个地方）：两份清单读进来，一个名字只装一格 ——
//   重名与没有渲染函数的格子都进问题清单，而不是让一个画不出东西的名字留在表里。
void install_the_renderers_once(std::vector<std::string> &problems) {
    for (const RendererModule &module : renderer_modules()) {
        for (const cpu_render::Renderer &renderer : module.renderers()) {
            if (renderer.name.empty()) {
                problems.push_back(std::string(module.module) +
                                   ": it contributes a renderer with no name at all (nobody could ever ask"
                                   " for it)");
                continue;
            }
            if (!cpu_render::RendererRegistry::instance().add(renderer)) {
                problems.push_back(std::string(module.module) + ": the renderer table did not take '" + renderer.name +
                                   "' (that name is already in the table, or the entry carries no render"
                                   " function; the first one is kept)");
            }
        }
    }
}

std::vector<std::string> install_the_lists_once() {
    std::vector<std::string> problems;
    for (const OperatorModule &module : operator_modules()) {
        for (const Operator &op : module.operators()) {
            check_the_installed_declaration(op, problems);
            if (!Registry::instance().add(op)) {
                problems.push_back(op.name + ": the registry did not take it (that name was already registered,"
                                             " and the first one is kept)");
            }
        }
    }
    //   渲染器那张表在同一步装一次：这两张表说的是同一件事的两半 —— "这一版程序有什么"。
    install_the_image_decoder_once();
    install_the_renderers_once(problems);
    return problems;
}

}

const std::vector<OperatorModule> &operator_modules() {
    static const std::vector<OperatorModule> table = {
        {"eval", eval_operators},     {"fixtures", fixtures_operators}, {"interface", interface_layer_operators},
        {"render", render_operators}, {"runtime", runtime_operators},   {"session", session_operators},
    };
    return table;
}

//   渲染器那张表：cpu 那一格由渲染器库交，界面层那一格由每个前端各定义一次。
const std::vector<RendererModule> &renderer_modules() {
    static const std::vector<RendererModule> table = {
        {"cpu", cpu_render::cpu_renderers},
        {"interface", interface_layer_renderers},
    };
    return table;
}

std::vector<std::string> install_the_operators() {
    static const std::vector<std::string> problems = install_the_lists_once();
    return problems;
}

void install_the_operators_or_stop() {
    const std::vector<std::string> problems = install_the_operators();
    for (const std::string &problem : problems)
        std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
    if (problems.empty())
        return;
    std::fflush(stderr);
    std::abort();
}

}
