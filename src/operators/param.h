#pragma once

#include "operators/operator.h"

#include <concepts>
#include <cstdint>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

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

//   A parameter's read: what the call carries, turned into what an implementation asks for. A scalar reads as itself or
//   as its own zero, a fixed field reads as where it stands in the call (nullptr when the call gave none), and a list
//   reads as a view into the call's own field, so a text view lives exactly as long as the call does.
template <class Value> struct ParamKind {
    using Stored = Value;

    static Value read(const Params &params, std::string_view name) {
        const Value *value = given_as<Value>(params, name);
        return value == nullptr ? Value() : *value;
    }
};

template <class Value> struct ParamKind<const Value *> {
    using Stored = Value;

    static const Value *read(const Params &params, std::string_view name) { return given_as<Value>(params, name); }
};

template <> struct ParamKind<TextsView> {
    using Stored = Texts;

    static TextsView read(const Params &params, std::string_view name) {
        const Texts *value = given_as<Texts>(params, name);
        return value == nullptr ? TextsView() : TextsView{value->value.data(), value->count};
    }
};

template <> struct ParamKind<NumbersView> {
    using Stored = Numbers;

    static NumbersView read(const Params &params, std::string_view name) {
        const Numbers *value = given_as<Numbers>(params, name);
        return value == nullptr ? NumbersView() : NumbersView{value->value.data(), value->count};
    }
};

//   A closed set of texts a declaration names, whether the caller picks one of them or one per channel.
template <class Value>
concept carried_as_a_value_list = std::same_as<Value, std::string_view> || std::same_as<Value, const ChannelCurves *>;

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

//   One parameter of an operator: the name and the type the call carries it as, written once. The read is operator(),
//   whether the call carried it is named(), and the declaration it becomes is required() or optional().
template <class Value> struct Param {
    std::string_view name;

    constexpr explicit Param(std::string_view param_name) : name(param_name) {}

    Value operator()(const Params &params) const { return ParamKind<Value>::read(params, name); }
    bool named(const Params &params) const { return given_param(params, name) != nullptr; }

    OperatorParam required(std::string help) const { return declare(true, std::move(help)); }
    OperatorParam optional(std::string help) const { return declare(false, std::move(help)); }

    //   A number list declares how many numbers it carries; a text or a channel map declares the closed set it takes.
    OperatorParam required(std::string help, std::uint8_t count) const
        requires std::same_as<Value, NumbersView>
    {
        return declare(true, std::move(help), {}, count);
    }
    OperatorParam optional(std::string help, std::uint8_t count) const
        requires std::same_as<Value, NumbersView>
    {
        return declare(false, std::move(help), {}, count);
    }
    OperatorParam required(std::string help, std::vector<std::string> values) const
        requires carried_as_a_value_list<Value>
    {
        return declare(true, std::move(help), std::move(values));
    }
    OperatorParam optional(std::string help, std::vector<std::string> values) const
        requires carried_as_a_value_list<Value>
    {
        return declare(false, std::move(help), std::move(values));
    }
    template <class Count>
        requires std::same_as<Count, bool>
    OperatorParam required(std::string, Count) const = delete;
    template <class Count>
        requires std::same_as<Count, bool>
    OperatorParam optional(std::string, Count) const = delete;

  private:
    //   The declaration this parameter becomes: what a closed set or a number list carries arrives beside the help, and
    //   nothing else tells a required declaration from an optional one.
    OperatorParam declare(bool required, std::string help, std::vector<std::string> values = {},
                          std::uint8_t count = 0) const {
        OperatorParam param(std::string(name), required, std::move(help),
                            ParamTypeOf<typename ParamKind<Value>::Stored>::type, std::move(values));
        param.count = count;
        return param;
    }
};

//   A fill that stands on the same name and type the declaration does. A value the parameter does not take, and a text
//   that dies with the call, are refused here, at the point that wrote them.
template <class Reading, class Value>
    requires a_fill_for<Reading, Value>
void put_param(Params &params, const Operator &op, const Param<Reading> &param, Value &&value) {
    put_param(params, op, param.name, std::forward<Value>(value));
}

//   Every fixed parameter of the table: the name in the call and the type it is carried as, each written once.
inline constexpr Param<bool> kAlt{"alt"};
inline constexpr Param<bool> kAttached{"attached"};
inline constexpr Param<bool> kAxes{"axes"};
inline constexpr Param<long long> kBlendSteps{"blend_steps"};
inline constexpr Param<std::string_view> kBone{"bone"};
inline constexpr Param<long long> kBoneIndex{"bone"};
inline constexpr Param<TextsView> kBones{"bones"};
inline constexpr Param<std::string_view> kButton{"button"};
inline constexpr Param<long long> kBytes{"bytes"};
inline constexpr Param<double> kCameraAspect{"camera_aspect"};
inline constexpr Param<const PoseGroups *> kCandidates{"candidates"};
inline constexpr Param<std::string_view> kChain{"chain"};
inline constexpr Param<std::string_view> kComponent{"component"};
inline constexpr Param<bool> kConfirming{"confirming"};
inline constexpr Param<bool> kCtrl{"ctrl"};
inline constexpr Param<NumbersView> kCurve{"curve"};
inline constexpr Param<bool> kDelete{"delete"};
inline constexpr Param<std::string_view> kDevice{"device"};
inline constexpr Param<double> kDistance{"distance"};
inline constexpr Param<bool> kDriven{"driven"};
inline constexpr Param<double> kDx{"dx"};
inline constexpr Param<double> kDy{"dy"};
inline constexpr Param<std::string_view> kEncoding{"encoding"};
inline constexpr Param<NumbersView> kExtent{"extent"};
inline constexpr Param<long long> kFirstFrame{"first_frame"};
inline constexpr Param<std::string_view> kFormat{"format"};
inline constexpr Param<double> kFov{"fov"};
inline constexpr Param<long long> kFrame{"frame"};
inline constexpr Param<long long> kFrames{"frames"};
inline constexpr Param<std::string_view> kGesture{"gesture"};
inline constexpr Param<bool> kGizmo{"gizmo"};
inline constexpr Param<NumbersView> kGoalWorld{"goal_world"};
inline constexpr Param<bool> kGrid{"grid"};
inline constexpr Param<const TextGroups *> kGroups{"groups"};
inline constexpr Param<long long> kHandle{"handle"};
inline constexpr Param<long long> kHeight{"height"};
inline constexpr Param<bool> kHeld{"held"};
inline constexpr Param<std::string_view> kHeldBatch{"held"};
inline constexpr Param<std::string_view> kHex{"hex"};
inline constexpr Param<long long> kHoldSteps{"hold_steps"};
inline constexpr Param<std::string_view> kIdentity{"identity"};
inline constexpr Param<long long> kIndex{"index"};
inline constexpr Param<const ChannelCurves *> kInterpolation{"interpolation"};
inline constexpr Param<long long> kK{"k"};
inline constexpr Param<std::string_view> kKey{"key"};
inline constexpr Param<std::string_view> kLabel{"label"};
inline constexpr Param<long long> kLastFrame{"last_frame"};
inline constexpr Param<NumbersView> kLookAt{"look_at"};
inline constexpr Param<double> kMinDepthCm{"min_depth_cm"};
inline constexpr Param<std::string_view> kMode{"mode"};
inline constexpr Param<std::string_view> kModel{"model"};
inline constexpr Param<TextsView> kModels{"models"};
inline constexpr Param<std::string_view> kMorph{"morph"};
inline constexpr Param<std::string_view> kMotion{"motion"};
inline constexpr Param<std::string_view> kName{"name"};
inline constexpr Param<std::string_view> kNode{"node"};
inline constexpr Param<bool> kOn{"on"};
inline constexpr Param<std::string_view> kOutput{"output"};
inline constexpr Param<std::string_view> kOutputDir{"output_dir"};
inline constexpr Param<bool> kOverlay{"overlay"};
inline constexpr Param<std::string_view> kPanel{"panel"};
inline constexpr Param<bool> kPartColours{"part_colours"};
inline constexpr Param<std::string_view> kPath{"path"};
inline constexpr Param<TextsView> kPaths{"paths"};
inline constexpr Param<bool> kPerspective{"perspective"};
inline constexpr Param<std::string_view> kPhase{"phase"};
inline constexpr Param<bool> kPlaying{"playing"};
inline constexpr Param<NumbersView> kPoint{"point"};
inline constexpr Param<std::string_view> kPreview{"preview"};
inline constexpr Param<std::string_view> kProfile{"profile"};
inline constexpr Param<double> kPx{"px"};
inline constexpr Param<double> kPy{"py"};
inline constexpr Param<double> kPz{"pz"};
inline constexpr Param<double> kReachCm{"reach_cm"};
inline constexpr Param<NumbersView> kRotation{"rotation"};
inline constexpr Param<std::string_view> kRow{"row"};
inline constexpr Param<double> kRw{"rw"};
inline constexpr Param<double> kRx{"rx"};
inline constexpr Param<double> kRy{"ry"};
inline constexpr Param<double> kRz{"rz"};
inline constexpr Param<long long> kSamples{"samples"};
inline constexpr Param<std::string_view> kScope{"scope"};
inline constexpr Param<std::string_view> kSeed{"seed"};
inline constexpr Param<bool> kShift{"shift"};
inline constexpr Param<std::string_view> kSpecDir{"spec_dir"};
inline constexpr Param<long long> kStartFrame{"start_frame"};
inline constexpr Param<long long> kSteps{"steps"};
inline constexpr Param<std::string_view> kTargetBone{"target_bone"};
inline constexpr Param<std::string_view> kTargetModel{"target_model"};
inline constexpr Param<long long> kTo{"to"};
inline constexpr Param<NumbersView> kTranslation{"translation"};
inline constexpr Param<double> kValue{"value"};
inline constexpr Param<double> kWeight{"weight"};
inline constexpr Param<long long> kWidth{"width"};
inline constexpr Param<double> kX{"x"};
inline constexpr Param<double> kY{"y"};

}
}
