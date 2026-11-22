#include "operators/registry.h"

#include "core/switch.h"

#include <algorithm>

namespace mmdm {
namespace operators {

namespace {

std::string type_expectation(ParamType type, std::uint8_t count) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Integer:
        return "an integer";
    case ParamType::Number:
        return "a number";
    case ParamType::Switch:
        return "a bool";
    case ParamType::Integers:
    case ParamType::Numbers:
        return count == 0 ? std::string("a list of numbers") : "a list of " + std::to_string(count) + " numbers";
    case ParamType::ChannelCurves:
        return "a map of channel name to four numbers";
    }
    return "text";
}

const OperatorParam *declared_param(const Operator &op, std::string_view name) {
    for (const OperatorParam &spec : op.params) {
        if (spec.name == name)
            return &spec;
    }
    return nullptr;
}

//   The one entry a name stands for, appended when the call does not carry it yet: the name written into it is the
//   declaration's own, so a Params never holds a key of its own and a text value is a view of what the caller handed.
ParamValue *slot_of(Params &params, const OperatorParam &spec) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name == spec.name)
            return &params.entries[at].value;
    }
    if (params.count >= kParamsAtMost)
        return nullptr;
    GivenParam &entry = params.entries[params.count++];
    entry.name = spec.name;
    return &entry.value;
}

void store_text(Params &params, const Operator &op, std::string_view name, std::string_view value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Text)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

//   A number is stored as the alternative the declaration names: a whole number that a number parameter carries becomes
//   that number, and a number an integer parameter carries is cut to a whole one, which is what it always was.
void store_number(Params &params, const Operator &op, std::string_view name, long long whole, double real) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    ParamValue *slot = slot_of(params, *spec);
    if (slot == nullptr)
        return;
    if (spec->type == ParamType::Integer)
        *slot = whole;
    else if (spec->type == ParamType::Number)
        *slot = real;
}

void store_flag(Params &params, const Operator &op, std::string_view name, bool value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Switch)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

void store_channel_curves(Params &params, const Operator &op, std::string_view name, const ChannelCurves &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::ChannelCurves)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

void store_list(Params &params, const Operator &op, std::string_view name, const Numbers &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Integers && spec->type != ParamType::Numbers)
        return;
    if (spec->count != 0 && spec->count != value.count)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

}

Registry &Registry::instance() {
    static Registry registry;
    return registry;
}

bool Registry::add(const Operator &op) {
    //   A call carries twelve parameters and no more, so a declaration that outgrows that is refused here rather than
    //   losing a value at the door. A channel map carries as many channels as its closed set names, so a set wider than
    //   the value is refused in the same place.
    if (op.params.size() > kParamsAtMost)
        return false;
    for (const OperatorParam &param : op.params) {
        if (param.type == ParamType::ChannelCurves && split_csv(param.values).size() > kChannelCurvesAtMost)
            return false;
    }
    return ops_.emplace(op.name, op).second;
}

const Operator *Registry::find(const std::string &name) const {
    const auto it = ops_.find(name);
    return it == ops_.end() ? nullptr : &it->second;
}

std::vector<std::string> Registry::names() const {
    std::vector<std::string> out;
    out.reserve(ops_.size());
    for (const auto &entry : ops_)
        out.push_back(entry.first);
    std::sort(out.begin(), out.end());
    return out;
}

bool add_operator(const Operator &op) { return Registry::instance().add(op); }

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
    case ParamType::ChannelCurves:
        return "curves";
    }
    return "text";
}

std::string native_kind_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                NativeValueKind kind, const std::string &what) {
    if (kind == NativeValueKind::Text && type == ParamType::Text)
        return {};
    bool fits = false;
    switch (type) {
    case ParamType::Text:
        break;
    case ParamType::Integer:
        fits = kind == NativeValueKind::WholeNumber;
        break;
    case ParamType::Number:
        fits = kind == NativeValueKind::WholeNumber || kind == NativeValueKind::Number;
        break;
    case ParamType::Switch:
        fits = kind == NativeValueKind::Switch;
        break;
    case ParamType::Integers:
    case ParamType::Numbers:
        fits = kind == NativeValueKind::NumberList;
        break;
    case ParamType::ChannelCurves:
        fits = kind == NativeValueKind::ChannelMap;
        break;
    }
    if (fits)
        return {};
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be " + type_expectation(type, 0) +
           " (got " + what + "); nothing was done";
}

std::string numbers_problem(const std::string &operator_name, const std::string &param_name, std::uint8_t wanted,
                            std::uint8_t got) {
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be a list of " +
           std::to_string(wanted) + " numbers (got a list of " + std::to_string(got) + "); nothing was done";
}

const Operator &operator_named(std::string_view name) {
    static const Operator nothing{"", OperatorVisibility::Internal};
    const Operator *found = Registry::instance().find(std::string(name));
    return found == nullptr ? nothing : *found;
}

std::string_view param_text(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const std::string_view *text = std::get_if<std::string_view>(&params.entries[at].value);
        return text == nullptr ? std::string_view() : *text;
    }
    return std::string_view();
}

long long param_integer(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const long long *number = std::get_if<long long>(&params.entries[at].value);
        return number == nullptr ? 0 : *number;
    }
    return 0;
}

double param_number(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const double *number = std::get_if<double>(&params.entries[at].value);
        return number == nullptr ? 0.0 : *number;
    }
    return 0.0;
}

bool param_switch(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const bool *flag = std::get_if<bool>(&params.entries[at].value);
        return flag != nullptr && *flag;
    }
    return false;
}

NumbersView param_numbers(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const Numbers *list = std::get_if<Numbers>(&params.entries[at].value);
        return list == nullptr ? NumbersView() : NumbersView{list->value.data(), list->count};
    }
    return NumbersView();
}

const ChannelCurves *param_curves(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        return std::get_if<ChannelCurves>(&params.entries[at].value);
    }
    return nullptr;
}

bool param_named(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name == param_name)
            return true;
    }
    return false;
}

void put_param(Params &params, const Operator &op, std::string_view param_name, std::string_view value) {
    store_text(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const char *value) {
    store_text(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const std::string &value) {
    store_text(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, long long value) {
    store_number(params, op, param_name, value, static_cast<double>(value));
}

void put_param(Params &params, const Operator &op, std::string_view param_name, int value) {
    store_number(params, op, param_name, value, static_cast<double>(value));
}

void put_param(Params &params, const Operator &op, std::string_view param_name, double value) {
    store_number(params, op, param_name, static_cast<long long>(value), value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, bool value) {
    store_flag(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const Numbers &value) {
    store_list(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const ChannelCurves &value) {
    store_channel_curves(params, op, param_name, value);
}

std::vector<std::string> split_csv(const std::string &declared) {
    std::vector<std::string> values;
    std::string text = declared;
    while (!text.empty()) {
        const std::size_t comma = text.find(',');
        values.push_back(text.substr(0, comma));
        if (comma == std::string::npos)
            break;
        text = text.substr(comma + 1);
    }
    return values;
}

std::string validate_params(const Operator &op, const Params &params) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (declared_param(op, params.entries[at].name) == nullptr)
            return "operator '" + op.name + "' has no parameter --" + std::string(params.entries[at].name);
        for (std::uint8_t other = static_cast<std::uint8_t>(at + 1); other < params.count; other++) {
            if (params.entries[at].name == params.entries[other].name)
                return "operator '" + op.name + "' was given --" + std::string(params.entries[at].name) + " twice";
        }
    }
    for (const OperatorParam &spec : op.params) {
        if (spec.required && !param_named(params, spec.name))
            return "operator '" + op.name + "' requires --" + spec.name;
    }
    return {};
}

}
}
