#pragma once

#include "operators/history_family.h"
#include "operators/scope.h"
#include "operators/state.h"

namespace mmdm::operators {

class OperatorDoor::Frame {
  public:
    Frame(OperatorDoor &door, session::Session &session);
    ~Frame();

  private:
    int &depth_;
    std::optional<Scope> own_scope_;
};

template <class Args, class Run>
CallStatus OperatorDoor::dispatch(Target target, const std::string &name, const Args &args, Writes writes,
                                  OperatorResult &out, Run run) {
    auto *session = context(target, name, out);
    if (!session)
        return CallStatus::ContextRefused;
    Frame frame(*this, *session);
    try {
        const CallStatus status = run(*session);
        complete(name, writes, status, out, CallParameters(std::in_place_type<const Args *>, &args));
        return status;
    } catch (...) {
        poison();
        throw;
    }
}

template <class Report> struct ReportTo {
    OperatorData data;
    std::optional<Report> &report;
    void operator()(Report value) const { report.emplace(std::move(value)).write(data); }
};

template <class Report> void declare_report(io::DataSink &sink) { Report{}.write(OperatorData(sink)); }

template <class Report> auto output_for(io::DataSink &sink, std::optional<Report> &report) {
    if constexpr (std::same_as<Report, NoReport>)
        return OperatorData(sink);
    else
        return ReportTo<Report>{OperatorData(sink), report};
}

template <class Implementation, class Args, class Output>
auto answer_of(Implementation &run, const Args &params, Output data, const EditData &edit, const session::View &view,
               const session::EditStack &history, State &state) {
    if constexpr (requires { run(params, data, edit, view, history, state); })
        return run(params, data, edit, view, history, state);
    else if constexpr (requires { run(params, data, edit, view, history); })
        return run(params, data, edit, view, history);
    else
        return run(params, edit, view, history);
}

template <auto Body, class Args>
auto run_body(const Args &args, io::DataSink &sink, std::optional<typename Args::Report> &report,
              const session::Session &session) {
    auto run = Body;
    return answer_of(run, args, output_for(sink, report), session.edit(), session.view(), session.history(), state());
}

template <auto Body, class Args, class... Keys> consteval Writes authority() {
    using AnswerType = decltype(run_body<Body>(std::declval<const Args &>(), std::declval<io::DataSink &>(),
                                               std::declval<std::optional<typename Args::Report> &>(),
                                               std::declval<const session::Session &>()));
    constexpr Writes writes = writes_of<AnswerType>::value;
    static_assert(std::same_as<std::tuple<Keys...>,
                               std::conditional_t<writes.history, std::tuple<HistoryWriterKey>, std::tuple<>>>,
                  "history writes require HistoryWriterKey");
    return writes;
}

template <auto Body, auto Rule, class Args>
CallStatus OperatorDoor::execute(session::Session &session, const Args &args, io::DataSink &sink, OperatorResult &out,
                                 std::optional<typename Args::Report> &report) {
    if constexpr (Rule != nullptr) {
        if (const auto reason = Rule(args); !reason.empty()) {
            out.refuse(reason);
            return CallStatus::InvalidParams;
        }
    }
    using AnswerType = decltype(run_body<Body>(args, sink, report, session));
    if constexpr (!writes_of<AnswerType>::value.empty())
        scope_->it_is_about_to_land();
    auto answer = run_body<Body>(args, sink, report, session);
    session.land(std::move(answer));
    out = std::move(static_cast<AnswerCommon &>(answer));
    out.data = OperatorData(sink);
    return CallStatus::Ran;
}

inline bool holds_well_formed(const Numbers &value, const OperatorParam &field) {
    return value.count == field.count && value.count <= value.value.size();
}

inline bool holds_well_formed(const Texts &value, const OperatorParam &) { return value.count <= value.value.size(); }

inline bool holds_well_formed(const TextGroups &value, const OperatorParam &) {
    return bounded_groups(value.ends, value.groups, value.count, value.names.size(), false);
}

inline bool holds_well_formed(const PoseGroups &value, const OperatorParam &) {
    return bounded_groups(value.ends, value.groups, value.count, value.turns.size(), true);
}

inline bool holds_well_formed(const ChannelCurves &value, const OperatorParam &field) {
    const std::size_t channels = field.values.empty() ? kChannelCurvesAtMost : field.values.size();
    if (channels > kChannelCurvesAtMost)
        return false;
    const unsigned mask = (1u << channels) - 1u;
    return (static_cast<unsigned>(value.given) & ~mask) == 0;
}

template <class T> inline bool holds_well_formed(const T &, const OperatorParam &) { return true; }

template <auto Body, auto Rule, class Args, class... Keys>
Result<typename Args::Report> OperatorDoor::invoke(Target target, const Args &args, io::DataSink &sink, Keys...) {
    Result<typename Args::Report> result;
    OperatorResult out;
    result.status = dispatch(
        target, Args::operator_name, args, authority<Body, Args, Keys...>(), out,
        [&](session::Session &session) { return execute<Body, Rule>(session, args, sink, out, result.report); });
    static_cast<Verdict &>(result) = std::move(static_cast<Verdict &>(out));
    return result;
}

struct DynamicArguments {
    const Operator &op;
    const Params &params;
    std::size_t index = 0;
    bool valid = true;

    template <template <class> class Presence, class T> Presence<T> next() {
        const auto &field = op.params[index++];
        const auto *value = given_as<typename Input<T>::Stored>(params, field.name);
        if (value) {
            valid &= holds_well_formed(*value, field);
            return Input<T>::convert(*value);
        }
        if (field.required || given_param(params, field.name))
            valid = false;
        if constexpr (std::same_as<Presence<T>, Required<T>>)
            return T{};
        else
            return {};
    }
};

template <class Args, auto Body, auto Rule, class... Keys>
Operator OperatorDoor::describe(std::string summary, void (*declare)(io::DataSink &), Keys...) {
    Operator op;
    op.name = Args::operator_name;
    op.summary = std::move(summary);
    op.params = Args::parameters();
    op.declares_data = declare;
    op.writes_ = authority<Body, Args, Keys...>();
    op.adapter_ = [](const Operator &spec, const Params &params, session::Session &session, io::DataSink &sink,
                     OperatorResult &out) {
        DynamicArguments source{spec, params};
        auto args = op::decode(std::type_identity<Args>{}, source);
        if (!source.valid) {
            out.refuse(TextBuilder().literal("invalid parameters for ").literal(spec.name));
            return CallStatus::InvalidParams;
        }
        std::optional<typename Args::Report> report;
        return instance().execute<Body, Rule>(session, args, sink, out, report);
    };
    return op;
}

}

#define MMDM_BIND(id, body, rule, declare, summary, ...)                                                               \
    auto op::id::invoke(Target target, io::DataSink &sink) const -> Result<Report> {                                   \
        return OperatorDoor::instance().invoke<body, rule>(target, *this, sink __VA_OPT__(, ) __VA_ARGS__);            \
    }                                                                                                                  \
    Operator op::id::describe() {                                                                                      \
        return OperatorDoor::describe<op::id, body, rule>(summary, declare __VA_OPT__(, ) __VA_ARGS__);                \
    }
