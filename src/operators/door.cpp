#include "operators/door_internal.h"

#include "core/text_builder.h"
#include "operators/derived_store.h"
#include "operators/scope.h"
#include "operators/state.h"
#include "operators/table.h"
#include "session/landing.h"

#include <exception>
#include <optional>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

std::string a_doomed_scope_text(const std::string &name) {
    return TextBuilder()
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
    scope.session_.land(std::move(*scope.started_from_));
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
            scope.it_failed(TextBuilder()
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

OperatorDoor::Frame::Frame(OperatorDoor &door, session::Session &session) : depth_(door.call_depth_) {
    if (!door.scope_)
        own_scope_.emplace(session);
    ++depth_;
}

OperatorDoor::Frame::~Frame() {
    own_scope_.reset();
    --depth_;
}

session::Session *OperatorDoor::context(Target target, const std::string &name, OperatorResult &out) {
    if (!target.session_ && !scope_) {
        out.refuse(TextBuilder().literal("'").literal(name).literal(
            "': no script is running, so nothing names the session this call would land on;"
            " nothing was done"));
        return nullptr;
    }
    if (the_open_scope_is_doomed()) {
        out.refuse(a_doomed_scope_text(name));
        return nullptr;
    }
    if (scope_ && target.session_ && target.session_ != &scope_->session_) {
        out.refuse(TextBuilder().literal("'").literal(name).literal(
            "': this run holds one session, and the layer that is open stands on another one, so"
            " this call would land where no layer named; nothing was done"));
        return nullptr;
    }
    return target.session_ ? target.session_ : &scope_->session_;
}

void OperatorDoor::complete(const std::string &name, Writes writes, CallStatus status, const OperatorResult &out,
                            CallParameters params) {
    if (status == CallStatus::Ran && out.ok && writes.edit_data)
        scope_->report_.last_write = name;
    if (a_listener_reads_call(listeners_, name, writes, status, call_depth_))
        say_call({name, params, writes, call_depth_, status, out});
}

void OperatorDoor::poison() {
    scope_->it_failed(TextBuilder()
                          .literal("a call threw inside this layer: ")
                          .literal(what_a_throw_said(std::current_exception()))
                          .take());
}

CallStatus OperatorDoor::dynamic_call(Target target, const std::string &name, const Operator *op, const Params &params,
                                      OperatorResult &out, io::DataSink &sink) {
    return dispatch(target, name, params, op ? op->writes() : Writes{}, out, [&](session::Session &session) {
        if (!op) {
            out.refuse(TextBuilder().literal("unknown operator: ").literal(name));
            return CallStatus::UnknownOperator;
        }
        std::string why = validate_params(*op, params);
        if (why.empty() && op->rules_of_call)
            why = op->rules_of_call(params);
        if (!why.empty()) {
            out.refuse(why);
            return CallStatus::InvalidParams;
        }
        if (op->adapter_)
            return op->adapter_(*op, params, session, sink, out);
        if (!op->writes().empty())
            scope_->it_is_about_to_land();
        out = op->implementation_(params, session, state(), OperatorData(sink));
        out.data = OperatorData(sink);
        return CallStatus::Ran;
    });
}

OperatorDoor::Binding OperatorDoor::bind(std::string_view name) const {
    return Binding(name, OperatorTable::instance().find(name));
}

CallStatus OperatorDoor::call(const Binding &binding, const Params &params, session::Session &session,
                              OperatorResult &out, io::DataSink *sink) {
    return dynamic_call(Target(session), binding.op_ ? binding.op_->name : binding.unknown_, binding.op_, params, out,
                        *sink);
}

CallStatus OperatorDoor::call(const std::string &name, const Params &params, session::Session &session,
                              OperatorResult &out, io::DataSink *sink) {
    return dynamic_call(Target(session), name, OperatorTable::instance().find(name), params, out, *sink);
}

CallStatus OperatorDoor::call_in_script(const std::string &name, const Params &params, OperatorResult &out,
                                        io::DataSink *sink) {
    return dynamic_call(Target::script(), name, OperatorTable::instance().find(name), params, out, *sink);
}

}
}
