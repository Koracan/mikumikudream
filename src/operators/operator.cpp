#include "operators/operator.h"

#include "core/switch.h"
#include "core/text_builder.h"
#include "operators/param.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace operators {

namespace {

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

//   One value stored in place as the alternative its declaration names, after the declaration is known to take that
//   kind: the one place a fill decides what a call carries. A name the declaration does not carry is not carried, and
//   neither is a value whose kind or length it does not take.
template <class Value> void store(Params &params, const Operator &op, std::string_view name, const Value &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    constexpr bool a_text =
        std::same_as<Value, std::string_view> || std::same_as<Value, const char *> || std::same_as<Value, std::string>;
    constexpr bool a_whole = std::same_as<Value, long long> || std::same_as<Value, int>;
    constexpr bool a_real = std::same_as<Value, double> || std::same_as<Value, float>;
    bool takes = false;
    if constexpr (a_text)
        takes = spec->type == ParamType::Text;
    else if constexpr (a_whole)
        takes = spec->type == ParamType::Integer || spec->type == ParamType::Number;
    else if constexpr (a_real)
        takes = spec->type == ParamType::Number || spec->type == ParamType::Integer;
    else if constexpr (std::same_as<Value, Numbers>)
        takes = spec->type == ParamType::Numbers && (spec->count == 0 || spec->count == value.count);
    else
        takes = spec->type == ParamTypeOf<Value>::type;
    if (!takes)
        return;
    ParamValue *slot = slot_of(params, *spec);
    if (slot == nullptr)
        return;
    if constexpr (a_text) {
        *slot = std::string_view(value);
    } else if constexpr (a_whole) {
        if (spec->type == ParamType::Integer)
            *slot = static_cast<long long>(value);
        else
            *slot = static_cast<double>(value);
    } else if constexpr (a_real) {
        if (spec->type == ParamType::Number)
            *slot = static_cast<double>(value);
        else
            *slot = static_cast<long long>(value);
    } else {
        *slot = value;
    }
}

}

const char *param_type_name(ParamType type) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Texts:
        return "texts";
    case ParamType::TextGroups:
        return "groups";
    case ParamType::Integer:
        return "integer";
    case ParamType::Number:
        return "number";
    case ParamType::Switch:
        return switch_type_name();
    case ParamType::Numbers:
        return "numbers";
    case ParamType::ChannelCurves:
        return "curves";
    case ParamType::PoseGroups:
        return "poses";
    }
    return "text";
}

void put_param(Params &params, const Operator &op, std::string_view param_name, std::string_view value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const char *value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const std::string &value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, long long value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, int value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, double value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, bool value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const Numbers &value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const Texts &value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const TextGroups &value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const ChannelCurves &value) {
    store(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const PoseGroups &value) {
    store(params, op, param_name, value);
}

std::string validate_params(const Operator &op, const Params &params) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (declared_param(op, params.entries[at].name) == nullptr)
            return TextBuilder()
                .literal("operator '")
                .literal(op.name)
                .literal("' has no parameter --")
                .literal(params.entries[at].name)
                .take();
        for (std::uint8_t other = static_cast<std::uint8_t>(at + 1); other < params.count; other++) {
            if (params.entries[at].name == params.entries[other].name)
                return TextBuilder()
                    .literal("operator '")
                    .literal(op.name)
                    .literal("' was given --")
                    .literal(params.entries[at].name)
                    .literal(" twice")
                    .take();
        }
    }
    for (const OperatorParam &spec : op.params) {
        if (spec.required && given_param(params, spec.name) == nullptr)
            return TextBuilder()
                .literal("operator '")
                .literal(op.name)
                .literal("' requires --")
                .literal(spec.name)
                .take();
    }
    return {};
}

bool is_a_promised_name(std::string_view name) { return !name.empty() && name.front() != '_'; }

}
}
