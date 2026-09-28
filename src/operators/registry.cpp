#include "operators/registry.h"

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

// 三种拒绝里「未知算子」那一种（文本只在这里拼一份：票 27 之前 main.cpp 与 embedded_python.cpp
// 各拼一份，两边一致靠的是巧合而不是结构）。
void fill_unknown_operator(const std::string& name, OperatorResult& out, std::string* problem) {
    const std::string reason = "unknown operator: " + name;
    if (problem != nullptr) *problem = reason;
    out.ok = false;
    out.log = {log_line(LogLevel::Fail, reason)};
}

// 票 32：execute 与 invoke 共用的**前两个阶段**（validate_params -> flag_scope_error）。
// 顺序与文本一个字都没动（票 06/27 的纪律）：两条入口走的是同一个判定、同一段点名文本。
// 返回 RunStatus::Ok = 两个阶段都过了。
RunStatus check_params_and_flags(const Operator& op, const Params& params, OperatorResult& out,
                                 std::string* problem) {
    if (const std::string reason = validate_params(op, params); !reason.empty()) {
        if (problem != nullptr) *problem = reason;
        out.ok = false;
        out.log = {log_line(LogLevel::Fail, reason)};
        return RunStatus::InvalidParams;
    }
    if (op.flag_scope_error) {
        if (const std::string reason = op.flag_scope_error(params); !reason.empty()) {
            if (problem != nullptr) *problem = reason;
            out.ok = false;
            out.log = {log_line(LogLevel::Fail, reason)};
            return RunStatus::FlagScopeRefused;
        }
    }
    return RunStatus::Ok;
}

}  // namespace

// ---- 票 06：运行一个算子的唯一入口（顺序与理由写在 registry.h）----
//
// 这是**三个前端的共用入口**：CLI 与 Python 都调它，"同一个判定、同一段文本"只有在这里成立。
// 特别地：算子注册时的 flag 适用域声明（op.flag_scope_error）在 execute **之前**判 —— 拒绝就意味着
// execute 一次都没跑，所以"被拒绝的运行"不会留下半个产物（票 29 的同一纪律）。
RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem) {
    if (problem != nullptr) problem->clear();
    const Operator* op = Registry::instance().find(name);
    if (op == nullptr) {
        fill_unknown_operator(name, out, problem);
        return RunStatus::UnknownOperator;
    }

    const RunStatus stage = check_params_and_flags(*op, params, out, problem);
    if (stage != RunStatus::Ok) return stage;

    if (!op->execute) return RunStatus::NoExecute;
    out = op->execute(params);
    return RunStatus::Ok;
}

// ---- 票 32：交互入口（invoke）。与 execute **同一批**前两阶段（同一份文本），
//      然后走 op.invoke；没有 invoke 的算子给 NoInvoke（与 NoExecute 对称）。----
InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem) {
    if (problem != nullptr) problem->clear();
    const Operator* op = Registry::instance().find(name);
    if (op == nullptr) {
        fill_unknown_operator(name, out, problem);
        return InvokeStatus::UnknownOperator;
    }

    const RunStatus stage = check_params_and_flags(*op, params, out, problem);
    if (stage == RunStatus::InvalidParams) return InvokeStatus::InvalidParams;
    if (stage == RunStatus::FlagScopeRefused) return InvokeStatus::FlagScopeRefused;

    if (!op->invoke) return InvokeStatus::NoInvoke;
    out = op->invoke(params, ctx);
    return InvokeStatus::Ok;
}

}  // namespace mmdm
