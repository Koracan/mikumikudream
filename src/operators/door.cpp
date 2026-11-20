#include "operators/door.h"

#include "operators/data_cell.h"
#include "operators/derived_store.h"
#include "operators/registry.h"
#include "operators/state.h"

#include <utility>

namespace mmdm {
namespace operators {

namespace {

CallStatus gate(const std::string &name, const Params &params, const Operator **the_operator, std::string *reason) {
    *the_operator = Registry::instance().find(name);
    if (*the_operator == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**the_operator, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    if ((*the_operator)->rules_of_the_call) {
        if (const std::string why = (*the_operator)->rules_of_the_call(params); !why.empty()) {
            *reason = why;
            return CallStatus::FlagScopeRefused;
        }
    }
    return CallStatus::Ran;
}

std::string no_implementation_text(const std::string &name) {
    return "operator '" + name + "': refusing: this name carries no implementation; nothing was done";
}

bool a_listener_reads_the_call(const std::vector<OperatorCallListener *> &listeners, const std::string &name,
                               const Writes &writes, CallStatus status, int depth) {
    for (const OperatorCallListener *listener : listeners) {
        if (listener->reads_the_call(name, writes, status, depth))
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

OperatorDoor::Scope::Scope() { OperatorDoor::instance().open_the_scope(false); }

OperatorDoor::Scope::~Scope() {
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        OperatorDoor::instance().shut_the_scope(true);
    } catch (...) {
    }
}

OperatorDoor::ScriptScope::ScriptScope(session::Session &the_session) {
    OperatorDoor &door = OperatorDoor::instance();
    if (door.depth_ == 0) {
        door.open_the_scope(false);
        it_opened_the_scope_ = true;
    }
    the_session_before_ = door.the_scripts_session_;
    door.the_scripts_session_ = &the_session;
}

OperatorDoor::ScriptScope::~ScriptScope() {
    OperatorDoor &door = OperatorDoor::instance();
    door.the_scripts_session_ = the_session_before_;
    if (!it_opened_the_scope_)
        return;
    //   A close never throws out of a destructor: the scope is put away even when a listener does throw.
    try {
        door.shut_the_scope(true);
    } catch (...) {
    }
}

CallStatus OperatorDoor::call_in_the_script(const std::string &name, const Params &params, OperatorResult &out,
                                            io::DataSink *sink) {
    if (the_scripts_session_ == nullptr) {
        out.refuse("'" + name +
                   "': no script is running, so nothing names the session this call would land on;"
                   " nothing was done");
        return CallStatus::ContextRefused;
    }
    return call(name, params, *the_scripts_session_, out, sink);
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

void OperatorDoor::open_the_scope(bool it_is_a_call) {
    ++depth_;
    if (depth_ > 1)
        return;
    the_scope_ = OperatorScopeReport{};
    the_scope_.it_was_one_call = it_is_a_call;
}

void OperatorDoor::shut_the_scope(bool tell_the_listeners) {
    if (depth_ > 1) {
        --depth_;
        return;
    }
    const OperatorScopeReport the_scope = the_scope_;
    the_scope_ = OperatorScopeReport{};
    //   The scope is still open while the listeners hear about it, so a call a listener makes from here lands one
    //   level deeper and the outermost close happens once. That is where the checkpoint recursion stops: in the
    //   depth, not in a flag.
    DepthGoesDownLast the_depth_goes_down_last{depth_};
    if (tell_the_listeners && !listeners_.empty())
        say_the_scope_closed(the_scope);
    //   The store is settled once per outermost scope and not once per call: what one call left is weighed together
    //   with what the calls beside it left.
    derived_store().settle();
}

void OperatorDoor::say_the_scope_closed(const OperatorScopeReport &the_scope) {
    ListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_)
        listener->note_the_scope_closed(the_scope);
}

void OperatorDoor::say_the_call(const OperatorCallEvent &the_call) {
    ListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_) {
        if (!listener->reads_the_call(the_call.name, the_call.writes, the_call.status, the_call.depth))
            continue;
        listener->note_the_call(the_call);
    }
}

CallStatus OperatorDoor::run_the_call(const std::string &name, const Params &params, session::Session &the_session,
                                      OperatorResult &out, const Operator *&the_operator, io::DataSink *sink) {
    std::string reason;
    CallStatus status = gate(name, params, &the_operator, &reason);
    if (status == CallStatus::Ran && !the_operator->has_an_implementation()) {
        reason = no_implementation_text(name);
        status = CallStatus::FlagScopeRefused;
    }
    if (status == CallStatus::Ran && the_operator->refuses) {
        if (const std::string why =
                the_operator->refuses(params, the_session.edit(), the_session.view(), the_session.history());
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
    out = the_operator->implementation_(params, the_session, state(), data);
    out.data = data;
    //   What the answer wrote against the cell it declared: the door is the one place every answer passes, so a key
    //   written without a declaration and a declaration with no key behind it are both said here and nowhere else.
    if (data_cell_is_reconciled()) {
        if (const std::string why = data_cell_problem(*the_operator, out.reading.text, out.refused); !why.empty())
            out.log.push_back(log_line(LogLevel::Warn, why));
    }
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, session::Session &the_session,
                              OperatorResult &out, io::DataSink *sink) {
    open_the_scope(true);
    const int depth = depth_;
    const Operator *the_operator = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_the_call(name, params, the_session, out, the_operator, sink);
        ++the_scope_.calls;
        if (depth > the_scope_.deepest)
            the_scope_.deepest = depth;
        //   A refused answer did nothing, whatever its type may write: the name this scope would name a checkpoint
        //   after is the last call that wrote the edit data and did not refuse.
        if (status == CallStatus::Ran && !out.refused && the_operator != nullptr &&
            the_operator->declaration.writes.document)
            the_scope_.last_write = name;
        const Writes writes = the_operator == nullptr ? Writes{} : the_operator->declaration.writes;
        if (a_listener_reads_the_call(listeners_, name, writes, status, depth)) {
            OperatorCallEvent the_call;
            the_call.name = name;
            the_call.params = params;
            the_call.writes = writes;
            the_call.depth = depth;
            the_call.status = status;
            the_call.answer = out;
            say_the_call(the_call);
        }
    } catch (...) {
        shut_the_scope(false);
        throw;
    }
    shut_the_scope(true);
    return status;
}

}
}
