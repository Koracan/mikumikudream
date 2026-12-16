#pragma once

#include "operators/operator.h"

#include <concepts>
#include <cstdint>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>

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

//   What a fixed parameter carries: a value type is its own stored type, and a pointer reading names the value it
//   reads through the call without owning it.
template <class Value> struct ParamKind {
    using Stored = Value;
};

template <class Value> struct ParamKind<const Value *> {
    using Stored = Value;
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

//   Whether a value may fill a parameter that reads as this type: what the read asks for and what the call carries are
//   one entry of ParamKind apart.
template <class Reading, class Value>
concept a_fill_for = a_fill_of<typename ParamKind<Reading>::Stored, Value>;

static_assert(a_fill_for<std::string_view, const std::string &>, "a string the caller owns fills a text");
static_assert(!a_fill_for<std::string_view, std::string &&>, "a temporary string has no life to lend the call");
static_assert(!a_fill_for<long long, double>, "a number does not fill an integer");
static_assert(a_fill_for<double, float>, "a single-precision number fills a number");

//   One named parameter a dynamic front fills by its declared type.
template <class Value> struct Param {
    std::string_view name;

    constexpr explicit Param(std::string_view param_name) : name(param_name) {}
};

//   A fill that stands on the same name and type the declaration does. A value the parameter does not take, and a text
//   that dies with the call, are refused here, at the point that wrote them.
template <class Reading, class Value>
    requires a_fill_for<Reading, Value>
void put_param(Params &params, const Operator &op, const Param<Reading> &param, Value &&value) {
    put_param(params, op, param.name, std::forward<Value>(value));
}

//   Every fixed parameter of the table: the name in the call and the type it is carried as, each written once.
inline constexpr Param<bool> kAttached{"attached"};
inline constexpr Param<std::string_view> kBone{"bone"};
inline constexpr Param<std::string_view> kButton{"button"};
inline constexpr Param<std::string_view> kComponent{"component"};
inline constexpr Param<bool> kConfirming{"confirming"};
inline constexpr Param<bool> kCtrl{"ctrl"};
inline constexpr Param<long long> kFrame{"frame"};
inline constexpr Param<long long> kFrames{"frames"};
inline constexpr Param<std::string_view> kGesture{"gesture"};
inline constexpr Param<long long> kHeight{"height"};
inline constexpr Param<bool> kHeld{"held"};
inline constexpr Param<std::string_view> kHeldBatch{"held"};
inline constexpr Param<const ChannelCurves *> kInterpolation{"interpolation"};
inline constexpr Param<std::string_view> kKey{"key"};
inline constexpr Param<std::string_view> kMode{"mode"};
inline constexpr Param<std::string_view> kModel{"model"};
inline constexpr Param<std::string_view> kMorph{"morph"};
inline constexpr Param<std::string_view> kName{"name"};
inline constexpr Param<bool> kOn{"on"};
inline constexpr Param<std::string_view> kPanel{"panel"};
inline constexpr Param<std::string_view> kPhase{"phase"};
inline constexpr Param<bool> kPlaying{"playing"};
inline constexpr Param<std::string_view> kRow{"row"};
inline constexpr Param<bool> kShift{"shift"};
inline constexpr Param<long long> kSteps{"steps"};
inline constexpr Param<double> kValue{"value"};
inline constexpr Param<double> kWeight{"weight"};
inline constexpr Param<long long> kWidth{"width"};
inline constexpr Param<double> kX{"x"};
inline constexpr Param<double> kY{"y"};

}
}
