#pragma once

#include "operators/operator.h"

#include <concepts>
#include <cstdint>
#include <string>
#include <string_view>
#include <type_traits>

namespace mmdm {
namespace operators {

//   The value a call gave a parameter, or nullptr when it gave none: the one lookup every typed read stands on.
inline const ParamValue *given_param(const Params &params, std::string_view param_name) {
    for (std::uint8_t at = 0; at < params.count; at++) {
        if (params.entries[at].name == param_name)
            return &params.entries[at].value;
    }
    return nullptr;
}

template <class Value> const Value *given_as(const Params &params, std::string_view param_name) {
    const ParamValue *value = given_param(params, param_name);
    return value == nullptr ? nullptr : std::get_if<Value>(value);
}

//   The type a declaration names for the alternative a call carries.
template <class Stored> struct ParamTypeOf;
template <> struct ParamTypeOf<std::string_view> {
    static constexpr ParamType type = ParamType::Text;
};
template <> struct ParamTypeOf<Texts> {
    static constexpr ParamType type = ParamType::Texts;
};
template <> struct ParamTypeOf<TextGroups> {
    static constexpr ParamType type = ParamType::TextGroups;
};
template <> struct ParamTypeOf<long long> {
    static constexpr ParamType type = ParamType::Integer;
};
template <> struct ParamTypeOf<double> {
    static constexpr ParamType type = ParamType::Number;
};
template <> struct ParamTypeOf<bool> {
    static constexpr ParamType type = ParamType::Switch;
};
template <> struct ParamTypeOf<Numbers> {
    static constexpr ParamType type = ParamType::Numbers;
};
template <> struct ParamTypeOf<ChannelCurves> {
    static constexpr ParamType type = ParamType::ChannelCurves;
};
template <> struct ParamTypeOf<PoseGroups> {
    static constexpr ParamType type = ParamType::PoseGroups;
};

//   What a fill may hand a parameter: a text is a view, a literal, or a string the caller owns (a temporary would leave
//   the call holding a view into something that dies before the operator runs), a whole number fills an integer or a
//   number, a number fills only a number, and a fixed field fills its own kind.
template <class Value>
constexpr bool fills_as_text =
    std::convertible_to<Value, std::string_view> &&
    !(std::same_as<std::remove_cvref_t<Value>, std::string> && !std::is_lvalue_reference_v<Value &&>);

template <class Value>
constexpr bool fills_as_whole =
    std::same_as<std::remove_cvref_t<Value>, long long> || std::same_as<std::remove_cvref_t<Value>, int>;

//   A number parameter takes every number a call carries: a whole number and a single-precision one widen into the
//   double the call keeps, and a double fills it as it stands.
template <class Value>
constexpr bool fills_as_number = fills_as_whole<Value> || std::same_as<std::remove_cvref_t<Value>, float> ||
                                 std::same_as<std::remove_cvref_t<Value>, double>;

template <class Stored, class Value> constexpr bool a_fill_of = std::same_as<std::remove_cvref_t<Value>, Stored>;
template <class Value> constexpr bool a_fill_of<std::string_view, Value> = fills_as_text<Value>;
template <class Value> constexpr bool a_fill_of<long long, Value> = fills_as_whole<Value>;
template <class Value> constexpr bool a_fill_of<double, Value> = fills_as_number<Value>;

}
}
