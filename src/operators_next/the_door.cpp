#include "operators_next/the_door.h"

#include "operators_next/derived_store.h"
#include "operators_next/registry.h"
#include "operators_next/the_state.h"
#include "session_next/landing.h"

#include <utility>
#include <variant>

namespace mmdm {
namespace operators {

namespace {

//   The one place a landing happens: the session the call ran on, with the cells the answer wrote moved in.
session::Session the_landed(session::Session &&onto, WrittenCells written) {
    return std::visit([&onto](auto &cells) { return session::land(std::move(onto), std::move(cells)); }, written);
}

CallStatus the_gate(const std::string &name, const Params &params, const Operator **the_operator, std::string *reason) {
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

class TheListenerIsRunning {
  public:
    explicit TheListenerIsRunning(int &running) : running_(running) { ++running_; }
    ~TheListenerIsRunning() { --running_; }
    TheListenerIsRunning(const TheListenerIsRunning &) = delete;
    TheListenerIsRunning &operator=(const TheListenerIsRunning &) = delete;

  private:
    int &running_;
};

class TheDepthGoesDownLast {
  public:
    explicit TheDepthGoesDownLast(int &depth) : depth_(depth) {}
    ~TheDepthGoesDownLast() { --depth_; }
    TheDepthGoesDownLast(const TheDepthGoesDownLast &) = delete;
    TheDepthGoesDownLast &operator=(const TheDepthGoesDownLast &) = delete;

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
    TheDepthGoesDownLast the_depth_goes_down_last{depth_};
    if (tell_the_listeners && !listeners_.empty())
        say_the_scope_closed(the_scope);
    //   The store is settled once per outermost scope and not once per call: what one call left is weighed together
    //   with what the calls beside it left.
    the_derived_store().settle();
}

void OperatorDoor::say_the_scope_closed(const OperatorScopeReport &the_scope) {
    TheListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_)
        listener->note_the_scope_closed(the_scope);
}

void OperatorDoor::say_the_call(const OperatorCallEvent &the_call) {
    TheListenerIsRunning a_listener_is_running{a_listener_is_running_};
    for (OperatorCallListener *listener : listeners_)
        listener->note_the_call(the_call);
}

CallStatus OperatorDoor::run_the_call(const std::string &name, const Params &params, session::Session &the_session,
                                      OperatorResult &out, const Operator *&the_operator) {
    std::string reason;
    CallStatus status = the_gate(name, params, &the_operator, &reason);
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
    out = the_operator->implementation_(params, the_session.edit(), the_session.view(), the_session.history(),
                                        the_state());
    the_session = the_landed(std::move(the_session), std::move(out.written));
    out.written = session::Nothing{};
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, session::Session &the_session,
                              OperatorResult &out) {
    open_the_scope(true);
    const int depth = depth_;
    const Operator *the_operator = nullptr;
    CallStatus status = CallStatus::Ran;
    try {
        status = run_the_call(name, params, the_session, out, the_operator);
        ++the_scope_.calls;
        if (depth > the_scope_.deepest)
            the_scope_.deepest = depth;
        if (status == CallStatus::Ran && the_operator != nullptr && the_operator->declaration.writes.document)
            the_scope_.last_write = name;
        if (!listeners_.empty()) {
            OperatorCallEvent the_call;
            the_call.name = name;
            the_call.params = params;
            the_call.writes = the_operator == nullptr ? Writes{} : the_operator->declaration.writes;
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
