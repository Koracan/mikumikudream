#include "operators/registry.h"

#include "operators/interaction_context.h"

#include <algorithm>
#include <cstdlib>

namespace mmdm {

std::string log_line(LogLevel level, const std::string& text) {
    const char* tag = "INFO";
    switch (level) {
        case LogLevel::Ok:   tag = "OK";   break;
        case LogLevel::Warn: tag = "WARN"; break;
        case LogLevel::Fail: tag = "FAIL"; break;
        case LogLevel::Info: break;
    }
    return std::string("[") + tag + "] " + text;
}

//   一次拒绝的答案**只有这一种写法**：判定否 + 那一格 + 那一句具名理由 + 人读的那一行（并起来
//   是同源的：那一行就是 log_line(Fail, refusal)）。它是 refuse 的唯一定义处，所以"拒绝的答案长
//   什么样"不会在前端各拼一份。
void OperatorResult::refuse(const std::string& why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

Registry& Registry::instance() {
    static Registry registry;  // C++11 起函数内静态对象初始化是线程安全的
    return registry;
}

bool Registry::add(const Operator& op) {
    return ops_.emplace(op.name, op).second;
}

const Operator* Registry::find(const std::string& name) const {
    const auto it = ops_.find(name);
    return it == ops_.end() ? nullptr : &it->second;
}

std::vector<std::string> Registry::names() const {
    std::vector<std::string> out;
    out.reserve(ops_.size());
    for (const auto& kv : ops_) out.push_back(kv.first);
    std::sort(out.begin(), out.end());
    return out;
}

bool add_operator(const Operator& op) {
    return Registry::instance().add(op);
}

// 缺窗口 / 缺会话 / 缺约束图各有一句具名理由，**全仓只有这一处实现**：前端换一套、
// 端口再写一份、帮助里再抄一遍，都会立刻漂成两份「同一件拒绝」。
std::string missing_context_reason(unsigned requirement, const std::string& operator_name) {
    // 三句都写成**一整行**字面量：这样「这句拒绝在全仓只写了一次」是可以判的（判据按字节找它）。
    switch (requirement) {
        case kNeedsWindow:
            return operator_name + ": refusing: this entry needs a window to run in and this call carries no interactive context at all (ctx == nullptr), so nothing was done";
        case kNeedsSession:
            return operator_name + ": refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session to act on and nothing was done";
        case kNeedsIkConstraintGraph:
            return operator_name + ": refusing: the interactive context carries no IK constraint graph (ctx.ik_graph == nullptr), so there is no graph to act on and nothing was done";
        default:
            break;
    }
    return operator_name + ": refusing: the interactive context is missing something this entry needs";
}

//   同上：这句话**全仓只写了一次**（一整行字面量 ⇒ "它只写了一次"按字节可判）。
//   它说的是"这段文本不是一份 JSON 对象"：那串字节是**同一个可执行文件自己拼的**，拼坏了是 bug、
//   不是调用方的错，所以**拒绝**（exit_code 2），而不是把一段读不回来的文本交出去 —— 交出去会让
//   失败落在离原因很远的地方（调用方在自己下标访问那一行才炸）。
std::string not_one_json_object_refusal(const std::string& what) {
    return what + ": the text it produced is not one JSON object (this front end builds that text itself, so that is a bug, not a caller error); it is refused rather than handed back as text";
}

std::function<std::string(const Params&, const InteractionContext*)> needs_context(
    unsigned requirements, const std::string& operator_name) {
    return [requirements, operator_name](const Params&, const InteractionContext* context) -> std::string {
        if (requirements == 0) return {};
        if (context == nullptr) return missing_context_reason(kNeedsWindow, operator_name);
        //   「要一个会话」问的是**有没有会话**，不是"有没有可变引用"：只借到只读视图的算子照样有会话
        //   （读类算子拿到的就是只读那一格），于是它照样能跑；可变引用给不给是另一件事（算子自己的
        //   writes_edit_data 说了算，宿主照它借）。
        if ((requirements & kNeedsSession) != 0 && context->scene == nullptr &&
            context->scene_read == nullptr) {
            return missing_context_reason(kNeedsSession, operator_name);
        }
        if ((requirements & kNeedsIkConstraintGraph) != 0 && context->ik_graph == nullptr &&
            context->ik_graph_read == nullptr) {
            return missing_context_reason(kNeedsIkConstraintGraph, operator_name);
        }
        return {};
    };
}

std::function<std::string(const Params&, const InteractionContext*)> declare_context(
    Operator& op, unsigned requirements) {
    // 一个入口同时填两处：poll 闭包里捕获的那几位，与 Operator 上**存下来**的那几位
    //（--api-json 读的是后者）。写成两步的工厂早晚会只改一处，于是「poll 问的」与
    // 「出口报的」变成两个答案。
    op.context_requirements = requirements;
    op.poll = needs_context(requirements, op.name);
    return op.poll;
}

InteractionContext context_copy_at_frame(const InteractionContext& base, std::int32_t frame) {
    InteractionContext copy = base;
    copy.frame = frame;
    return copy;
}

InteractionContext context_copy_with_selection(const InteractionContext& base, const BoneSelection& selection) {
    InteractionContext copy = base;
    copy.selection = &selection;
    return copy;
}

std::string validate_params(const Operator& op, const Params& params) {
    for (const auto& kv : params) {
        bool declared = false;
        for (const auto& spec : op.params) declared = declared || spec.name == kv.first;
        // 拼错的参数不该被静默忽略。
        if (!declared) return "operator '" + op.name + "' has no parameter --" + kv.first;
    }
    for (const auto& spec : op.params) {
        if (spec.required && params.count(spec.name) == 0)
            return "operator '" + op.name + "' requires --" + spec.name;
    }
    return {};
}

namespace {

//   反证开关（**只有反证会设它**）：$MMDM_OPERATOR_ANSWER_REFUSAL 有两个取值，一处开关让"这一跑是
//   拒绝"那一格失效，两个方向各有一条会红的臂：
//     * drop  —— 把那一格**折掉**（= 加这一格之前的行为：拒绝与判定否一起报 rc=1）；
//     * force —— 只要判定否就**冒充**拒绝（= 前端把这两档混成一档的那种坏法：rc=1 那一档消失）。
//   为什么必须是开关而不是"改坏了再编译"：那一格住在答案里，而四个前端读的是**同一份**答案 ——
//   开关让同一个二进制上只有这一格失效，于是正控与反证读的是同一份代码、同一条读数。
//   只认这两个取值：别的取值（包括未设置）一律按没设处理 —— 一个拼错的开关不许悄悄改变结论。
enum class AnswerRefusalInjection { None, Drop, Force };

AnswerRefusalInjection answer_refusal_injection() {
    static const AnswerRefusalInjection injected = [] {
        const char* text = std::getenv("MMDM_OPERATOR_ANSWER_REFUSAL");
        if (text == nullptr) return AnswerRefusalInjection::None;
        const std::string name(text);
        if (name == "drop") return AnswerRefusalInjection::Drop;
        if (name == "force") return AnswerRefusalInjection::Force;
        return AnswerRefusalInjection::None;
    }();
    return injected;
}

// 执行之前的全部判定，写在**一处**：名字 -> 参数表 -> flag 适用域 -> 有没有这条入口 -> poll。
// poll 排在 invoke 位之后、execute/invoke 之前：答否就意味着这一次调用什么都没做。
CallStatus gate(const std::string& name, const Params& params, ExecutionPath path,
                const InteractionContext* context, const Operator** op, std::string* reason) {
    *op = Registry::instance().find(name);
    if (*op == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**op, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    //   flag 适用域**两条路都问**，把路径交给规则自己（见 Operator::flag_scope_error 那段）：
    //   "值的组合"那一族（motion_set_key 一个值都没给）两条路上都成立 —— 静默成功会让绿色码被读成
    //   一次从来没发生过的编辑；"这几个 flag 只在无头那一跑上才谈得上效果"那一族（dump_bones 的
    //   --substeps 无 --profile）在交互那条路上答"没问题"，因为那条路对这些参数有它自己的具名拒绝。
    //   两条路都判在这里，是为了让"被拒绝的运行"在任何一条路上都不会留下半个产物。
    if ((*op)->flag_scope_error) {
        if (const std::string why = (*op)->flag_scope_error(params, path); !why.empty()) {
            *reason = why;
            return CallStatus::FlagScopeRefused;
        }
    }
    if (path == ExecutionPath::Execute) {
        if (!(*op)->execute) return CallStatus::NoExecute;
        return CallStatus::Ran;
    }
    if (!(*op)->invoke) return CallStatus::NoInvoke;
    if (context == nullptr) {
        *reason = missing_context_reason(kNeedsWindow, name);
        return CallStatus::ContextRefused;
    }
    if ((*op)->poll) {
        if (const std::string why = (*op)->poll(params, context); !why.empty()) {
            *reason = why;
            return CallStatus::ContextRefused;
        }
    }
    return CallStatus::Ran;
}

}  // namespace

// 特别地：算子注册时的 flag 适用域声明（op.flag_scope_error）在**那一跑之前**判（两条路都判）—— 拒绝
// 就意味着那一跑一次都没跑，所以"被拒绝的运行"不会留下半个产物。
RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem) {
    const CallStatus status = call_operator(name, params, out, ExecutionPath::Execute, nullptr, problem);
    if (status == CallStatus::Ran) return RunStatus::Ok;
    if (status == CallStatus::UnknownOperator) return RunStatus::UnknownOperator;
    if (status == CallStatus::InvalidParams) return RunStatus::InvalidParams;
    if (status == CallStatus::FlagScopeRefused) return RunStatus::FlagScopeRefused;
    return RunStatus::NoExecute;   // execute 路上剩下的只有「这个算子没有 execute 位」这一格
}

// 既有的交互入口：它把 poll 的拒绝折叠成 out.ok = false（这一档调用方读的是 ok，不是状态码），
// 所以窗口派发那一档今天怎么读它、明天还怎么读；要按退出码语义判就问 call_operator()。
InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem) {
    const CallStatus status = call_operator(name, params, out, ExecutionPath::Invoke, &ctx, problem);
    if (status == CallStatus::Ran) return InvokeStatus::Ok;
    if (status == CallStatus::UnknownOperator) return InvokeStatus::UnknownOperator;
    if (status == CallStatus::InvalidParams) return InvokeStatus::InvalidParams;
    if (status == CallStatus::FlagScopeRefused) return InvokeStatus::FlagScopeRefused;
    if (status == CallStatus::NoInvoke) return InvokeStatus::NoInvoke;
    return InvokeStatus::Ok;   // ContextRefused：算子自己说这个上下文里不能跑（out.ok 已经是 false）
}

// ---- 退出码：全仓唯一的一份映射 ----
// 三个读法是**定义**，exit_code_for() 由它们拼出来（不是第二份映射）。
int exit_code_judged(bool judged_ok) { return judged_ok ? kExitJudgedYes : kExitJudgedNo; }
int exit_code_refused() { return kExitRefused; }
int exit_code_no_entry() { return kExitNoEntry; }

int exit_code_for(CallStatus status, const OperatorResult& answer) {
    //   跑过了那一格要看**答案**：判定否是 1，拒绝（什么都没做）是 2 —— 两个都让 ok 为 false，
    //   所以只递一个 ok 进来就等于把那一格丢了。
    if (status == CallStatus::Ran) {
        if (answer.refused) return exit_code_refused();
        return exit_code_judged(answer.ok);
    }
    if (status == CallStatus::NoExecute || status == CallStatus::NoInvoke) return exit_code_no_entry();
    return exit_code_refused();
}

CallStatus call_status_for(RunStatus status) {
    switch (status) {
        case RunStatus::Ok:               return CallStatus::Ran;
        case RunStatus::UnknownOperator:  return CallStatus::UnknownOperator;
        case RunStatus::InvalidParams:    return CallStatus::InvalidParams;
        case RunStatus::FlagScopeRefused: return CallStatus::FlagScopeRefused;
        case RunStatus::NoExecute:        return CallStatus::NoExecute;
    }
    return CallStatus::UnknownOperator;   // 没有第五个值（enum 就是五个）；到不了这里
}

CallStatus call_status_for(InvokeStatus status) {
    switch (status) {
        case InvokeStatus::Ok:               return CallStatus::Ran;
        case InvokeStatus::UnknownOperator:  return CallStatus::UnknownOperator;
        case InvokeStatus::InvalidParams:    return CallStatus::InvalidParams;
        case InvokeStatus::FlagScopeRefused: return CallStatus::FlagScopeRefused;
        case InvokeStatus::NoInvoke:         return CallStatus::NoInvoke;
    }
    return CallStatus::UnknownOperator;   // 同上
}

// ---- 机器可读的那一份（--api-json 读的就是这几句） ----

const std::vector<CallStatus>& call_status_values() {
    static const std::vector<CallStatus> values = {
        CallStatus::Ran, CallStatus::UnknownOperator, CallStatus::InvalidParams,
        CallStatus::FlagScopeRefused, CallStatus::ContextRefused,
        CallStatus::NoExecute, CallStatus::NoInvoke,
    };
    return values;
}

const char* call_status_name(CallStatus status) {
    switch (status) {
        case CallStatus::Ran:              return "Ran";
        case CallStatus::UnknownOperator:  return "UnknownOperator";
        case CallStatus::InvalidParams:    return "InvalidParams";
        case CallStatus::FlagScopeRefused: return "FlagScopeRefused";
        case CallStatus::ContextRefused:   return "ContextRefused";
        case CallStatus::NoExecute:         return "NoExecute";
        case CallStatus::NoInvoke:          return "NoInvoke";
    }
    return "Unknown";
}

namespace {

//   「跑过了」那一维的三个取值：状态是 Ran 时它们才是结局的一部分，而 1 与 2 的差别就在其中两个上
//   （判定否 / 拒绝）。名字就是机读出口那一列的写法。
struct RanAnswer {
    bool ok;
    bool refused;
    const char* name;
};
const RanAnswer kRanAnswers[] = {
    {true, false, "Ran (judged yes)"},
    {false, false, "Ran (judged no)"},
    {false, true, "Ran (refused)"},
};

OperatorResult answer_of(bool judged_ok, bool refused) {
    OperatorResult answer;
    answer.ok = judged_ok;
    answer.refused = refused;
    return answer;
}

//   落到某一码的那些**结局**名（" | " 分隔）。一个结局 = 状态那一维 + 「跑过了」那一维：Ran 是
//   唯一两个码都落得下的状态（判定否 = 1、拒绝 = 2），所以它按那一维列三次；别的状态各一次 ——
//   它们的码在跑起来之前就定了，答案那一维用不上。
//   这一处与 refusal_decls() 问的是同一份映射、同一份结局名：谁再手写一份，就会与它漂开。
std::string outcome_names(int code) {
    std::string out;
    const auto add = [&out](const std::string& name) {
        if (!out.empty()) out += " | ";
        out += name;
    };
    for (CallStatus status : call_status_values()) {
        if (status == CallStatus::Ran) {
            for (const RanAnswer& shape : kRanAnswers) {
                if (exit_code_for(status, answer_of(shape.ok, shape.refused)) == code) add(shape.name);
            }
            continue;
        }
        if (exit_code_for(status, OperatorResult{}) == code) add(call_status_name(status));
    }
    return out;
}

}  // namespace

const std::vector<ExitCodeDecl>& exit_code_decls() {
    //   四行的 outcome 全是**推导**出来的（0 与 1 也问那一份映射）："Ran (judged yes)" 与
    //   "Ran (judged no)" 就是那一维的两行答案，而 "Ran (refused)" 说明**同一个状态**也能落到 2 上。
    static const std::vector<ExitCodeDecl> table = {
        {kExitJudgedYes, outcome_names(kExitJudgedYes),
         "it ran and the judgement was yes"},
        {kExitJudgedNo, outcome_names(kExitJudgedNo),
         "it ran, and the judgement was no (a script that crashed on its own is this one too)"},
        {kExitRefused, outcome_names(kExitRefused),
         "it was refused: nothing was done"},
        {kExitNoEntry, outcome_names(kExitNoEntry),
         "this front end has no such entry"},
    };
    return table;
}

const std::vector<RefusalDecl>& refusal_decls() {
    static const std::vector<RefusalDecl> table = [] {
        std::vector<RefusalDecl> rows;
        for (CallStatus status : call_status_values()) {
            if (status == CallStatus::Ran) {
                //   跑过了那一格也在这一列里：它的答案说"什么都没做"时就是拒绝（判定否那一格不是）。
                for (const RanAnswer& shape : kRanAnswers) {
                    const int code = exit_code_for(status, answer_of(shape.ok, shape.refused));
                    if (code != kExitRefused) continue;
                    rows.push_back(RefusalDecl{shape.name, code});
                }
                continue;
            }
            const int code = exit_code_for(status, OperatorResult{});
            if (code != kExitRefused) continue;      // 「是不是拒绝」问的是那一份映射
            rows.push_back(RefusalDecl{call_status_name(status), code});
        }
        return rows;
    }();
    return table;
}

CallStatus call_operator(const std::string& name, const Params& params, OperatorResult& out,
                         ExecutionPath path, InteractionContext* context, std::string* problem) {
    if (problem != nullptr) problem->clear();
    const Operator* op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, path, context, &op, &reason);
    if (status != CallStatus::Ran) {
        //   一条被拦下的调用的答案与"跑过了但什么都没做"那一次是同一种形状（唯一那个写法）。
        out.refuse(reason);
        if (problem != nullptr) *problem = reason;
        return status;
    }
    if (path == ExecutionPath::Invoke) {
        out = op->invoke(params, *context);
    } else {
        out = op->execute(params);
    }
    switch (answer_refusal_injection()) {
        case AnswerRefusalInjection::Drop:
            //   加这一格之前的行为：拒绝被折进"跑了但判定否"，于是四个前端都报 1。
            out.refused = false;
            out.refusal.clear();
            break;
        case AnswerRefusalInjection::Force:
            //   前端把两档混成一档的那种坏法：只要判定否就冒充"什么都没做"，用的是它自己那一行。
            if (!out.ok && !out.refused) {
                out.refused = true;
                out.refusal = out.log.empty() ? std::string() : out.log.front();
            }
            break;
        case AnswerRefusalInjection::None:
            break;
    }
    return CallStatus::Ran;
}

std::string poll_operator(const std::string& name, const Params& params, ExecutionPath path,
                          const InteractionContext* context) {
    const Operator* op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, path, context, &op, &reason);
    // 「这个前端没有这条入口」不是一个上下文理由：它由调用方按状态读，不是由这句话说的。
    if (status == CallStatus::Ran || status == CallStatus::NoExecute || status == CallStatus::NoInvoke) return {};
    return reason;
}

}  // namespace mmdm