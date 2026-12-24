#pragma once

#include "operators/calls.h"
#include "operators/answer.h"
#include "session/session.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

class Scope;

//   What one call leaves behind for the listeners: its name, the face it declared, how deep it ran, and the answer the
//   door handed back.
struct OperatorCallEvent {
    std::string name;
    Writes writes;
    int depth = 0;
    CallStatus status = CallStatus::Ran;
    Error error;
};

//   What a scope says when it closes.
struct OperatorScopeReport {
    //   The last call in this scope that declared writing the edit data: the name the checkpoint this close pushes
    //   takes.
    std::string last_write;
    //   Whether this layer failed, and so pushes no cell and left the value it started from standing.
    bool it_failed = false;
    //   Whether the whole session really went back: a layer that never landed has nothing to put back, and an empty
    //   rollback is not a rollback.
    bool it_was_rolled_back = false;
    //   Why this layer failed: for the report and the log, never parsed.
    std::string failure;
};

//   A listener reads what the door says and cannot refuse it. It registers and unregisters with its own scope, on
//   one thread; the door takes no lock. A call a listener makes from a callback is a call of its own and is told
//   too. The door tells them in the order they registered.
class OperatorCallListener {
  public:
    virtual ~OperatorCallListener() = default;

    //   Whether this listener reads this call at all: the door builds the event with the whole answer only for a call
    //   one listener says it reads, and a listener that reads none of them never sees one, so such a listener leaves
    //   note_call out; a listener that reads failures too is told a failed call through reads_failures.
    virtual bool reads_call(const std::string &, const Writes &, CallStatus, int) const { return false; }

    //   Whether this listener wants a call that failed even when reads_call said no: the door builds an event for a
    //   failed call when any listener reads failures, so a listener that only watches failures leaves ordinary success
    //   calls without an event.
    virtual bool reads_failures() const { return false; }

    virtual void note_call(const OperatorCallEvent &) {}
    virtual void note_scope_closed(const OperatorScopeReport &scope) {}
};

//   The door: the one place an implementation runs, the one place a landing happens, and the one place that knows
//   which scope is open and how many calls are running.
class OperatorDoor {
  public:
    static OperatorDoor &instance();

    //   These two answer whether the table took or let go of the listener: a second registration of the one already
    //   there, or either one from inside a callback, is refused and the table is not touched.
    bool listen(OperatorCallListener &listener);
    bool stop_listening(OperatorCallListener &listener);

    //   Whether a scope is open right now: a process has at most one, and a caller that finds one open joins it
    //   instead of making a second.
    bool a_scope_is_open() const { return scope_ != nullptr; }

  private:
    OperatorDoor() = default;
    OperatorDoor(const OperatorDoor &) = delete;
    OperatorDoor &operator=(const OperatorDoor &) = delete;

    friend class Scope;
#define MMDM_CALL(id, fields) friend struct op::id;
#include "operators/catalog.inc"
#undef MMDM_CALL

    class Frame;
    template <class Run>
    CallStatus dispatch(Target target, const std::string &name, Writes writes, Error &out, Run run);

    template <class Args, auto Body, auto Rule, class... Keys>
    static Operator describe(std::string summary, void (&declare)(io::DataSink &), Keys...);
    template <auto Body, auto Rule, class Args, class... Keys>
    Error invoke(Target target, const Args &args, io::DataSink &sink, CallStatus &status, Keys...);
    template <auto Body, auto Rule, class Args>
    CallStatus execute(session::Session &session, const Args &args, io::DataSink &sink, Error &out);

    session::Session *context(Target target, const std::string &name, Error &out);
    void complete(const std::string &name, Writes writes, CallStatus status, const Error &out);
    void poison();
    //   A scope registers itself here when it is made and closes here when it is let go; the door is the only writer
    //   of what a scope reports.
    void enter(Scope &scope);
    void leave(Scope &scope);
    //   The whole session put back where a failed layer started. A rollback is a landing like any other, so this goes
    //   through the one place that writes a session.
    void put_the_session_back(Scope &scope);
    void say_call(const OperatorCallEvent &call);
    void say_scope_closed(const OperatorScopeReport &scope);
    //   A layer that already failed refuses every call that comes after it: it is going to be rolled back, so nothing
    //   those calls would land could stay. The close is the one stretch this is not true of.
    bool the_open_scope_is_doomed() const;

    std::vector<OperatorCallListener *> listeners_;
    //   The one scope open right now, or null.
    Scope *scope_ = nullptr;
    //   How many calls are running right now: a call with no scope open opens one, a call inside one joins it.
    int call_depth_ = 0;
    //   How many listeners are hearing something right now: a listener that comes or goes inside a callback would
    //   walk the table the door is walking.
    int a_listener_is_running_ = 0;
    //   Whether the one open scope is hearing its close right now: the reads a listener makes from there are what the
    //   value a rollback put back is shown by, so the refusal above holds for every call but those.
    bool a_scope_is_closing_ = false;
};

}
}
