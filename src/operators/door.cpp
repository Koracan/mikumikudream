module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include <exception>
#include <string>
#include <utility>
#include <algorithm>
#include <optional>
#include <vector>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

std::string a_doomed_scope_text(OperatorId id) {
    return TextBuilder()
        .literal("'")
        .literal(name_of(id))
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

bool a_listener_reads_call(const std::vector<OperatorCallListener *> &listeners, OperatorId id, const Writes &writes,
                           CallStatus status, int depth) {
    for (const OperatorCallListener *listener : listeners) {
        if (listener->reads_call(id, writes, status, depth))
            return true;
    }
    return false;
}

bool a_listener_reads_failures(const std::vector<OperatorCallListener *> &listeners) {
    for (const OperatorCallListener *listener : listeners) {
        if (listener->reads_failures())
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
    const bool failed = call.status != CallStatus::Ran || call.error.has_value();
    for (OperatorCallListener *listener : listeners_) {
        if (!listener->reads_call(call.id, call.writes, call.status, call.depth) &&
            !(failed && listener->reads_failures()))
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

session::Session *OperatorDoor::context(Target target, OperatorId id, Error &out) {
    if (!target.session_ && !scope_) {
        out = TextBuilder()
                  .literal("'")
                  .literal(name_of(id))
                  .literal("': no script is running, so nothing names the session this call would land on;"
                           " nothing was done")
                  .take();
        return nullptr;
    }
    if (the_open_scope_is_doomed()) {
        out = a_doomed_scope_text(id);
        return nullptr;
    }
    if (scope_ && target.session_ && target.session_ != &scope_->session_) {
        out = TextBuilder()
                  .literal("'")
                  .literal(name_of(id))
                  .literal("': this run holds one session, and the layer that is open stands on another one, so"
                           " this call would land where no layer named; nothing was done")
                  .take();
        return nullptr;
    }
    return target.session_ ? target.session_ : &scope_->session_;
}

void OperatorDoor::complete(OperatorId id, Writes writes, CallStatus status, const Error &out) {
    if (status == CallStatus::Ran && !out && writes.edit_data)
        scope_->report_.last_write = id;
    const bool failed = status != CallStatus::Ran || out.has_value();
    if (!a_listener_reads_call(listeners_, id, writes, status, call_depth_) &&
        !(failed && a_listener_reads_failures(listeners_)))
        return;
    say_call({id, writes, call_depth_, status, out});
}

void OperatorDoor::poison() {
    scope_->it_failed(TextBuilder()
                          .literal("a call threw inside this layer: ")
                          .literal(what_a_throw_said(std::current_exception()))
                          .take());
}

}
}
