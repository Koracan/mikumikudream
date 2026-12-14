#include "operators/registry.h"

#include "core/switch.h"
#include "core/text_builder.h"

#include <algorithm>
#include <stdexcept>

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

void store_text(Params &params, const Operator &op, std::string_view name, std::string_view value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Text)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

void store_texts(Params &params, const Operator &op, std::string_view name, const Texts &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Texts)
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

void store_pose_groups(Params &params, const Operator &op, std::string_view name, const PoseGroups &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::PoseGroups)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

void store_text_groups(Params &params, const Operator &op, std::string_view name, const TextGroups &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::TextGroups)
        return;
    if (ParamValue *slot = slot_of(params, *spec); slot != nullptr)
        *slot = value;
}

void store_list(Params &params, const Operator &op, std::string_view name, const Numbers &value) {
    const OperatorParam *spec = declared_param(op, name);
    if (spec == nullptr)
        return;
    if (spec->type != ParamType::Numbers)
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

void Registry::add(const Operator &op) {
    //   A call carries twelve parameters and no more, so a declaration that outgrows that is refused here rather than
    //   losing a value at the door. A channel map carries as many channels as its closed set names, so a set wider than
    //   the value is refused in the same place.
    if (op.name.empty())
        throw std::logic_error("an operator entered the table without a name");
    if (op.summary.empty())
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' entered the table without a summary")
                                   .take());
    if (!op.declares_data)
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' entered the table without declaring its data")
                                   .take());
    if (op.params.size() > kParamsAtMost)
        throw std::logic_error(TextBuilder()
                                   .literal("operator '")
                                   .literal(op.name)
                                   .literal("' declares more parameters than a call can carry")
                                   .take());
    for (const OperatorParam &param : op.params) {
        if (param.type == ParamType::ChannelCurves && param.values.size() > kChannelCurvesAtMost)
            throw std::logic_error(TextBuilder()
                                       .literal("operator '")
                                       .literal(op.name)
                                       .literal("' declares a channel map wider than its value")
                                       .take());
    }
    if (!ops_.emplace(op.name, op).second)
        throw std::logic_error(
            TextBuilder().literal("two operators entered the table under one name: ").literal(op.name).take());
}

const Operator *Registry::find(std::string_view name) const {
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

void add_operator(const Operator &op) { Registry::instance().add(op); }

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

const Operator *operator_named(std::string_view name) { return Registry::instance().find(name); }

std::string_view param_text(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const std::string_view *text = std::get_if<std::string_view>(&params.entries[at].value);
        return text == nullptr ? std::string_view() : *text;
    }
    return std::string_view();
}

TextsView param_texts(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        const Texts *list = std::get_if<Texts>(&params.entries[at].value);
        return list == nullptr ? TextsView() : TextsView{list->value.data(), list->count};
    }
    return TextsView();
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

const PoseGroups *param_pose_groups(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        return std::get_if<PoseGroups>(&params.entries[at].value);
    }
    return nullptr;
}

const TextGroups *param_text_groups(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name != param_name)
            continue;
        return std::get_if<TextGroups>(&params.entries[at].value);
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

void put_param(Params &params, const Operator &op, std::string_view param_name, const Texts &value) {
    store_texts(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const TextGroups &value) {
    store_text_groups(params, op, param_name, value);
}

void put_param(Params &params, const Operator &op, std::string_view param_name, const PoseGroups &value) {
    store_pose_groups(params, op, param_name, value);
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
        if (spec.required && !param_named(params, spec.name))
            return TextBuilder()
                .literal("operator '")
                .literal(op.name)
                .literal("' requires --")
                .literal(spec.name)
                .take();
    }
    return {};
}

}
}
