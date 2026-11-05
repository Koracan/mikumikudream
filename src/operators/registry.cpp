#include "operators/registry.h"
#include "core/env.h"

#include "core/switch.h"
#include "operators/interaction_context.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>

namespace mmdm {

std::string log_line(LogLevel level, const std::string &text) {
    const char *tag = "INFO";
    switch (level) {
    case LogLevel::Ok:
        tag = "OK";
        break;
    case LogLevel::Warn:
        tag = "WARN";
        break;
    case LogLevel::Fail:
        tag = "FAIL";
        break;
    case LogLevel::Info:
        break;
    }
    return std::string("[") + tag + "] " + text;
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

std::string missing_interface_layer_reason(const std::string &what) {
    return what +
           ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

std::string not_one_json_object_refusal(const std::string &what) {
    return what +
           ": the text it produced is not one JSON object (this front end builds that text itself, so that is a bug, not a caller error); it is refused rather than handed back as text";
}

InteractionContext context_copy_at_frame(const InteractionContext &base, std::int32_t frame) {
    InteractionContext copy = base;
    copy.frame = frame;
    return copy;
}

InteractionContext context_copy_with_selection(const InteractionContext &base, const BoneSelection &selection) {
    InteractionContext copy = base;
    copy.selection = &selection;
    return copy;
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
        {"no_entry", kExitNoEntry, "the front end's own entry table", "this front end has no such entry"},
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

//  监听者回调正在跑的那一格：口说出去的时候置上，说完清掉，异常也清掉 —— 于是下一个调用照常进行。
struct TheListenerIsRunning {
    explicit TheListenerIsRunning(bool &the_flag) : flag(the_flag) { flag = true; }
    ~TheListenerIsRunning() { flag = false; }
    TheListenerIsRunning(const TheListenerIsRunning &) = delete;
    TheListenerIsRunning &operator=(const TheListenerIsRunning &) = delete;
    bool &flag;
};

std::string a_listener_may_not_call(const std::string &name) {
    return "operator '" + name +
           "': refusing: a listener on the operator call door called an operator from inside its own report;"
           " nothing was done";
}

}

OperatorDoor &OperatorDoor::instance() {
    static OperatorDoor door;
    return door;
}

bool OperatorDoor::listen(OperatorCallListener &listener) {
    if (a_listener_is_running_)
        return false;
    if (std::find(listeners_.begin(), listeners_.end(), &listener) != listeners_.end())
        return false;
    listeners_.push_back(&listener);
    return true;
}

bool OperatorDoor::stop_listening(OperatorCallListener &listener) {
    if (a_listener_is_running_)
        return false;
    const auto it = std::find(listeners_.begin(), listeners_.end(), &listener);
    if (it == listeners_.end())
        return false;
    listeners_.erase(it);
    return true;
}

void OperatorDoor::note_the_one_of_this_call_is_taken() { the_one_is_taken_ = true; }

OperatorDoor::ScriptAccess::ScriptAccess(SessionAccess &access) {
    OperatorDoor::instance().accesses_.push_back(&access);
}

OperatorDoor::ScriptAccess::~ScriptAccess() {
    std::vector<SessionAccess *> &accesses = OperatorDoor::instance().accesses_;
    if (!accesses.empty())
        accesses.pop_back();
}

OperatorDoor::ScriptScope::ScriptScope(Session &session, SessionAccess &access) : ScriptAccess(access) {
    OperatorDoor::instance().open_the_scope(session, std::string(), false);
}

OperatorDoor::ScriptScope::~ScriptScope() {
    //  析构里不放异常出去：作用域收尾说给监听者的那一段，抛了也照样把口那一格收干净。
    try {
        OperatorDoor::instance().shut_the_scope(true);
    } catch (...) {
    }
}

SessionAccess *OperatorDoor::the_access_of_this_script() const {
    return accesses_.empty() ? nullptr : accesses_.back();
}

const std::string &OperatorDoor::the_surface_of_this_call() const {
    static const std::string kNone;
    for (auto it = surfaces_.rbegin(); it != surfaces_.rend(); ++it) {
        if (!it->empty())
            return *it;
    }
    return kNone;
}

void OperatorDoor::open_the_scope(Session &session, const std::string &surface, bool it_is_a_call) {
    depth_++;
    surfaces_.push_back(surface);
    if (depth_ > 1)
        return;
    ++the_scope_number_;
    the_one_is_taken_ = false;
    the_depth_of_the_scope_ = depth_;
    the_scope_ = OperatorScopeReport{};
    the_scope_.it_was_one_call = it_is_a_call;
    the_session_of_this_scope_ = &session;
    the_scope_.session_generation_before = session.session_generation();
    the_scope_.session_generation_after = the_scope_.session_generation_before;
}

void OperatorDoor::shut_the_scope(bool tell_the_listeners) {
    if (!surfaces_.empty())
        surfaces_.pop_back();
    if (--depth_ > 0)
        return;
    const OperatorScopeReport the_scope = the_scope_;
    Session *const session = the_session_of_this_scope_;
    the_scope_ = OperatorScopeReport{};
    the_session_of_this_scope_ = nullptr;
    if (!tell_the_listeners)
        return;
    //  这一段写过会话：会话自己重算一次派生格（一次最外层作用域至多一次），再轮到监听者听。
    if (session != nullptr && the_scope.session_written)
        session->note_the_scope_closed(the_scope);
    if (listeners_.empty())
        return;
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
                                      InteractionContext &context, const Operator *&the_operator) {
    std::string reason;
    CallStatus status = the_gate(name, params, &the_operator, &reason);
    if (status == CallStatus::Ran && !the_operator->has_an_invoke_answer()) {
        reason = no_implementation_here(name);
        status = CallStatus::FlagScopeRefused;
    }
    if (status == CallStatus::Ran && the_operator->rules_of_the_context) {
        if (const std::string why = the_operator->rules_of_the_context(params, context); !why.empty()) {
            reason = why;
            status = CallStatus::ContextRefused;
        }
    }
    if (status != CallStatus::Ran) {
        out.refuse(reason);
        return status;
    }
    //  带着会改会话的那一半，就把借条上多出来的那一层交给它；只带只看的那一半，它连那一层的名字都没有。
    if (the_operator->does_) {
        //  这一条带着写的那一半：这一次调用就是一次撤销，手势开在答案之前、收在答案之后（抛出去也收）。
        context.writable_session.begin_an_edit_gesture(name);
        try {
            out = the_operator->does_(params, context);
        } catch (...) {
            context.writable_session.end_an_edit_gesture();
            throw;
        }
        context.writable_session.end_an_edit_gesture();
    } else {
        out = the_operator->reads_(params, context);
    }
    finish_the_answer(name, out);
    //  文本那一格是答案的一个读者：有类型时由口在返回前写成它。
    if (out.answer.typed())
        out.data_json = out.answer.text();
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, OperatorResult &out,
                              InteractionContext &context, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    //  监听者里再进口是被点名的拒绝，而且这一次不再说给监听者：说给它就是从监听者里再进一次。
    if (a_listener_is_running_) {
        out.refuse(a_listener_may_not_call(name));
        if (problem != nullptr)
            *problem = out.refusal;
        return CallStatus::FlagScopeRefused;
    }
    const bool watched = !listeners_.empty();
    const std::chrono::steady_clock::time_point began =
        watched ? std::chrono::steady_clock::now() : std::chrono::steady_clock::time_point{};
    const long long generation_before = context.writable_session.session_generation();
    open_the_scope(context.writable_session, context.surface, true);
    const int depth = depth_;
    const Operator *op = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_the_call(name, params, out, context, op);
        if (status != CallStatus::Ran && problem != nullptr)
            *problem = out.refusal;
        the_scope_.calls++;
        if (depth > the_scope_.deepest)
            the_scope_.deepest = depth;
        //  这一段里跑过一条带着写那一半的算子（含它里面再调的），以及这一段自己那一条调用有没有写过会话：
        //  答案里那一格，与解释器读的是同一格，口不另判。里面那几笔写是那条算子的事，它自己收过尾。
        if (status == CallStatus::Ran && op != nullptr && !op->readonly())
            the_scope_.a_writing_half_ran = true;
        const bool this_scopes_own_call =
            the_scope_.it_was_one_call ? depth == the_depth_of_the_scope_ : depth == the_depth_of_the_scope_ + 1;
        if (this_scopes_own_call && status == CallStatus::Ran && out.changed_edit_data)
            the_scope_.session_written = true;
        the_scope_.session_generation_after = context.writable_session.session_generation();
        if (watched) {
            OperatorCallEvent the_call;
            the_call.name = name;
            the_call.params = params;
            the_call.readonly = op == nullptr || op->readonly();
            the_call.depth = depth;
            the_call.status = status;
            the_call.answer = out;
            the_call.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - began).count();
            the_call.session_generation_before = generation_before;
            the_call.session_generation_after = the_scope_.session_generation_after;
            say_the_call(the_call);
        }
    } catch (...) {
        shut_the_scope(false);
        throw;
    }
    shut_the_scope(true);
    return status;
}

}
