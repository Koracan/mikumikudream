#pragma once

#include "operators/operator.h"

#include <concepts>
#include <cstdint>
#include <string>
#include <string_view>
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

//   The type a declaration names for the alternative the call carries, written once for each alternative.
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

//   One parameter's type: the alternative a call stores it as, and the one read that turns that alternative into what
//   an implementation asks for. A name and its type stand together here, so a declaration and every read of it cannot
//   disagree; a text read is a view into what the caller handed the boundary, so it lives exactly as long as the call.
template <class Value> struct ParamKind;

template <> struct ParamKind<std::string_view> {
    using Stored = std::string_view;
    static std::string_view read(const Params &params, std::string_view name) {
        const std::string_view *value = given_as<std::string_view>(params, name);
        return value == nullptr ? std::string_view() : *value;
    }
};

template <> struct ParamKind<TextsView> {
    using Stored = Texts;
    static TextsView read(const Params &params, std::string_view name) {
        const Texts *value = given_as<Texts>(params, name);
        return value == nullptr ? TextsView() : TextsView{value->value.data(), value->count};
    }
};

template <> struct ParamKind<const TextGroups *> {
    using Stored = TextGroups;
    static const TextGroups *read(const Params &params, std::string_view name) {
        return given_as<TextGroups>(params, name);
    }
};

template <> struct ParamKind<long long> {
    using Stored = long long;
    static long long read(const Params &params, std::string_view name) {
        const long long *value = given_as<long long>(params, name);
        return value == nullptr ? 0 : *value;
    }
};

template <> struct ParamKind<double> {
    using Stored = double;
    static double read(const Params &params, std::string_view name) {
        const double *value = given_as<double>(params, name);
        return value == nullptr ? 0.0 : *value;
    }
};

template <> struct ParamKind<bool> {
    using Stored = bool;
    static bool read(const Params &params, std::string_view name) {
        const bool *value = given_as<bool>(params, name);
        return value != nullptr && *value;
    }
};

template <> struct ParamKind<NumbersView> {
    using Stored = Numbers;
    static NumbersView read(const Params &params, std::string_view name) {
        const Numbers *value = given_as<Numbers>(params, name);
        return value == nullptr ? NumbersView() : NumbersView{value->value.data(), value->count};
    }
};

template <> struct ParamKind<const ChannelCurves *> {
    using Stored = ChannelCurves;
    static const ChannelCurves *read(const Params &params, std::string_view name) {
        return given_as<ChannelCurves>(params, name);
    }
};

template <> struct ParamKind<const PoseGroups *> {
    using Stored = PoseGroups;
    static const PoseGroups *read(const Params &params, std::string_view name) {
        return given_as<PoseGroups>(params, name);
    }
};

//   A closed set of texts a declaration names, whether the caller picks one of them or one per channel.
template <class Value>
concept carried_as_a_value_list = std::same_as<Value, std::string_view> || std::same_as<Value, const ChannelCurves *>;

//   One parameter of an operator: the name and the type the call carries it as, written once. The read is operator(),
//   whether the call carried it is named(), and the declaration it becomes is required() or optional().
template <class Value> struct Param {
    std::string_view name;

    constexpr explicit Param(std::string_view param_name) : name(param_name) {}

    Value operator()(const Params &params) const { return ParamKind<Value>::read(params, name); }
    bool named(const Params &params) const { return given_param(params, name) != nullptr; }

    OperatorParam required(std::string help) const { return declaration(std::move(help), true); }
    OperatorParam optional(std::string help) const { return declaration(std::move(help), false); }

    //   A number list declares how many numbers it carries; a text or a channel map declares the closed set it takes.
    OperatorParam required(std::string help, std::uint8_t count) const
        requires std::same_as<Value, NumbersView>
    {
        return declaration(std::move(help), true, count);
    }
    OperatorParam optional(std::string help, std::uint8_t count) const
        requires std::same_as<Value, NumbersView>
    {
        return declaration(std::move(help), false, count);
    }
    OperatorParam required(std::string help, std::vector<std::string> values) const
        requires carried_as_a_value_list<Value>
    {
        return declaration(std::move(help), true, std::move(values));
    }
    OperatorParam optional(std::string help, std::vector<std::string> values) const
        requires carried_as_a_value_list<Value>
    {
        return declaration(std::move(help), false, std::move(values));
    }
    template <class NotACount>
        requires std::same_as<NotACount, bool>
    OperatorParam required(std::string, NotACount) const = delete;
    template <class NotACount>
        requires std::same_as<NotACount, bool>
    OperatorParam optional(std::string, NotACount) const = delete;

  private:
    OperatorParam declaration(std::string help, bool required) const {
        return OperatorParam(std::string(name), required, std::move(help),
                             ParamTypeOf<typename ParamKind<Value>::Stored>::type);
    }
    OperatorParam declaration(std::string help, bool required, std::uint8_t count) const {
        return OperatorParam(std::string(name), required, std::move(help),
                             ParamTypeOf<typename ParamKind<Value>::Stored>::type, count);
    }
    OperatorParam declaration(std::string help, bool required, std::vector<std::string> values) const {
        return OperatorParam(std::string(name), required, std::move(help),
                             ParamTypeOf<typename ParamKind<Value>::Stored>::type, std::move(values));
    }
};

//   A fill that stands on the same name and type the declaration does: the operator's own declaration is still what
//   the name is resolved against, so a parameter that operator does not carry fills nothing.
template <class Stored, class Value>
void put_param(Params &params, const Operator &op, const Param<Stored> &param, const Value &value) {
    put_param(params, op, param.name, value);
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
