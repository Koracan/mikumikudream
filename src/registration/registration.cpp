#include "registration/registration.h"

#include <cstdio>
#include <cstdlib>
#include <utility>

#include "bake/operator_list.h"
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

bool same_params(const std::vector<OperatorParam>& a, const std::vector<OperatorParam>& b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); i++) {
        const OperatorParam& x = a[i];
        const OperatorParam& y = b[i];
        if (x.name != y.name || x.required != y.required ||
            x.help != y.help || x.values != y.values || x.type != y.type || x.ways != y.ways ||
            x.repeatable != y.repeatable) {
            return false;
        }
    }
    return true;
}

//   哪几条路，用**人话**说（问题清单点名用）：一条问题说得清它说的是哪几条路，读的人才不必回到声明里
//   数位。四个取值一个不缺 —— "一条路都没有"也是会被判到的读数，不能与"这一格没打出来"混成一样。
const char* ways_text(Ways ways) {
    const bool the_headless_way = (ways & kWayExecute) != 0;
    const bool the_interactive_way = (ways & kWayInvoke) != 0;
    if (the_headless_way && the_interactive_way) return "both ways (execute, invoke)";
    if (the_headless_way) return "the headless way (execute)";
    if (the_interactive_way) return "the interactive way (invoke)";
    return "no way at all";
}

//   实现函数那一边的事实：哪几条路上**真的有**一个函数（声明那一格是另一件事，两者必须一致）。
Ways the_ways_the_functions_give(const Operator& op) {
    return (op.execute ? kWayExecute : 0u) | (op.invoke ? kWayInvoke : 0u);
}

//   一个名字的那几份声明并出来的**四样**：路并起来，两个布尔"有一条说真就是真"，可见性"有内部就是
//   内部"。为什么并而不要求两半一致：一个名字两条路那一条的两半本来说的就不是同一件事（无头那一半的
//   答案不带数据、交互那一半带），而装出来的是**一个名字**，它那四格只有一个说法。
OperatorDeclaration the_declaration_of(const std::vector<Operator>& parts) {
    Ways the_ways = 0;
    bool writes_edit_data = false;
    bool answer_carries_data = false;
    OperatorVisibility visibility = OperatorVisibility::Visible;
    for (const Operator& part : parts) {
        the_ways |= part.declaration.ways;
        writes_edit_data = writes_edit_data || part.declaration.writes_edit_data;
        answer_carries_data = answer_carries_data || part.declaration.answer_carries_data;
        if (part.declaration.visibility == OperatorVisibility::Internal) {
            visibility = OperatorVisibility::Internal;
        }
    }
    return OperatorDeclaration{the_ways, writes_edit_data, answer_carries_data, visibility};
}

//   一个名字下那几份声明合成一条算子（四样已经由 the_declaration_of 并好，剩下的格子由**带它的那一
//   半**给：这一格留成缺省值就是"这一半没带它"），并顺手把合不起来的地方报出来。
//
//   能写出两个不同值的格子（一句话、参数表、上下文那几位、两条规则）两半都带就是一条问题 —— 装出来的
//   那一条只能有一个说法，挑哪个都不是声明说的。
bool combine_the_declarations(Operator& out, const std::vector<Operator>& parts,
                              std::vector<std::string>& problems) {
    bool ok = true;
    bool has_execute = false;
    bool has_invoke = false;
    for (const Operator& part : parts) {
        //   声明的路与实现函数**必须**一致：声明说有那条路，就得有那条路的函数；给了函数，就得声明那条
        //   路。这一条点在**每一半**上，所以"写岔了"的是一份声明时，这句话点得出是哪一份 —— 等两向对账
        //   也能发现它，但那要到另一份读数里才看得见，而那时已经装进注册表了。
        const Ways the_declared = part.declaration.ways;
        const Ways the_functions = the_ways_the_functions_give(part);
        if (the_declared != the_functions) {
            problems.push_back(out.name + ": this declaration says " + ways_text(the_declared) +
                               " and carries an implementation for " + ways_text(the_functions) +
                               " (one of the two is wrong: which ways an entry has is a declaration,"
                               " whether it has a function on one of them is a fact)");
            ok = false;
        }
        if (the_declared == 0) {
            problems.push_back(out.name + ": it declares no way at all (a declaration has to carry the"
                                        " headless way, the interactive way, or both)");
            ok = false;
        }
        if (part.execute) {
            if (has_execute) {
                problems.push_back(out.name + ": two declarations under this name both carry the headless way"
                                             " (one name is one entry: the second one would be dropped"
                                             " silently, so it is reported instead)");
                ok = false;
            } else {
                out.execute = part.execute;
                has_execute = true;
            }
        }
        if (part.invoke) {
            if (has_invoke) {
                problems.push_back(out.name + ": two declarations under this name both carry the interactive way"
                                             " (one name is one entry: the second one would be dropped"
                                             " silently, so it is reported instead)");
                ok = false;
            } else {
                out.invoke = part.invoke;
                has_invoke = true;
            }
        }
        if (!part.summary.empty()) {
            if (!out.summary.empty() && out.summary != part.summary) {
                problems.push_back(out.name + ": the declarations under this name disagree on the one-line"
                                             " summary");
                ok = false;
            } else {
                out.summary = part.summary;
            }
        }
        if (!part.params.empty()) {
            if (!out.params.empty() && !same_params(out.params, part.params)) {
                problems.push_back(out.name + ": the declarations under this name disagree on the parameter"
                                             " table");
                ok = false;
            } else if (out.params.empty()) {
                out.params = part.params;
            }
        }
        if (part.context_requirements != 0) {
            if (out.context_requirements != 0 && out.context_requirements != part.context_requirements) {
                problems.push_back(out.name + ": the declarations under this name disagree on what interactive"
                                             " context it needs");
                ok = false;
            } else {
                out.context_requirements = part.context_requirements;
            }
        }
        if (part.rules_of_the_way) {
            if (out.rules_of_the_way) {
                problems.push_back(out.name + ": two declarations under this name both declare rules of the way"
                                             " (which parameters this entry honours is one answer, not two)");
                ok = false;
            } else {
                out.rules_of_the_way = part.rules_of_the_way;
            }
        }
        if (part.rules_of_the_context) {
            if (out.rules_of_the_context) {
                problems.push_back(out.name + ": two declarations under this name both declare rules of the"
                                             " context (only one of them can say what this entry's context has"
                                             " to carry)");
                ok = false;
            } else {
                out.rules_of_the_context = part.rules_of_the_context;
            }
        }
    }
    //   合成之后再对一次：**装出来那一条**声明的路与它手里的函数也必须一致。上面那一遍看的是每一半，
    //   这一遍看的是"并起来之后"—— 后者才是注册表里那一条，而"合成时丢了一半"正是在这里响。
    if (out.declaration.ways != the_ways_the_functions_give(out)) {
        problems.push_back(out.name + ": combining the declarations gives " + ways_text(out.declaration.ways) +
                           " and the functions it ends up with cover " +
                           ways_text(the_ways_the_functions_give(out)) +
                           " (a half was lost on the way into the registry)");
        ok = false;
    }
    return ok;
}

//   收进注册表**之前**的最后一遍：一条算子装上去必须满足的条件里，剩下那几条。
//   名字非空、至少一条路、路与实现函数一致这三条在合成那一遍里（它们要读那几份声明）；这里问的是只有
//   装完之后才成立的那几条。唯一性是注册表自己答的（Registry::add 返回假），参数类型那一格由类型看着
//   （OperatorParam 七个位置都必须写），所以这两条这里没有可问的东西。
void check_the_installed_declaration(const Operator& op, std::vector<std::string>& problems) {
    if (op.name.empty()) {
        problems.push_back("a declaration carries no name at all (an entry nobody can call)");
    }
    //   含交互路 ⇒ 上下文那几位非零：一条要交互上下文的入口说不出它要哪几样，四个前端就只能反推。
    if ((op.declaration.ways & kWayInvoke) != 0 && op.context_requirements == 0) {
        problems.push_back(op.name + ": it carries the interactive way and declares no context requirement at"
                                    " all (an entry on that way has to say whether it needs a window, a"
                                    " session, a constraint graph)");
    }
}

//   「这一格没写」在这里被解读，而且**只在这里**：一条参数的适用域（OperatorParam::ways）留成
//   kWaysNotWritten 时，没有交互路的算子被填成它自己那几条路（对只有 execute 的算子，这就是"缺省 =
//   适用"），有交互路的算子则不许留 —— 那条路会把每一个参数都拿去问"是不是我的"，缺省一旦被静默读成
//   "两条路都适用"，写漏的那个参数就永远静默通过。所以它进问题清单，点名算子与参数。
void fill_the_parameter_ways(Operator& op, std::vector<std::string>& problems) {
    //   这个算子的**全部**适用域：没有交互路时它就是这一格缺省值的答案（它自己那几条路）。
    const Ways the_ways_this_entry_has = op.declaration.ways;
    for (OperatorParam& spec : op.params) {
        if (spec.ways != kWaysNotWritten) continue;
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

//   合成前置判定那两段：由"有哪几条路"与"要什么上下文"把算子自己写的那两半与框架那两半接起来。
//   **唯一**合成点，收进注册表之后只读（调用点只按冻结的顺序各问一次，见 registry.h）。
//
//   为什么在安装期做：清单里那几份声明还只是声明（两半各说各的，谁也没有函数、没有并起来的表）；只有
//   到了这里才既有并起来的那几条路、又有上下文那几位、又有实现函数 —— "这条路上有没有入口"这一格正是
//   从这里开始成立的，而路的规则要看它（一条路上没有入口时，那一档是 NoExecute / NoInvoke，不是一句
//   参数拒绝）。
//
//   两段的次序是**声明的一部分**：路的规则 = ① 算子自己那一条 -> ② 框架那句"参数属于另一条路"；
//   上下文的规则 = ① 框架那三句具名理由 -> ② 算子自己那一条。次序写在这里而不是调用点，是因为两个
//   来源的话都可能同时成立，而"先说的应当是信息多的那一句"这条判断只该有一处。
void compose_the_preflight(Operator& op) {
    const std::string name = op.name;
    const std::vector<OperatorParam> params = op.params;
    const Ways the_ways_with_a_function = the_ways_the_functions_give(op);
    const std::function<std::string(const Params&, Way)> the_operators_own = op.rules_of_the_way;
    //   两格**只在有话可说时才填**（空 = 这一档对这条算子没话说）：一个"永远答没问题"的闭包会让
    //   "哪些入口答得出这件事"读不出来（判据与器械问的就是这一格空不空）。行为上两种写法一样 ——
    //   空着的那一格在 gate 里就是"不问"，而一个总答空的闭包问出来也是空。
    const bool the_way_has_something_to_say = the_operators_own || !params.empty();
    if (the_way_has_something_to_say) {
        op.preflight.rules_of_the_way = [name, params, the_ways_with_a_function, the_operators_own](
                                            const Params& given, Way way) {
            WayRuleAnswer answer;
            if (the_operators_own) {
                answer.why = the_operators_own(given, way);
                if (!answer.why.empty()) {
                    answer.status = CallStatus::FlagScopeRefused;   // 算子自己那一条规则说的
                    return answer;
                }
            }
            //   框架这一半**不问**"这条路上有没有入口"（那仍然是后面那一步的事，答案仍是 NoExecute /
            //   NoInvoke）：这条路没有入口时，这一跑要的不是"参数放错了地方"，而是"这个前端没有这条
            //   入口"—— 四个码的语义不许被一句参数拒绝顶掉。一条路上没有入口，它也就没有"这张参数表里
            //   的名字"可言。
            if ((the_ways_with_a_function & (way == Way::Invoke ? kWayInvoke : kWayExecute)) == 0) {
                return answer;
            }
            for (const OperatorParam& spec : params) {
                if (given.count(spec.name) == 0) continue;
                answer.why = param_way_problem(name, spec, way);
                if (!answer.why.empty()) {
                    answer.status = CallStatus::InvalidParams;  // 框架那句"参数属于另一条路"
                    return answer;
                }
            }
            return answer;
        };
    }

    const std::function<std::string(const Params&, const InteractionContext*)> the_operators_own_context =
        op.rules_of_the_context;
    if (op.context_requirements != 0 || the_operators_own_context) {
        const std::function<std::string(const Params&, const InteractionContext*)> the_frameworks =
            needs_context(op.context_requirements, name);
        op.preflight.rules_of_the_context = [the_frameworks, the_operators_own_context](
                                                const Params& given, const InteractionContext* context) {
            if (const std::string why = the_frameworks(given, context); !why.empty()) return why;
            if (the_operators_own_context) return the_operators_own_context(given, context);
            return std::string();
        };
    }
}

//   渲染器那张表也在这里装一次（同一个装法，同一个地方）：两份清单读进来，一个名字只装一格 ——
//   重名与没有渲染函数的格子都进问题清单，而不是让一个画不出东西的名字留在表里。
void install_the_renderers_once(std::vector<std::string>& problems) {
    for (const RendererModule& module : renderer_modules()) {
        for (const cpu_render::Renderer& renderer : module.renderers()) {
            if (renderer.name.empty()) {
                problems.push_back(std::string(module.module) +
                                   ": it contributes a renderer with no name at all (nobody could ever ask"
                                   " for it)");
                continue;
            }
            if (!cpu_render::RendererRegistry::instance().add(renderer)) {
                problems.push_back(std::string(module.module) + ": the renderer table did not take '" +
                                   renderer.name +
                                   "' (that name is already in the table, or the entry carries no render"
                                   " function; the first one is kept)");
            }
        }
    }
}

//   装**一次**：照表的顺序把每一份清单读进来、按名字合成、校验完收进注册表。顺序只在这里定 —— 注册表
//   自己按名字排，所以顺序说的事实是"装的时候谁先被看见"，不是出口的次序。
std::vector<std::string> install_the_lists_once() {
    std::vector<std::pair<std::string, std::vector<Operator>>> named;
    for (const OperatorModule& module : operator_modules()) {
        for (const Operator& op : module.operators()) {
            auto at = named.begin();
            while (at != named.end() && at->first != op.name) ++at;
            if (at == named.end()) {
                named.emplace_back(op.name, std::vector<Operator>{op});
            } else {
                at->second.push_back(op);
            }
        }
    }
    std::vector<std::string> problems;
    for (const auto& entry : named) {
        //   四样先并出来（一个名字只有一条算子，它那四格只能有一个说法）：这一步之后 Operator 才存在，
        //   因为**没有默认构造** —— 少写一格就是编译错误，而不是一枚悄悄生效的缺省值。
        Operator op{entry.first, the_declaration_of(entry.second)};
        if (!combine_the_declarations(op, entry.second, problems)) continue;
        check_the_installed_declaration(op, problems);
        //   适用域这一格在收进注册表**之前**解读：装完之后注册表里每一条算子的每一个参数都写着它
        //   属于哪几条路，框架那句拒绝读的才是事实（见 OperatorParam::ways）。
        fill_the_parameter_ways(op, problems);
        //   前置判定那两段也在收进注册表**之前**合好：装完之后它是只读的（见 OperatorPreflight）。
        compose_the_preflight(op);
        //   收进注册表的动作走 Registry 自己那一口（重名返回 false、保留先注册者）：组合根就是那一处
        //   安装，而 add_operator 那个自由函数留给"自己再注册一条"的器械。
        if (!Registry::instance().add(op)) {
            problems.push_back(entry.first + ": the registry did not take it (that name was already registered,"
                                             " and the first one is kept)");
        }
    }
    //   渲染器那张表在同一步装一次：这两张表说的是同一件事的两半 —— "这一版程序有什么"。
    install_the_renderers_once(problems);
    return problems;
}

}  // namespace

//   这一张表里每一行都是一个模块交出来的清单，而**其中一行不是模块**：{"interface", ...} 是**界面层**
//   交进来的那一条（截图与窗口读数）。它住在这一张表里，因为"这一版程序有哪些算子"与别的模块是同
//   一个答案的两半 —— 装一次就得把两处都装上。
//
//   哪一份清单进来由**链接**决定：每一个前端各定义一次 interface_layer_operators()（有窗口的那一版
//   交出它那两条，没有窗口的那一版交出空表，见 operators/interface_layer_operators.h）。于是"这台
//   宿主有哪些算子"是这一版二进制的事实，不随谁启动了它而变 —— 这条边写在这里，读它的人不必去某个
//   前端里找一个"界面层在不在"的开关。
const std::vector<OperatorModule>& operator_modules() {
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
const std::vector<RendererModule>& renderer_modules() {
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
    for (const std::string& problem : problems) std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
    if (problems.empty()) return;
    std::fflush(stderr);
    std::abort();
}

}  // namespace mmdm
