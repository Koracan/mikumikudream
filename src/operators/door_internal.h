#pragma once

#include "io/data_sink_declaring.h"
#include "operators/history_family.h"
#include "operators/scope.h"
#include "operators/state.h"

namespace mmdm::operators {

inline void declare_nothing(io::DataSink &) {}

class OperatorDoor::Frame {
  public:
    Frame(OperatorDoor &door, session::Session &session);
    ~Frame();

  private:
    int &depth_;
    std::optional<Scope> own_scope_;
};

template <class Run>
CallStatus OperatorDoor::dispatch(Target target, const std::string &name, Writes writes, Error &out, Run run) {
    auto *session = context(target, name, out);
    if (!session) {
        complete(name, writes, CallStatus::ContextRefused, out);
        return CallStatus::ContextRefused;
    }
    Frame frame(*this, *session);
    try {
        const CallStatus status = run(*session);
        complete(name, writes, status, out);
        return status;
    } catch (...) {
        poison();
        throw;
    }
}

template <auto Body, class Args> auto run_body(const Args &args, io::DataSink &sink, const session::Session &session) {
    const auto &edit = session.edit();
    const auto &view = session.view();
    const auto &history = session.history();
    OperatorData data(sink);
    if constexpr (requires { Body(args, data, edit, view, history, state()); })
        return Body(args, data, edit, view, history, state());
    else if constexpr (requires { Body(args, data, edit, view, history); })
        return Body(args, data, edit, view, history);
    else
        return Body(args, edit, view, history);
}

template <auto Body, class Args, class... Keys> consteval Writes authority() {
    using AnswerType = decltype(run_body<Body>(std::declval<const Args &>(), std::declval<io::DataSink &>(),
                                               std::declval<const session::Session &>()));
    constexpr Writes writes = writes_of<AnswerType>::value;
    static_assert(std::same_as<std::tuple<Keys...>,
                               std::conditional_t<writes.history, std::tuple<HistoryWriterKey>, std::tuple<>>>,
                  "history writes require HistoryWriterKey");
    return writes;
}

template <auto Body, auto Rule, class Args>
CallStatus OperatorDoor::execute(session::Session &session, const Args &args, io::DataSink &sink, Error &out) {
    if constexpr (Rule != nullptr) {
        if (const auto reason = Rule(args); !reason.empty()) {
            out = reason;
            return CallStatus::InvalidParams;
        }
    }
    using AnswerType = decltype(run_body<Body>(args, sink, session));
    if constexpr (!writes_of<AnswerType>::value.empty())
        scope_->it_is_about_to_land();
    auto answer = run_body<Body>(args, sink, session);
    session.land(std::move(answer));
    out = std::move(answer.error);
    return CallStatus::Ran;
}

template <auto Body, auto Rule, class Args, class... Keys>
Error OperatorDoor::invoke(Target target, const Args &args, io::DataSink &sink, CallStatus &status, Keys...) {
    Error error;
    status = dispatch(target, Args::operator_name, authority<Body, Args, Keys...>(), error,
                      [&](session::Session &session) { return execute<Body, Rule>(session, args, sink, error); });
    return error;
}

template <class Args, auto Body, auto Rule, class... Keys>
Operator OperatorDoor::describe(std::string summary, void (&declare)(io::DataSink &), Keys...) {
    Operator op;
    op.name = Args::operator_name;
    op.summary = std::move(summary);
    op.params = Args::parameters();
    io::DeclaringSink sink;
    declare(sink);
    op.data = std::move(sink).take();
    op.writes_ = authority<Body, Args, Keys...>();
    return op;
}

}

#define MMDM_BIND(id, body, rule, declare, summary, ...)                                                               \
    Error op::id::invoke(Target target, io::DataSink &sink, CallStatus &status) const {                                \
        return OperatorDoor::instance().invoke<body, rule>(target, *this, sink, status __VA_OPT__(, ) __VA_ARGS__);    \
    }                                                                                                                  \
    Operator op::id::describe() {                                                                                      \
        return OperatorDoor::describe<op::id, body, rule>(summary, declare __VA_OPT__(, ) __VA_ARGS__);                \
    }
