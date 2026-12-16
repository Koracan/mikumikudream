#pragma once

#include "operators/analysis_calls.h"
#include "operators/file_calls.h"
#include "operators/param.h"
#include "operators/viewport_catalog.h"
#include "eval/motion_edit.h"
#include "operators/readings_family.h"
#include "operators/editing_calls.h"

#include <algorithm>
#include <optional>

namespace mmdm::operators {

class Target {
  public:
    explicit Target(session::Session &session) : session_(&session) {}
    static Target script() { return Target{}; }

  private:
    Target() = default;
    friend class OperatorDoor;
    session::Session *session_ = nullptr;
};

struct NoReport {};

template <class Report> struct Result : Verdict {
    CallStatus status = CallStatus::Ran;
    std::optional<Report> report;
};

struct CameraKeyOutcome {
    CameraKeyframe key;
    bool changed = false;
    bool inserted = false;
    void write(OperatorData data) const;
};

struct CheckpointReport {
    std::string label;
    bool appended = false;
    std::size_t depth = 0;
    std::size_t cursor = 0;
    void write(OperatorData data) const;
};

struct StepReport {
    std::string_view action;
    bool landed = false;
    std::string label;
    std::string landed_identity;
    std::size_t depth = 0;
    std::size_t cursor = 0;
    void write(OperatorData data) const;
};

template <class T> class Required {
  public:
    template <class U>
        requires a_fill_of<T, U>
    Required(U &&value) : value_(std::forward<U>(value)) {}
    const T &operator*() const { return value_; }
    const T *operator->() const { return &value_; }

  private:
    T value_;
};

template <class T> class Optional {
  public:
    Optional() = default;
    template <class U>
        requires a_fill_of<T, U>
    Optional(U &&value) : value_(std::forward<U>(value)) {}
    const T &operator*() const { return *value_; }
    const T *operator->() const { return &*value_; }
    explicit operator bool() const { return value_.has_value(); }
    T value_or(T fallback) const { return value_.value_or(fallback); }

  private:
    std::optional<T> value_;
};

using Triple = std::array<double, 3>;
using Quad = std::array<double, 4>;

struct CameraCurves {
    std::array<std::optional<Quad>, kCameraCurveChannelCount> channels;
    auto &operator[](CameraCurveChannel channel) { return channels[static_cast<std::size_t>(channel)]; }
};

template <class T> struct Input {
    using Stored = T;
    static T convert(const T &value) { return value; }
    static void describe(OperatorParam &) {}
};

template <std::size_t N> struct Input<std::array<double, N>> {
    static_assert(N <= std::tuple_size_v<decltype(Numbers::value)>);
    using Stored = Numbers;
    static std::array<double, N> convert(const Numbers &numbers) {
        std::array<double, N> result;
        std::copy_n(numbers.value.begin(), N, result.begin());
        return result;
    }
    static void describe(OperatorParam &field) { field.count = N; }
};

template <> struct Input<CameraCurves> {
    using Stored = ChannelCurves;
    static CameraCurves convert(const ChannelCurves &curves) {
        CameraCurves result;
        for (std::size_t i = 0; i < result.channels.size(); ++i)
            if (curves.named(i))
                result.channels[i] = curves.value[i];
        return result;
    }
    static void describe(OperatorParam &field) { field.values = camera_curve_channel_names(); }
};
#include "operators/editing_input.inc"

template <template <class> class Presence, class T>
OperatorParam field_of(std::string_view name, std::string help, std::vector<std::string> choices = {}) {
    if (name.ends_with('_'))
        name.remove_suffix(1);
    OperatorParam spec(std::string(name), std::same_as<Presence<T>, Required<T>>, std::move(help),
                       ParamTypeOf<typename Input<T>::Stored>::type, std::move(choices));
    Input<T>::describe(spec);
    return spec;
}

std::string camera_interpolation_help();

std::vector<std::string> project_encoding_choices();

namespace op {

#define MMDM_MEMBER(presence, type, field, ...) presence<type> field;
#define MMDM_METADATA(presence, type, field, ...) field_of<presence, type>(#field, __VA_ARGS__),
#define MMDM_READ(presence, type, field, ...) source.template next<presence, type>(),
#define MMDM_CALL(id, payload, fields)                                                                                 \
    struct id final {                                                                                                  \
        fields(MMDM_MEMBER) using Report = payload;                                                                    \
        inline static const std::string operator_name = #id;                                                           \
        static std::vector<OperatorParam> parameters() { return {fields(MMDM_METADATA)}; }                             \
        static Operator describe();                                                                                    \
        Result<Report> invoke(Target target, io::DataSink &sink) const;                                                \
    };                                                                                                                 \
    template <class Source> id decode(std::type_identity<id>, Source &source) { return {fields(MMDM_READ)}; }
#include "operators/catalog.inc"
#undef MMDM_CALL
#undef MMDM_READ
#undef MMDM_METADATA
#undef MMDM_MEMBER

}

template <class Args>
concept RegisteredCall = false
#define MMDM_CALL(id, payload, fields) || std::same_as<Args, op::id>
#include "operators/catalog.inc"
#undef MMDM_CALL
    ;

}
