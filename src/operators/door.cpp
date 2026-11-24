#include "operators/door.h"

#include "operators/derived_store.h"
#include "operators/registry.h"
#include "operators/scope.h"
#include "operators/state.h"

#include <optional>

namespace mmdm {
namespace operators {

namespace {

CallStatus gate(const std::string &name, const Params &params, const Operator **found_operator, std::string *reason) {
    *found_operator = Registry::instance().find(name);
    if (*found_operator == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**found_operator, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    if ((*found_operator)->rules_of_call) {
        if (const std::string why = (*found_operator)->rules_of_call(params); !why.empty()) {
            *reason = why;
            return CallStatus::FlagScopeRefused;
        }
    }
    return CallStatus::Ran;
}

std::string no_implementation_text(const std::string &name) {
    return "operator '" + name + "': refusing: this name carries no implementation; nothing was done";
}

bool a_listener_reads_call(const std::vector<OperatorCallListener *> &listeners, const std::string &name,
                           const Writes &writes, CallStatus status, int depth) {
    for (const OperatorCallListener *listener : listeners) {
        if (listener->reads_call(name, writes, status, depth))
            return true;
    }
    return false;
}

class ListenerIsRunning {
  public:
    explicit ListenerIsRunning(int &running) : running_(running) { ++running_; }
    ~ListenerIsRunning() { --running_; }
    ListenerIsRunning(const ListenerIsRunning &) = delete;
    ListenerIsRunning &operator=(const ListenerIsRunning &) = delete;

  private:
    int &running_;
};

class CallIsRunning {
  public:
    explicit CallIsRunning(int &depth) : depth_(depth) { ++depth_; }
    ~CallIsRunning() { --depth_; }
    CallIsRunning(const CallIsRunning &) = delete;
    CallIsRunning &operator=(const CallIsRunning &) = delete;

  private:
    int &depth_;
};

}

OperatorDoor &OperatorDoor::instance() {
    static OperatorDoor door;
    return door;
}

void OperatorDoor::enter(Scope &scope) { scope_ = &scope; }

void OperatorDoor::leave(Scope &scope) {
    if (scope_ != &scope)
        return;
    const OperatorScopeReport report = scope.report_;
    //   The scope is still open while the listeners hear about it, so a call a listener makes from here joins it and
    //   the outermost close happens once. That is where the checkpoint recursion stops: in the pointer, which is
    //   cleared last.
    if (!scope.it_keeps_quiet_ && !listeners_.empty())
        say_scope_closed(report);
    //   The store is settled once per scope and not once per call: what one call left is weighed together with what
    //   the calls beside it left.
    derived_store().settle();
    scope_ = nullptr;
}

CallStatus OperatorDoor::call_in_script(const std::string &name, const Params &params, OperatorResult &out,
                                        io::DataSink *sink) {
    if (scope_ == nullptr) {
        out.refuse("'" + name +
                   "': no script is running, so nothing names the session this call would land on;"
                   " nothing was done");
        return CallStatus::ContextRefused;
    }
    return call(name, params, scope_->session_, out, sink);
}

bool OperatorDoor::listen(OperatorCallListener &listener) {
    if (a_listener_is_running_ > 0)
        return false;
    for (const OperatorCallListener *one : listeners_) {
        if (one == &listener)
            return false;
    }
    listeners_.push_back(&listener);
    return true;
}

bool OperatorDoor::stop_listening(OperatorCallListener &listener) {
    if (a_listener_is_running_ > 0)
        return false;
    for (auto it = listeners_.begin(); it != listeners_.end(); ++it) {
        if (*it != &listener)
            continue;
        listeners_.erase(it);
        return true;
    }
    return false;
}

void OperatorDoor::say_scope_closed(const OperatorScopeReport &scope) {
    ListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_)
        listener->note_scope_closed(scope);
}

void OperatorDoor::say_call(const OperatorCallEvent &call) {
    ListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_) {
        if (!listener->reads_call(call.name, call.writes, call.status, call.depth))
            continue;
        listener->note_call(call);
    }
}

CallStatus OperatorDoor::run_call(const std::string &name, const Params &params, session::Session &session,
                                  OperatorResult &out, const Operator *&found_operator, io::DataSink *sink) {
    std::string reason;
    CallStatus status = gate(name, params, &found_operator, &reason);
    if (status == CallStatus::Ran && !found_operator->has_an_implementation()) {
        reason = no_implementation_text(name);
        status = CallStatus::FlagScopeRefused;
    }
    if (status == CallStatus::Ran && found_operator->refuses) {
        if (const std::string why = found_operator->refuses(params, session.edit(), session.view(), session.history());
            !why.empty()) {
            reason = why;
            status = CallStatus::ContextRefused;
        }
    }
    if (status != CallStatus::Ran) {
        out.refuse(reason);
        return status;
    }
    const OperatorData data(*sink);
    out = found_operator->implementation_(params, session, state(), data);
    out.data = data;
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, session::Session &session,
                              OperatorResult &out, io::DataSink *sink) {
    CallIsRunning call_is_running{call_depth_};
    const int depth = call_depth_;
    //   With no scope open this call opens one of its own, so a call is one layer exactly as a script is; inside one
    //   it joins the layer that is already open, and that layer is the one that closes.
    std::optional<Scope> own_scope;
    if (scope_ == nullptr)
        own_scope.emplace(session);
    const Operator *found_operator = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_call(name, params, session, out, found_operator, sink);
        //   An answer that is not ok did nothing, whatever its type may write: the name this scope would name a
        //   checkpoint after is the last call that wrote the edit data and judged yes.
        if (status == CallStatus::Ran && out.ok && found_operator != nullptr &&
            found_operator->declaration.writes.document)
            scope_->report_.last_write = name;
        const Writes writes = found_operator == nullptr ? Writes{} : found_operator->declaration.writes;
        if (a_listener_reads_call(listeners_, name, writes, status, depth)) {
            OperatorCallEvent call;
            call.name = name;
            call.params = &params;
            call.writes = writes;
            call.depth = depth;
            call.status = status;
            call.answer = out;
            say_call(call);
        }
    } catch (...) {
        //   A call that threw closes the layer it opened without telling the listeners: what a half-done layer means
        //   is not the door's to say.
        if (own_scope)
            own_scope->it_keeps_quiet_ = true;
        throw;
    }
    return status;
}

}
}
