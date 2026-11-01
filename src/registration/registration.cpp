#include "registration/registration.h"
#include "core/env.h"

#include <cstdio>
#include <cstdlib>
#include <utility>

#include "bake/operator_list.h"
#include "cpu_render/image_decode.h"
#include "cpu_render/interface_layer_image_decoder.h"
#include "cpu_render/interface_layer_renderers.h"
#include "cpu_render/renderer_registry.h"
#include "eval/operator_list.h"
#include "export/operator_list.h"
#include "fixtures/operator_list.h"
#include "io/operator_list.h"
#include "operators/interface_layer_operators.h"
#include "physics/operator_list.h"
#include "render/operator_list.h"
#include "report/operator_list.h"
#include "runtime/operator_list.h"
#include "session/operator_list.h"

namespace mmdm {
namespace {

Ways the_ways_the_functions_give(const Operator &op) {
    return (op.execute ? kWayExecute : 0u) | (op.invoke ? kWayInvoke : 0u);
}

OperatorDeclaration the_declaration_of(const std::vector<Operator> &parts) {
    Ways the_ways = 0;
    bool writes_edit_data = false;
    bool answer_carries_data = false;
    OperatorVisibility visibility = OperatorVisibility::Visible;
    //   一组里只要有一条不是读数，这一组就不是读数：一条名字下的两半是同一件事，一半会做，整条就会做。
    bool a_reading = true;
    for (const Operator &part : parts) {
        the_ways |= part.declaration.ways;
        writes_edit_data = writes_edit_data || part.declaration.writes_edit_data;
        answer_carries_data = answer_carries_data || part.declaration.answer_carries_data;
        a_reading = a_reading && part.declaration.a_reading;
        if (part.declaration.visibility == OperatorVisibility::Internal) {
            visibility = OperatorVisibility::Internal;
        }
    }
    return OperatorDeclaration{the_ways, writes_edit_data, answer_carries_data, visibility, a_reading};
}

void take_the_declaration(Operator &out, const Operator &part) {
    if (part.execute)
        out.execute = part.execute;
    if (part.invoke)
        out.invoke = part.invoke;
    if (!part.summary.empty())
        out.summary = part.summary;
    if (!part.params.empty())
        out.params = part.params;
    if (part.context_requirements != 0)
        out.context_requirements = part.context_requirements;
    if (part.rules_of_the_way)
        out.rules_of_the_way = part.rules_of_the_way;
    if (part.rules_of_the_context)
        out.rules_of_the_context = part.rules_of_the_context;
}

void check_the_installed_declaration(const Operator &op, std::vector<std::string> &problems) {
    if (op.name.empty()) {
        problems.push_back("a declaration carries no name at all (an entry nobody can call)");
    }
    if ((op.declaration.ways & kWayInvoke) != 0 && op.context_requirements == 0) {
        problems.push_back(op.name + ": it carries the interactive way and declares no context requirement at"
                                     " all (an entry on that way has to say whether it needs a window, a"
                                     " session, a constraint graph)");
    }
}

void fill_the_parameter_ways(Operator &op, std::vector<std::string> &problems) {
    const Ways the_ways_this_entry_has = op.declaration.ways;
    for (OperatorParam &spec : op.params) {
        if (spec.ways != kWaysNotWritten)
            continue;
        if ((the_ways_this_entry_has & kWayInvoke) == 0) {
            spec.ways = the_ways_this_entry_has;
            continue;
        }
        problems.push_back(op.name + ": the parameter --" + spec.name +
                           " does not say the ways it applies to, and this entry carries the interactive"
                           " way (an entry with that way has to name the ways of every parameter:"
                           " 'not written' is not 'both ways')");
    }
}

void compose_the_preflight(Operator &op) {
    const std::string name = op.name;
    const std::vector<OperatorParam> params = op.params;
    const Ways the_ways_with_a_function = the_ways_the_functions_give(op);
    const std::function<std::string(const Params &, Way)> the_operators_own = op.rules_of_the_way;
    const bool the_way_has_something_to_say = the_operators_own || !params.empty();
    if (the_way_has_something_to_say) {
        op.preflight.rules_of_the_way = [name, params, the_ways_with_a_function, the_operators_own](const Params &given,
                                                                                                    Way way) {
            WayRuleAnswer answer;
            if (the_operators_own) {
                answer.why = the_operators_own(given, way);
                if (!answer.why.empty()) {
                    answer.status = CallStatus::FlagScopeRefused;
                    return answer;
                }
            }
            if ((the_ways_with_a_function & (way == Way::Invoke ? kWayInvoke : kWayExecute)) == 0) {
                return answer;
            }
            for (const OperatorParam &spec : params) {
                if (given.count(spec.name) == 0)
                    continue;
                answer.why = param_way_problem(name, spec, way);
                if (!answer.why.empty()) {
                    answer.status = CallStatus::InvalidParams;
                    return answer;
                }
            }
            return answer;
        };
    }

    const std::function<std::string(const Params &, const InteractionContext *)> the_operators_own_context =
        op.rules_of_the_context;
    if (op.context_requirements != 0 || the_operators_own_context) {
        const std::function<std::string(const Params &, const InteractionContext *)> the_frameworks =
            needs_context(op.context_requirements, name);
        op.preflight.rules_of_the_context =
            [the_frameworks, the_operators_own_context](const Params &given, const InteractionContext *context) {
                if (const std::string why = the_frameworks(given, context); !why.empty())
                    return why;
                if (the_operators_own_context)
                    return the_operators_own_context(given, context);
                return std::string();
            };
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
    std::vector<std::pair<std::string, std::vector<Operator>>> named;
    for (const OperatorModule &module : operator_modules()) {
        for (const Operator &op : module.operators()) {
            auto at = named.begin();
            while (at != named.end() && at->first != op.name)
                ++at;
            if (at == named.end()) {
                named.emplace_back(op.name, std::vector<Operator>{op});
            } else {
                at->second.push_back(op);
            }
        }
    }
    std::vector<std::string> problems;
    for (const auto &entry : named) {
        Operator op{entry.first, the_declaration_of(entry.second)};
        for (const Operator &part : entry.second)
            take_the_declaration(op, part);
        check_the_installed_declaration(op, problems);
        fill_the_parameter_ways(op, problems);
        compose_the_preflight(op);
        if (!Registry::instance().add(op)) {
            problems.push_back(entry.first + ": the registry did not take it (that name was already registered,"
                                             " and the first one is kept)");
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
        {"bake", bake_operators},
        {"eval", eval_operators},
        {"export", export_operators},
        {"fixtures", fixtures_operators},
        {"interface", interface_layer_operators},
        {"io", io_operators},
        {"physics", physics_operators},
        {"render", render_operators},
        {"report", report_operators},
        {"runtime", runtime_operators},
        {"session", session_operators},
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
