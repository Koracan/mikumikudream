#include "operators/door.h"

#include "operators/derived_store.h"
#include "operators/registry.h"
#include "operators/state.h"

#include <utility>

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

class DepthGoesDownLast {
  public:
    explicit DepthGoesDownLast(int &depth) : depth_(depth) {}
    ~DepthGoesDownLast() { --depth_; }
    DepthGoesDownLast(const DepthGoesDownLast &) = delete;
    DepthGoesDownLast &operator=(const DepthGoesDownLast &) = delete;

  private:
    int &depth_;
};

}

OperatorDoor &OperatorDoor::instance() {
    static OperatorDoor door;
    return door;
}

OperatorDoor::Scope::Scope() { OperatorDoor::instance().open_scope(false); }

OperatorDoor::Scope::~Scope() {
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        OperatorDoor::instance().shut_scope(true);
    } catch (...) {
    }
}

OperatorDoor::ScriptScope::ScriptScope(session::Session &session) {
    OperatorDoor &door = OperatorDoor::instance();
    if (door.depth_ == 0) {
        door.open_scope(false);
        it_opened_scope_ = true;
    }
    session_before_ = door.scripts_session_;
    door.scripts_session_ = &session;
}

OperatorDoor::ScriptScope::~ScriptScope() {
    OperatorDoor &door = OperatorDoor::instance();
    door.scripts_session_ = session_before_;
    if (!it_opened_scope_)
        return;
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        door.shut_scope(true);
    } catch (...) {
    }
}

CallStatus OperatorDoor::call_in_script(const std::string &name, const Params &params, OperatorResult &out,
                                        io::DataSink *sink) {
    if (scripts_session_ == nullptr) {
        out.refuse("'" + name +
                   "': no script is running, so nothing names the session this call would land on;"
                   " nothing was done");
        return CallStatus::ContextRefused;
    }
    return call(name, params, *scripts_session_, out, sink);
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

void OperatorDoor::open_scope(bool it_is_a_call) {
    ++depth_;
    if (depth_ > 1)
        return;
    scope_ = OperatorScopeReport{};
    scope_.it_was_one_call = it_is_a_call;
}

void OperatorDoor::shut_scope(bool tell_listeners) {
    if (depth_ > 1) {
        --depth_;
        return;
    }
    const OperatorScopeReport scope = scope_;
    scope_ = OperatorScopeReport{};
    //   The scope is still open while the listeners hear about it, so a call a listener makes from here lands one
    //   level deeper and the outermost close happens once. That is where the checkpoint recursion stops: in the
    //   depth, not in a flag.
    DepthGoesDownLast depth_goes_down_last{depth_};
    if (tell_listeners && !listeners_.empty())
        say_scope_closed(scope);
    //   The store is settled once per outermost scope and not once per call: what one call left is weighed together
    //   with what the calls beside it left.
    derived_store().settle();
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
    open_scope(true);
    const int depth = depth_;
    const Operator *found_operator = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_call(name, params, session, out, found_operator, sink);
        ++scope_.calls;
        if (depth > scope_.deepest)
            scope_.deepest = depth;
        //   An answer that is not ok did nothing, whatever its type may write: the name this scope would name a
        //   checkpoint after is the last call that wrote the edit data and judged yes.
        if (status == CallStatus::Ran && out.ok && found_operator != nullptr &&
            found_operator->declaration.writes.document)
            scope_.last_write = name;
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
        shut_scope(false);
        throw;
    }
    shut_scope(true);
    return status;
}

}
}
