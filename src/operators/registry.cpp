#include "operators/registry.h"

#include "core/switch.h"

#include <algorithm>
#include <cstdlib>

namespace mmdm {
namespace operators {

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
    }
    return "text";
}

const char *data_type_name(DataType type) {
    switch (type) {
    case DataType::Integer:
        return "int";
    case DataType::Number:
        return "number";
    case DataType::Boolean:
        return "bool";
    case DataType::Text:
        return "string";
    case DataType::List:
        return "list";
    case DataType::Object:
        return "object";
    }
    return "string";
}

std::string native_kind_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                NativeValueKind kind, const std::string &what) {
    //  A str is the canonical text of every parameter, and nothing names a value here: both are always taken.
    if (kind == NativeValueKind::ReservedNone)
        return {};
    if (kind == NativeValueKind::Text)
        return {};
    bool fits = false;
    switch (type) {
    case ParamType::Text:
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

const std::string &param_text(const Params &params, const std::string &param_name) {
    static const std::string empty;
    const auto it = params.find(param_name);
    return it == params.end() ? empty : it->second;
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
    if (!text_fits(ParamType::Integer, it->second))
        return not_this_type(operator_name, param_name, ParamType::Integer, it->second);
    *out = static_cast<int>(std::strtol(it->second.c_str(), nullptr, 10));
    return {};
}

std::string param_number(const Params &params, const std::string &operator_name, const std::string &param_name,
                         double *out) {
    const auto it = params.find(param_name);
    *out = 0.0;
    if (it == params.end())
        return {};
    if (!text_fits(ParamType::Number, it->second))
        return not_this_type(operator_name, param_name, ParamType::Number, it->second);
    *out = std::strtod(it->second.c_str(), nullptr);
    return {};
}

std::string validate_params(const Operator &op, const Params &params) {
    for (const auto &entry : params) {
        bool declared = false;
        for (const auto &spec : op.params)
            declared = declared || spec.name == entry.first;
        if (!declared)
            return "operator '" + op.name + "' has no parameter --" + entry.first;
    }
    for (const auto &spec : op.params) {
        if (spec.required && params.count(spec.name) == 0)
            return "operator '" + op.name + "' requires --" + spec.name;
    }
    for (const auto &spec : op.params) {
        const auto it = params.find(spec.name);
        if (it == params.end())
            continue;
        if (const std::string why = param_text_problem(op.name, spec.name, spec.type, it->second); !why.empty())
            return why;
    }
    return {};
}

}
}
