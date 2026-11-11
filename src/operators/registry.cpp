#include "operators/registry.h"
#include "core/env.h"

#include "core/log_line.h"
#include "core/switch.h"
#include "operators/interaction_context.h"
#include "session/app_session.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>

namespace mmdm {

//  报告里那一格的那一行字。逗号后面不留空格：器械那一行的格子是按空白分开的，而这一格是一格。
std::string writes_text(const Writes &writes) {
    if (writes.document && writes.view && writes.history)
        return "{document,view,history}";
    if (writes.document && writes.view)
        return "{document,view}";
    if (writes.document && writes.history)
        return "{document,history}";
    if (writes.view && writes.history)
        return "{view,history}";
    if (writes.document)
        return "{document}";
    if (writes.view)
        return "{view}";
    if (writes.history)
        return "{history}";
    return "{}";
}

bool SwitchCells::the_cell(const std::string &name, bool *on) const {
    for (const Cell &cell : cells) {
        if (cell.name != name)
            continue;
        if (on != nullptr)
            *on = cell.on;
        return true;
    }
    return false;
}

void OperatorResult::refuse(const std::string &why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

Registry &Registry::instance() {
    static Registry registry;
    return registry;
}

bool Registry::add(const Operator &op) { return ops_.emplace(op.name, op).second; }

const Operator *Registry::find(const std::string &name) const {
    const auto it = ops_.find(name);
    return it == ops_.end() ? nullptr : &it->second;
}

std::vector<std::string> Registry::names() const {
    std::vector<std::string> out;
    out.reserve(ops_.size());
    for (const auto &kv : ops_)
        out.push_back(kv.first);
    std::sort(out.begin(), out.end());
    return out;
}

bool add_operator(const Operator &op) { return Registry::instance().add(op); }

std::string not_one_json_object_refusal(const std::string &what) {
    return what +
           ": the text it produced is not one JSON object (this front end builds that text itself, so that is a bug, not a caller error); it is refused rather than handed back as text";
}

namespace {

bool is_reserved_none(const std::string &value) { return value == reserved_none_text(); }

std::string trimmed(const std::string &value) {
    const std::size_t first = value.find_first_not_of(" \t");
    if (first == std::string::npos)
        return {};
    const std::size_t last = value.find_last_not_of(" \t");
    return value.substr(first, last - first + 1);
}

bool is_whole_number(const std::string &value) {
    if (value.empty())
        return false;
    std::size_t i = (value[0] == '+' || value[0] == '-') ? 1 : 0;
    if (i >= value.size())
        return false;
    for (; i < value.size(); ++i) {
        if (value[i] < '0' || value[i] > '9')
            return false;
    }
    return true;
}

bool is_number(const std::string &value) {
    if (value.empty() || value.front() == ' ' || value.back() == ' ')
        return false;
    char *end = nullptr;
    std::strtod(value.c_str(), &end);
    return end != nullptr && *end == '\0';
}

bool is_number_list(const std::string &value, bool whole_only) {
    std::size_t start = 0;
    while (start <= value.size()) {
        const std::size_t comma = value.find(',', start);
        const std::string item =
            trimmed(value.substr(start, comma == std::string::npos ? std::string::npos : comma - start));
        if (item.empty())
            return false;
        if (whole_only ? !is_whole_number(item) : !is_number(item))
            return false;
        if (comma == std::string::npos)
            return true;
        start = comma + 1;
    }
    return false;
}

std::string type_expectation(ParamType type) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Integer:
        return "an integer";
    case ParamType::Number:
        return "a number";
    case ParamType::Switch:
        return switch_expectation();
    case ParamType::Integers:
        return "integers separated by commas";
    case ParamType::Numbers:
        return "numbers separated by commas";
    }
    return "text";
}

std::string not_this_type(const std::string &operator_name, const std::string &param_name, ParamType type,
                          const std::string &value) {
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be " + type_expectation(type) +
           " (got '" + value + "'); nothing was done";
}

bool text_fits(ParamType type, const std::string &value) {
    if (is_reserved_none(value))
        return false;
    switch (type) {
    case ParamType::Integer:
        return is_whole_number(value);
    case ParamType::Number:
        return is_number(value);
    case ParamType::Switch:
        return parse_switch(value, nullptr);
    case ParamType::Integers:
        return is_number_list(value, true);
    case ParamType::Numbers:
        return is_number_list(value, false);
    case ParamType::Text:
        return true;
    }
    return true;
}

}

const char *param_type_name(ParamType type) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Integer:
        return "integer";
    case ParamType::Number:
        return "number";
    case ParamType::Switch:
        return switch_type_name();
    case ParamType::Integers:
        return "integers";
    case ParamType::Numbers:
        return "numbers";
    }
    return "text";
}

std::string param_text_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                               const std::string &value) {
    if (type == ParamType::Text)
        return {};
    if (is_reserved_none(value))
        return {};
    if (text_fits(type, value))
        return {};
    return not_this_type(operator_name, param_name, type, value);
}

std::string param_native_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                 NativeValueKind kind, const std::string &what) {
    if (kind == NativeValueKind::ReservedNone)
        return {};
    if (kind == NativeValueKind::Text)
        return {};
    bool fits = false;
    switch (type) {
    case ParamType::Text:
        fits = false;
        break;
    case ParamType::Integer:
        fits = kind == NativeValueKind::WholeNumber || kind == NativeValueKind::Switch;
        break;
    case ParamType::Number:
        fits =
            kind == NativeValueKind::WholeNumber || kind == NativeValueKind::Number || kind == NativeValueKind::Switch;
        break;
    case ParamType::Switch:
        fits = kind == NativeValueKind::Switch || kind == NativeValueKind::WholeNumber;
        break;
    case ParamType::Integers:
        fits = kind == NativeValueKind::NumberList;
        break;
    case ParamType::Numbers:
        fits = kind == NativeValueKind::NumberList;
        break;
    }
    if (fits)
        return {};
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be " + type_expectation(type) +
           " (got " + what + "); nothing was done";
}

std::string param_text(const Params &params, const std::string &param_name) {
    const auto it = params.find(param_name);
    return it == params.end() ? std::string() : it->second;
}

bool param_named(const Params &params, const std::string &param_name) {
    return params.find(param_name) != params.end();
}

std::string param_integer(const Params &params, const std::string &operator_name, const std::string &param_name,
                          int *out) {
    const auto it = params.find(param_name);
    *out = 0;
    if (it == params.end())
        return {};
    if (!text_fits(ParamType::Integer, it->second)) {
        return not_this_type(operator_name, param_name, ParamType::Integer, it->second);
    }
    *out = static_cast<int>(std::strtol(it->second.c_str(), nullptr, 10));
    return {};
}

std::string param_number(const Params &params, const std::string &operator_name, const std::string &param_name,
                         double *out) {
    const auto it = params.find(param_name);
    *out = 0.0;
    if (it == params.end())
        return {};
    if (!text_fits(ParamType::Number, it->second)) {
        return not_this_type(operator_name, param_name, ParamType::Number, it->second);
    }
    *out = std::strtod(it->second.c_str(), nullptr);
    return {};
}

std::string one_line(const std::string &text) {
    std::string out = text;
    for (char &c : out) {
        if (c == '\n' || c == '\r')
            c = ' ';
    }
    return out;
}

std::string validate_params(const Operator &op, const Params &params) {
    for (const auto &kv : params) {
        bool declared = false;
        for (const auto &spec : op.params)
            declared = declared || spec.name == kv.first;
        if (!declared)
            return "operator '" + op.name + "' has no parameter --" + kv.first;
    }
    for (const auto &spec : op.params) {
        if (spec.required && params.count(spec.name) == 0)
            return "operator '" + op.name + "' requires --" + spec.name;
    }
    for (const auto &spec : op.params) {
        const auto it = params.find(spec.name);
        if (it == params.end())
            continue;
        if (const std::string why = param_text_problem(op.name, spec.name, spec.type, it->second); !why.empty()) {
            return why;
        }
    }
    return {};
}

namespace {

std::string silent_answer_injection() {
    static const std::string injected = [] {
        const char *text = mmdm::environment("MMDM_OPERATOR_SILENT_ANSWER");
        return text == nullptr ? std::string() : std::string(text);
    }();
    return injected;
}

enum class AnswerRefusalInjection { None, Drop, Force };

AnswerRefusalInjection answer_refusal_injection() {
    static const AnswerRefusalInjection injected = [] {
        const char *text = mmdm::environment("MMDM_OPERATOR_ANSWER_REFUSAL");
        if (text == nullptr)
            return AnswerRefusalInjection::None;
        const std::string name(text);
        if (name == "drop")
            return AnswerRefusalInjection::Drop;
        if (name == "force")
            return AnswerRefusalInjection::Force;
        return AnswerRefusalInjection::None;
    }();
    return injected;
}

void finish_the_answer(const std::string &name, OperatorResult &out) {
    const std::string silent = silent_answer_injection();
    if (!silent.empty() && silent == name && !out.ok && !out.refused)
        out.log.clear();
    if (!out.ok && !out.refused && out.log.empty()) {
        out.log.push_back(
            log_line(LogLevel::Fail, "operator '" + name +
                                         "' judged no but its answer carries no line at all:"
                                         " an answer that says nothing is not a verdict (this line is the registry's,"
                                         " not the operator's)"));
    }
    switch (answer_refusal_injection()) {
    case AnswerRefusalInjection::Drop:
        out.refused = false;
        out.refusal.clear();
        break;
    case AnswerRefusalInjection::Force:
        if (!out.ok && !out.refused) {
            out.refused = true;
            out.refusal = out.log.empty() ? std::string() : out.log.front();
        }
        break;
    case AnswerRefusalInjection::None:
        break;
    }
}

}

namespace {

CallStatus the_gate(const std::string &name, const Params &params, const Operator **op, std::string *reason) {
    *op = Registry::instance().find(name);
    if (*op == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**op, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    if ((*op)->rules_of_the_call) {
        if (const std::string why = (*op)->rules_of_the_call(params); !why.empty()) {
            *reason = why;
            return CallStatus::FlagScopeRefused;
        }
    }
    return CallStatus::Ran;
}

std::string no_implementation_here(const std::string &name) {
    return "operator '" + name +
           "': refusing: this name carries one implementation and it is not the one this"
           " call comes in on; nothing was done";
}

}

ExitCode exit_code_judged(bool judged_ok) { return judged_ok ? kExitJudgedYes : kExitJudgedNo; }
ExitCode exit_code_refused() { return kExitRefused; }
ExitCode exit_code_no_entry() { return kExitNoEntry; }

int exit_status(ExitCode code) { return static_cast<int>(code); }

ExitCode exit_code_for(CallStatus status, const OperatorResult &answer) {
    if (status == CallStatus::Ran) {
        if (answer.refused)
            return exit_code_refused();
        return exit_code_judged(answer.ok);
    }
    return exit_code_refused();
}

const std::vector<CallStatus> &call_status_values() {
    static const std::vector<CallStatus> values = {
        CallStatus::Ran,
        CallStatus::UnknownOperator,
        CallStatus::InvalidParams,
        CallStatus::FlagScopeRefused,
        CallStatus::ContextRefused,
    };
    return values;
}

const char *call_status_name(CallStatus status) {
    switch (status) {
    case CallStatus::Ran:
        return "Ran";
    case CallStatus::UnknownOperator:
        return "UnknownOperator";
    case CallStatus::InvalidParams:
        return "InvalidParams";
    case CallStatus::FlagScopeRefused:
        return "FlagScopeRefused";
    case CallStatus::ContextRefused:
        return "ContextRefused";
    }
    return "Unknown";
}

namespace {

constexpr const char *kFailPrefix = "[FAIL] ";

}

std::string call_status_text(CallStatus status, bool ok) {
    switch (status) {
    case CallStatus::Ran:
        return ok ? "ok" : "operator-failed";
    case CallStatus::UnknownOperator:
        return "unknown-operator";
    case CallStatus::InvalidParams:
        return "invalid-params";
    case CallStatus::FlagScopeRefused:
        return "flag-scope-refused";
    case CallStatus::ContextRefused:
        return "operator-failed";
    }
    return "?";
}

std::string first_fail_text(const std::vector<std::string> &log) {
    for (const std::string &line : log) {
        if (line.compare(0, std::strlen(kFailPrefix), kFailPrefix) == 0) {
            return line.substr(std::strlen(kFailPrefix));
        }
    }
    return std::string();
}

std::string joined_log_text(const std::vector<std::string> &log) {
    std::string out;
    for (const std::string &line : log) {
        if (!out.empty())
            out += "\n";
        out += line;
    }
    return out;
}

namespace {

struct RanAnswer {
    bool ok;
    bool refused;
    const char *name;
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

std::string outcome_names(int code) {
    std::string out;
    const auto add = [&out](const std::string &name) {
        if (!out.empty())
            out += " | ";
        out += name;
    };
    for (CallStatus status : call_status_values()) {
        if (status == CallStatus::Ran) {
            for (const RanAnswer &shape : kRanAnswers) {
                if (exit_code_for(status, answer_of(shape.ok, shape.refused)) == code)
                    add(shape.name);
            }
            continue;
        }
        if (exit_code_for(status, OperatorResult{}) == code)
            add(call_status_name(status));
    }
    return out;
}

}

const std::vector<ExitCodeDecl> &exit_code_decls() {
    static const std::vector<ExitCodeDecl> table = {
        {"judged_yes", kExitJudgedYes, outcome_names(kExitJudgedYes), "it ran and the judgement was yes"},
        {"judged_no", kExitJudgedNo, outcome_names(kExitJudgedNo),
         "it ran, and the judgement was no (a script that crashed on its own is this one too)"},
        {"refused", kExitRefused, outcome_names(kExitRefused), "it was refused: nothing was done"},
        {"no_entry", kExitNoEntry, "the names this front end has", "this front end has no such name"},
    };
    return table;
}

const std::vector<RefusalDecl> &refusal_decls() {
    static const std::vector<RefusalDecl> table = [] {
        std::vector<RefusalDecl> rows;
        for (CallStatus status : call_status_values()) {
            if (status == CallStatus::Ran) {
                for (const RanAnswer &shape : kRanAnswers) {
                    const int code = exit_code_for(status, answer_of(shape.ok, shape.refused));
                    if (code != kExitRefused)
                        continue;
                    rows.push_back(RefusalDecl{shape.name, code});
                }
                continue;
            }
            const int code = exit_code_for(status, OperatorResult{});
            if (code != kExitRefused)
                continue;
            rows.push_back(RefusalDecl{call_status_name(status), code});
        }
        return rows;
    }();
    return table;
}

namespace {

//  监听者回调正跑着的那几层：说出去的时候加一层，说完减一层，异常也减 —— 监听者里再进口的那一次摞在
//  它上面，于是"表正在被迭代"这件事在里外两层都成立。
struct TheListenerIsRunning {
    explicit TheListenerIsRunning(int &the_depth) : depth(the_depth) { ++depth; }
    ~TheListenerIsRunning() { --depth; }
    TheListenerIsRunning(const TheListenerIsRunning &) = delete;
    TheListenerIsRunning &operator=(const TheListenerIsRunning &) = delete;
    int &depth;
};

}

OperatorDoor &OperatorDoor::instance() {
    static OperatorDoor door;
    return door;
}

bool OperatorDoor::listen(OperatorCallListener &listener) {
    if (a_listener_is_running_ > 0)
        return false;
    if (std::find(listeners_.begin(), listeners_.end(), &listener) != listeners_.end())
        return false;
    listeners_.push_back(&listener);
    return true;
}

bool OperatorDoor::stop_listening(OperatorCallListener &listener) {
    if (a_listener_is_running_ > 0)
        return false;
    const auto it = std::find(listeners_.begin(), listeners_.end(), &listener);
    if (it == listeners_.end())
        return false;
    listeners_.erase(it);
    return true;
}

OperatorDoor::ScriptAccess::ScriptAccess(SessionLender &lender) {
    OperatorDoor::instance().lenders_.push_back(&lender);
}

OperatorDoor::ScriptAccess::~ScriptAccess() {
    std::vector<SessionLender *> &lenders = OperatorDoor::instance().lenders_;
    if (!lenders.empty())
        lenders.pop_back();
}

OperatorDoor::ScriptScope::ScriptScope(SessionLender &lender) : ScriptAccess(lender) {
    OperatorDoor::instance().open_the_scope(std::string(), false);
}

OperatorDoor::ScriptScope::~ScriptScope() {
    //  析构里不放异常出去：作用域收尾说给监听者的那一段，抛了也照样把口那一格收干净。
    try {
        OperatorDoor::instance().shut_the_scope(true);
    } catch (...) {
    }
}

SessionLender *OperatorDoor::the_lender_of_this_script() const { return lenders_.empty() ? nullptr : lenders_.back(); }

const std::string &OperatorDoor::the_surface_of_this_call() const {
    static const std::string kNone;
    for (auto it = surfaces_.rbegin(); it != surfaces_.rend(); ++it) {
        if (!it->empty())
            return *it;
    }
    return kNone;
}

void OperatorDoor::open_the_scope(const std::string &surface, bool it_is_a_call) {
    depth_++;
    surfaces_.push_back(surface);
    if (depth_ > 1)
        return;
    ++the_scope_number_;
    the_depth_of_the_scope_ = depth_;
    the_scope_ = OperatorScopeReport{};
    the_scope_.it_was_one_call = it_is_a_call;
}

void OperatorDoor::shut_the_scope(bool tell_the_listeners) {
    if (!surfaces_.empty())
        surfaces_.pop_back();
    if (depth_ > 1) {
        --depth_;
        return;
    }
    //  收尾不改任何东西：这一段写过什么，读的人下一次问时自己按值的身份取，不靠这里补一次刷新。
    const OperatorScopeReport the_scope = the_scope_;
    the_scope_ = OperatorScopeReport{};
    const bool tell = tell_the_listeners && !listeners_.empty();
    //  说给监听者的时候这一层还开着：它在回调里再进口的那一次是这一层里的内层（深度 2），于是那一次收尾时
    //  没有谁再被告知 —— 重入到这一层就停住，而它做的那件事算在这一层的收尾里。说完才放掉这一层。
    struct TheDepthGoesDownAtTheEnd {
        int &depth;
        ~TheDepthGoesDownAtTheEnd() { --depth; }
    } the_depth_goes_down_at_the_end{depth_};
    if (tell)
        say_the_scope_closed(the_scope);
}

void OperatorDoor::say_the_scope_closed(const OperatorScopeReport &the_scope) {
    const TheListenerIsRunning running(a_listener_is_running_);
    for (OperatorCallListener *listener : listeners_)
        listener->note_the_scope_closed(the_scope);
}

void OperatorDoor::say_the_call(const OperatorCallEvent &the_call) {
    const TheListenerIsRunning running(a_listener_is_running_);
    for (OperatorCallListener *listener : listeners_)
        listener->note_the_call(the_call);
}

CallStatus OperatorDoor::run_the_call(const std::string &name, const Params &params, OperatorResult &out,
                                      WritingContext &context, LandTheEdit &landing, const Operator *&the_operator) {
    std::string reason;
    CallStatus status = the_gate(name, params, &the_operator, &reason);
    if (status == CallStatus::Ran && !the_operator->has_an_invoke_answer()) {
        reason = no_implementation_here(name);
        status = CallStatus::FlagScopeRefused;
    }
    if (status == CallStatus::Ran && the_operator->refuses) {
        if (const std::string why = the_operator->refuses(params, context.read); !why.empty()) {
            reason = why;
            status = CallStatus::ContextRefused;
        }
    }
    if (status != CallStatus::Ran) {
        out.refuse(reason);
        return status;
    }
    //  一次调用只有一条路：存下来的那一条实现。它收哪一份上下文由它自己的签名说，口不替它再分一次。
    out = the_operator->implementation_(params, context);
    //  这一笔编辑落在这里：写编辑数据的算子不压撤销格，它只把新值与这一笔的账交给落地点；成格的是这一层
    //  作用域收尾时推的那一次检查点。
    const bool it_wrote_the_edit = !out.the_edits.empty();
    for (TheEditThisCall &one : out.the_edits)
        landing.take_the_edit(std::move(one.value), one.delta);
    out.the_edits.clear();
    finish_the_answer(name, out);
    //  写下了编辑数据的那一条调用在这里告诉会话它做了什么：这一句排在落下之后，于是它记下的那一份状态
    //  是这一笔之后的那一份；排在实现体里就会在作用域收之前问，读到的是这一笔之前的那一份。
    if (it_wrote_the_edit)
        context.session.note_what_this_call_did(name, out);
    //  文本那一格是答案的一个读者：谁读文本谁生成它，口不替不读的人付那几字节。
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, OperatorResult &out,
                              WritingContext &context, LandTheEdit &landing, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    const bool watched = !listeners_.empty();
    const std::chrono::steady_clock::time_point began =
        watched ? std::chrono::steady_clock::now() : std::chrono::steady_clock::time_point{};
    const long long generation_before = context.session.session_generation();
    open_the_scope(context.read.surface, true);
    const int depth = depth_;
    const Operator *op = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_the_call(name, params, out, context, landing, op);
        if (status != CallStatus::Ran && problem != nullptr)
            *problem = out.refusal;
        the_scope_.calls++;
        if (depth > the_scope_.deepest)
            the_scope_.deepest = depth;
        //  这一层作用域里最后一条声明了写编辑数据的调用：收尾那一次检查点压出来的那一格就是它的名字。
        //  推不推不看这一格 —— 值动没动是检查点自己的判据，而写编辑数据的调用未必这么自称（一条按键算子
        //  转手去做的那一笔就不在它自己的写面上）。
        if (status == CallStatus::Ran && op != nullptr && op->declaration.writes.document)
            the_scope_.last_write = name;
        const long long generation_after = context.session.session_generation();
        if (watched) {
            OperatorCallEvent the_call;
            the_call.name = name;
            the_call.params = params;
            the_call.writes = op == nullptr ? kWritesNothing : op->declaration.writes;
            the_call.depth = depth;
            the_call.status = status;
            the_call.answer = out;
            the_call.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - began).count();
            the_call.session_generation_before = generation_before;
            the_call.session_generation_after = generation_after;
            say_the_call(the_call);
        }
    } catch (...) {
        context.session.the_call_ended();
        shut_the_scope(false);
        throw;
    }
    context.session.the_call_ended();
    shut_the_scope(true);
    return status;
}

}
