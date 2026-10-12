#include "operators/registry.h"

#include "operators/interaction_context.h"

#include <algorithm>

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
    if ((*op)->flag_scope_error) {
        if (const std::string why = (*op)->flag_scope_error(params); !why.empty()) {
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

// 特别地：算子注册时的 flag 适用域声明（op.flag_scope_error）在 execute **之前**判 —— 拒绝就意味着
// execute 一次都没跑，所以"被拒绝的运行"不会留下半个产物。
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

int exit_code_for(CallStatus status, bool judged_ok) {
    if (status == CallStatus::Ran) return exit_code_judged(judged_ok);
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

// 落到某一码的那些状态名（" | " 分隔；判否那一行带 judged_ok=false）。
std::string outcome_names(int code) {
    std::string out;
    for (CallStatus status : call_status_values()) {
        if (exit_code_for(status, true) != code && exit_code_for(status, false) != code) continue;
        if (!out.empty()) out += " | ";
        out += call_status_name(status);
    }
    return out;
}

}  // namespace

const std::vector<ExitCodeDecl>& exit_code_decls() {
    static const std::vector<ExitCodeDecl> table = {
        {kExitJudgedYes, "Ran (judged yes)",
         "it ran and the judgement was yes"},
        {kExitJudgedNo, "Ran (judged no)",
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
            const int code = exit_code_for(status, false);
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
        out.ok = false;
        out.log = {log_line(LogLevel::Fail, reason)};
        if (problem != nullptr) *problem = reason;
        return status;
    }
    if (path == ExecutionPath::Invoke) {
        out = op->invoke(params, *context);
    } else {
        out = op->execute(params);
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
