#include "operators/door.h"

#include "io/text_builder.h"
#include "operators/derived_store.h"
#include "operators/registry.h"
#include "operators/scope.h"
#include "operators/state.h"
#include "session/landing.h"

#include <exception>
#include <optional>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

CallStatus gate(const std::string &name, const Params &params, const Operator **found_operator, std::string *reason) {
    *found_operator = Registry::instance().find(name);
    if (*found_operator == nullptr) {
        io::refuse(reason, io::TextBuilder().literal("unknown operator: ").literal(name));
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
    return io::TextBuilder()
        .literal("operator '")
        .literal(name)
        .literal("': refusing: this name carries no implementation; nothing was done")
        .take();
}

std::string a_doomed_scope_text(const std::string &name) {
    return io::TextBuilder()
        .literal("'")
        .literal(name)
        .literal("': this layer already failed and is going to be rolled back, so nothing this call would land could"
                 " stay; nothing was done")
        .take();
}

//   What a throw said, for a verdict that is only ever read by a person.
std::string what_a_throw_said(std::exception_ptr thrown) {
    if (thrown == nullptr)
        return "it said nothing";
    try {
        std::rethrow_exception(thrown);
    } catch (const std::exception &said) {
        return said.what();
    } catch (...) {
        return "it said nothing";
    }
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

//   The clear of the closing cell, on every way out of the close: a listener can throw while it is being told, and a
//   cell left set would let every later call through a layer that is already doomed.
class TheScopeIsClosing {
  public:
    explicit TheScopeIsClosing(bool &closing) : closing_(closing) { closing_ = true; }
    ~TheScopeIsClosing() { closing_ = false; }
    TheScopeIsClosing(const TheScopeIsClosing &) = delete;
    TheScopeIsClosing &operator=(const TheScopeIsClosing &) = delete;

  private:
    bool &closing_;
};

//   The door forgets the scope on every way out of a close: a landing or a settle can throw after the listeners have
//   been told, and a pointer still naming a scope that is already gone is worse than a close that threw.
class TheScopeIsForgotten {
  public:
    explicit TheScopeIsForgotten(Scope *&held) : held_(held) {}
    ~TheScopeIsForgotten() { held_ = nullptr; }
    TheScopeIsForgotten(const TheScopeIsForgotten &) = delete;
    TheScopeIsForgotten &operator=(const TheScopeIsForgotten &) = delete;

  private:
    Scope *&held_;
};

}

OperatorDoor &OperatorDoor::instance() {
    static OperatorDoor door;
    return door;
}

void OperatorDoor::enter(Scope &scope) { scope_ = &scope; }

void OperatorDoor::put_the_session_back(Scope &scope) {
    if (scope.rolled_back_ || !scope.started_from_)
        return;
    scope.rolled_back_ = true;
    session::land(scope.session_, std::move(*scope.started_from_));
    scope.started_from_.reset();
}

void OperatorDoor::leave(Scope &scope) {
    if (scope_ != &scope)
        return;
    TheScopeIsForgotten the_scope_is_forgotten{scope_};
    //   A failed layer puts its value back before the listeners hear about the close, not after: the value the calls
    //   inside it landed is one nobody may see, and a listener that repaints from the session reads what it is to keep.
    //   A layer that never landed puts nothing back, and its report says so.
    if (scope.failed_)
        put_the_session_back(scope);
    //   The scope is still open while the listeners hear about it, so a call a listener makes from here joins it and
    //   the outermost close happens once. That is where the checkpoint recursion stops: in the pointer, which is
    //   cleared last.
    {
        TheScopeIsClosing a_scope_is_closing{a_scope_is_closing_};
        try {
            if (!listeners_.empty())
                say_scope_closed(scope.report());
        } catch (...) {
            //   A listener can neither refuse a close nor leave a half-done layer committed: its throw makes this layer
            //   a failure, the listeners behind it hear nothing of this close, and the value goes back the way it would
            //   have if the failure had come from a call.
            scope.it_failed(io::TextBuilder()
                                .literal("a listener threw while this scope closed: ")
                                .literal(what_a_throw_said(std::current_exception()))
                                .take());
            put_the_session_back(scope);
        }
    }
    //   The store is settled once per scope and not once per call: what one call left is weighed together with what
    //   the calls beside it left.
    derived_store().settle();
}

bool OperatorDoor::the_open_scope_is_doomed() const {
    return scope_ != nullptr && !a_scope_is_closing_ && scope_->it_failed();
}

CallStatus OperatorDoor::call_in_script(const std::string &name, const Params &params, OperatorResult &out,
                                        io::DataSink *sink) {
    if (scope_ == nullptr) {
        out.refuse(io::TextBuilder().literal("'").literal(name).literal(
            "': no script is running, so nothing names the session this call would land on;"
            " nothing was done"));
        return CallStatus::ContextRefused;
    }
    if (the_open_scope_is_doomed()) {
        out.refuse(a_doomed_scope_text(name));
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
    //   This call is the first one in its layer that can move one of the three values, so the layer keeps the value it
    //   started from now, and not one call earlier: a refused, read-only or layer-local call pays nothing.
    if (!found_operator->declaration.writes.empty())
        scope_->it_is_about_to_land();
    const OperatorData data(*sink);
    out = found_operator->implementation_(params, session, state(), data);
    out.data = data;
    return CallStatus::Ran;
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, session::Session &session,
                              OperatorResult &out, io::DataSink *sink) {
    //   A doomed layer is refused before the name is even looked up: the call that would have written is the place the
    //   failure is said, not the close that throws the write away.
    if (the_open_scope_is_doomed()) {
        out.refuse(a_doomed_scope_text(name));
        return CallStatus::ContextRefused;
    }
    //   A run holds one session, so a call that names another one than the open layer stands on would land where no
    //   layer named: that is a second session arriving by the back door, and it is refused rather than obeyed.
    if (scope_ != nullptr && &session != &scope_->session()) {
        out.refuse(io::TextBuilder().literal("'").literal(name).literal(
            "': this run holds one session, and the layer that is open stands on another one, so"
            " this call would land where no layer named; nothing was done"));
        return CallStatus::ContextRefused;
    }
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
        //   A call that threw, at any depth, poisons the one layer that is open: nothing it landed stays, and the
        //   exception carries on to the front end that asked, which is where a caller is told.
        if (scope_ != nullptr)
            scope_->it_failed(io::TextBuilder()
                                  .literal("a call threw inside this layer: ")
                                  .literal(what_a_throw_said(std::current_exception()))
                                  .take());
        throw;
    }
    return status;
}

}
}
