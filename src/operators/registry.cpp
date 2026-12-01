#include "operators/registry.h"

#include "core/switch.h"
#include "core/text_builder.h"

#include <algorithm>

namespace mmdm {
namespace operators {

namespace {

std::string type_expectation(ParamType type, std::uint8_t count) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Texts:
        return "a list of text";
    case ParamType::TextGroups:
        return "a list of groups, a group a list of names";
    case ParamType::Integer:
        return "an integer";
    case ParamType::Number:
        return "a number";
    case ParamType::Switch:
        return "a bool";
    case ParamType::Integers:
    case ParamType::Numbers:
        if (count == 0)
            return "a list of numbers";
        return TextBuilder().literal("a list of ").integer(count).literal(" numbers").take();
    case ParamType::ChannelCurves:
        return "a map of channel name to four numbers";
    case ParamType::PoseGroups:
        return "a list of candidates, a candidate a dict of bone name to the x,y,z,w quaternion a key on it carries";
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
        const std::size_t named = split_csv(param.values).size();
        if (param.type == ParamType::ChannelCurves && named > kChannelCurvesAtMost)
            return false;
    }
    return ops_.emplace(op.name, op).second;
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

bool add_operator(const Operator &op) { return Registry::instance().add(op); }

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
    case ParamType::Integers:
        return "integers";
    case ParamType::Numbers:
        return "numbers";
    case ParamType::ChannelCurves:
        return "curves";
    case ParamType::PoseGroups:
        return "poses";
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
    case ParamType::Texts:
        fits = kind == NativeValueKind::TextList;
        break;
    case ParamType::TextGroups:
        fits = kind == NativeValueKind::TextGroups;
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
    case ParamType::PoseGroups:
        fits = kind == NativeValueKind::PoseMaps;
        break;
    }
    if (fits)
        return {};
    return TextBuilder()
        .literal("operator '")
        .literal(operator_name)
        .literal("': refusing: --")
        .literal(param_name)
        .literal(" must be ")
        .literal(type_expectation(type, 0))
        .literal(" (got ")
        .literal(what)
        .literal("); nothing was done")
        .take();
}

std::string numbers_problem(const std::string &operator_name, const std::string &param_name, std::uint8_t wanted,
                            std::uint8_t got) {
    return TextBuilder()
        .literal("operator '")
        .literal(operator_name)
        .literal("': refusing: --")
        .literal(param_name)
        .literal(" must be a list of ")
        .integer(wanted)
        .literal(" numbers (got a list of ")
        .integer(got)
        .literal("); nothing was done")
        .take();
}

const Operator &operator_named(std::string_view name) {
    static const Operator nothing{"", OperatorVisibility::Internal};
    const Operator *found = Registry::instance().find(name);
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
