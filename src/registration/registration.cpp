#include "registration/registration.h"

#include <cstdio>
#include <cstdlib>
#include <utility>

#include "bake/operator_list.h"
#include "eval/operator_list.h"
#include "export/operator_list.h"
#include "fixtures/operator_list.h"
#include "io/operator_list.h"
#include "physics/operator_list.h"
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
        if (x.name != y.name || x.required != y.required || x.takes_value != y.takes_value ||
            x.help != y.help || x.values != y.values || x.type != y.type || x.ways != y.ways ||
            x.repeatable != y.repeatable) {
            return false;
        }
    }
    return true;
}

//   一个名字下那几份声明合成一条算子，并顺手把合不起来的地方报出来。
//
//   每一格由**带它的那一半**给：这一格留成缺省值就是"这一半没带它"。能写出两个不同值的格子
//   （一句话、参数表、poll、上下文那几位、flag 适用域）两半都带就是一条问题 —— 装出来的那一条只能
//   有一个说法，挑哪个都不是声明说的。布尔那三格（改不改编辑数据、答案带不带数据、可见性）没有这一
//   档：它们"带了"就是**非缺省**，两半都带必然同一个值。
bool combine_the_declarations(const std::string& name, const std::vector<Operator>& parts,
                              Operator& out, std::vector<std::string>& problems) {
    bool ok = true;
    bool has_execute = false;
    bool has_invoke = false;
    out = Operator();
    out.name = name;
    for (const Operator& part : parts) {
        if (part.execute) {
            if (has_execute) {
                problems.push_back(name + ": two declarations under this name both carry the headless way"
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
                problems.push_back(name + ": two declarations under this name both carry the interactive way"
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
                problems.push_back(name + ": the declarations under this name disagree on the one-line summary");
                ok = false;
            } else {
                out.summary = part.summary;
            }
        }
        if (!part.params.empty()) {
            if (!out.params.empty() && !same_params(out.params, part.params)) {
                problems.push_back(name + ": the declarations under this name disagree on the parameter table");
                ok = false;
            } else if (out.params.empty()) {
                out.params = part.params;
            }
        }
        if (part.poll) {
            if (out.poll) {
                problems.push_back(name + ": two declarations under this name both declare a context poll"
                                            " (only one of them can answer where this entry runs)");
                ok = false;
            } else {
                out.poll = part.poll;
            }
        }
        if (part.context_requirements != 0) {
            if (out.context_requirements != 0 && out.context_requirements != part.context_requirements) {
                problems.push_back(name + ": the declarations under this name disagree on what interactive"
                                            " context it needs");
                ok = false;
            } else {
                out.context_requirements = part.context_requirements;
            }
        }
        if (part.flag_scope_error) {
            if (out.flag_scope_error) {
                problems.push_back(name + ": two declarations under this name both declare a flag-scope rule"
                                            " (which flags this entry does not honour is one answer, not two)");
                ok = false;
            } else {
                out.flag_scope_error = part.flag_scope_error;
            }
        }
        if (part.visibility == OperatorVisibility::Internal) out.visibility = OperatorVisibility::Internal;
        if (part.writes_edit_data) out.writes_edit_data = true;
        if (part.answer_carries_data) out.answer_carries_data = true;
    }
    if (!has_execute && !has_invoke) {
        problems.push_back(name + ": neither way is there (a declaration has to carry execute, invoke, or both)");
        ok = false;
    }
    return ok;
}

//   「这一格没写」在这里被解读，而且**只在这里**：一条参数的适用域（OperatorParam::ways）留成
//   kWaysNotWritten 时，没有交互路的算子被填成它自己那几条路（对只有 execute 的算子，这就是"缺省 =
//   适用"），有交互路的算子则不许留 —— 那条路会把每一个参数都拿去问"是不是我的"，缺省一旦被静默读成
//   "两条路都适用"，写漏的那个参数就永远静默通过。所以它进问题清单，点名算子与参数。
void fill_the_parameter_ways(Operator& op, std::vector<std::string>& problems) {
    //   这个算子的**全部**适用域：没有交互路时它就是这一格缺省值的答案（它自己那几条路）。
    const Ways the_ways_this_entry_has = (op.execute ? kWayExecute : 0u) | (op.invoke ? kWayInvoke : 0u);
    for (OperatorParam& spec : op.params) {
        if (spec.ways != kWaysNotWritten) continue;
        if (!op.invoke) {
            spec.ways = the_ways_this_entry_has;
            continue;
        }
        problems.push_back(op.name + ": the parameter --" + spec.name +
                           " does not say the ways it applies to, and this entry carries the interactive"
                           " way (an entry with that way has to name the ways of every parameter:"
                           " 'not written' is not 'both ways')");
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
        Operator op;
        if (!combine_the_declarations(entry.first, entry.second, op, problems)) continue;
        //   适用域这一格在收进注册表**之前**解读：装完之后注册表里每一条算子的每一个参数都写着它
        //   属于哪几条路，框架那句拒绝读的才是事实（见 OperatorParam::ways 与 registry 的 gate）。
        fill_the_parameter_ways(op, problems);
        //   收进注册表的动作走 Registry 自己那一口（重名返回 false、保留先注册者）：组合根就是那一处
        //   安装，而 add_operator 那个自由函数留给"自己再注册一条"的器械。
        if (!Registry::instance().add(op)) {
            problems.push_back(entry.first + ": the registry did not take it (that name was already registered,"
                                             " and the first one is kept)");
        }
    }
    return problems;
}

}  // namespace

const std::vector<OperatorModule>& operator_modules() {
    static const std::vector<OperatorModule> table = {
        {"bake", bake_operators},
        {"eval", eval_operators},
        {"export", export_operators},
        {"fixtures", fixtures_operators},
        {"io", io_operators},
        {"physics", physics_operators},
        {"report", report_operators},
        {"runtime", runtime_operators},
        {"session", session_operators},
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
