#include "operators/registry.h"
#include "core/env.h"

#include "core/switch.h"
#include "operators/interaction_context.h"

#include <algorithm>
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

std::string missing_context_reason(unsigned requirement, const std::string &operator_name) {
    switch (requirement) {
    case kNeedsWindow:
        return operator_name +
               ": refusing: this entry needs a window to run in and this call carries no interactive context at all (ctx == nullptr), so nothing was done";
    case kNeedsSession:
        return operator_name +
               ": refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session to act on and nothing was done";
    case kNeedsIkConstraintGraph:
        return operator_name +
               ": refusing: the interactive context carries no IK constraint graph (ctx.ik_graph == nullptr), so there is no graph to act on and nothing was done";
    default:
        break;
    }
    return operator_name + ": refusing: the interactive context is missing something this entry needs";
}

std::string missing_interface_layer_reason(const std::string &what) {
    return what +
           ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

std::string not_one_json_object_refusal(const std::string &what) {
    return what +
           ": the text it produced is not one JSON object (this front end builds that text itself, so that is a bug, not a caller error); it is refused rather than handed back as text";
}

std::function<std::string(const Params &, const InteractionContext *)> needs_context(unsigned requirements,
                                                                                     const std::string &operator_name) {
    return [requirements, operator_name](const Params &, const InteractionContext *context) -> std::string {
        if (requirements == 0)
            return {};
        if (context == nullptr)
            return missing_context_reason(kNeedsWindow, operator_name);
        if ((requirements & kNeedsSession) != 0 && context->scene == nullptr && context->scene_read == nullptr) {
            return missing_context_reason(kNeedsSession, operator_name);
        }
        if ((requirements & kNeedsIkConstraintGraph) != 0 && context->ik_graph == nullptr &&
            context->ik_graph_read == nullptr) {
            return missing_context_reason(kNeedsIkConstraintGraph, operator_name);
        }
        return {};
    };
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

const char *the_way_in_words(Way way) {
    return way == Way::Invoke ? "the interactive way (invoke)" : "the headless way (execute)";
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

}

std::string param_way_problem(const std::string &operator_name, const OperatorParam &spec, Way way) {
    Ways honoured = spec.ways;
    if ((honoured & kAsAPinOnTheSessionWay) != 0)
        honoured |= kWayInvoke;
    if (honoured == kWaysNotWritten)
        return {};
    const Ways this_way = way == Way::Invoke ? kWayInvoke : kWayExecute;
    if ((honoured & this_way) != 0)
        return {};
    return "operator '" + operator_name + "': refusing: --" + spec.name + " is a parameter of " +
           the_way_in_words(way == Way::Invoke ? Way::Execute : Way::Invoke) + " and this call is on " +
           the_way_in_words(way) + ", so it would be taken and silently ignored; nothing was done";
}

namespace {

CallStatus gate(const std::string &name, const Params &params, Way way, const InteractionContext *context,
                const Operator **op, std::string *reason) {
    *op = Registry::instance().find(name);
    if (*op == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**op, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    if ((*op)->preflight.rules_of_the_way) {
        const WayRuleAnswer answer = (*op)->preflight.rules_of_the_way(params, way);
        if (!answer.why.empty()) {
            *reason = answer.why;
            return answer.status;
        }
    }
    if (way == Way::Execute) {
        if (!(*op)->execute)
            return CallStatus::NoExecute;
        return CallStatus::Ran;
    }
    if (!(*op)->has_an_invoke_answer())
        return CallStatus::NoInvoke;
    if (context == nullptr) {
        *reason = missing_context_reason(kNeedsWindow, name);
        return CallStatus::ContextRefused;
    }
    if ((*op)->preflight.rules_of_the_context) {
        if (const std::string why = (*op)->preflight.rules_of_the_context(params, context); !why.empty()) {
            *reason = why;
            return CallStatus::ContextRefused;
        }
    }
    return CallStatus::Ran;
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
    if (status == CallStatus::NoExecute || status == CallStatus::NoInvoke)
        return exit_code_no_entry();
    return exit_code_refused();
}

const std::vector<CallStatus> &call_status_values() {
    static const std::vector<CallStatus> values = {
        CallStatus::Ran,
        CallStatus::UnknownOperator,
        CallStatus::InvalidParams,
        CallStatus::FlagScopeRefused,
        CallStatus::ContextRefused,
        CallStatus::NoExecute,
        CallStatus::NoInvoke,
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
    case CallStatus::NoExecute:
        return "NoExecute";
    case CallStatus::NoInvoke:
        return "NoInvoke";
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
        {"no_entry", kExitNoEntry, outcome_names(kExitNoEntry), "this front end has no such entry"},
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

CallStatus call_operator(const std::string &name, const Params &params, OperatorResult &out, Way way,
                         InteractionContext *context, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    const Operator *op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, way, context, &op, &reason);
    if (status != CallStatus::Ran) {
        out.refuse(reason);
        if (problem != nullptr)
            *problem = reason;
        return status;
    }
    if (way == Way::Invoke) {
        //  带着会改会话的那一半，就把借条上多出来的那一层交给它；只带只看的那一半，它连那一层的名字都没有。
        out = op->does ? op->does(params, *context) : op->reads(params, *context);
    } else {
        out = op->execute(params);
    }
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
    return CallStatus::Ran;
}

std::string poll_operator(const std::string &name, const Params &params, Way way, const InteractionContext *context) {
    const Operator *op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, way, context, &op, &reason);
    if (status == CallStatus::Ran || status == CallStatus::NoExecute || status == CallStatus::NoInvoke)
        return {};
    return reason;
}

}
