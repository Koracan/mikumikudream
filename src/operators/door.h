#pragma once

#include "operators/operator.h"
#include "operators/answer.h"
#include "session/session.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   What one call leaves behind for the listeners: its name, its parameters, the face it declared, how deep it ran,
//   and the answer the door handed back.
struct OperatorCallEvent {
    std::string name;
    //   The parameters of the call as the door ran it: a view of them, because the text of a call is valid only while
    //   the call runs and a listener hears about it inside that call.
    const Params *params = nullptr;
    Writes writes;
    int depth = 0;
    CallStatus status = CallStatus::Ran;
    OperatorResult answer;
};

//   What the outermost scope says when it closes.
struct OperatorScopeReport {
    long long calls = 0;
    int deepest = 0;
    //   The last call in this scope that declared writing the edit data: the name the checkpoint this close pushes
    //   takes.
    std::string last_write;
    bool it_was_one_call = false;
};

//   A listener reads what the door says and cannot refuse it. It registers and unregisters with its own scope, on
//   one thread; the door takes no lock. A call a listener makes from a callback is a call of its own and is told
//   too. The door tells them in the order they registered.
class OperatorCallListener {
  public:
    virtual ~OperatorCallListener() = default;

    //   Whether this listener reads this call at all: the door copies the parameters and the whole answer into the
    //   event only for a call one listener says it reads, and a listener that reads none of them never sees one.
    virtual bool reads_the_call(const std::string &, const Writes &, CallStatus, int) const { return false; }

    virtual void note_the_call(const OperatorCallEvent &the_call) = 0;
    virtual void note_the_scope_closed(const OperatorScopeReport &the_scope) {}
};

//   The door: the one place an implementation runs, the one place a landing happens, and the one place that knows
//   how deep a call is.
class OperatorDoor {
  public:
    //   A script is one outermost scope as well: the calls it makes are deeper, so the scope closes once.
    class Scope {
      public:
        Scope();
        ~Scope();
        Scope(const Scope &) = delete;
        Scope &operator=(const Scope &) = delete;
    };

    //   A script: one outermost scope as well, and the one place that knows which session the calls made inside it land
    //   on. The door holds that for the length of the script, so the module that calls from inside a script names no
    //   session and has no way to name a second one. A script inside a script puts the session it stands on back when it
    //   closes and does not open a second scope.
    class ScriptScope {
      public:
        explicit ScriptScope(session::Session &the_session);
        ~ScriptScope();
        ScriptScope(const ScriptScope &) = delete;
        ScriptScope &operator=(const ScriptScope &) = delete;

      private:
        bool it_opened_the_scope_ = false;
        session::Session *the_session_before_ = nullptr;
    };

    static OperatorDoor &instance();

    //   These two answer whether the table took or let go of the listener: a second registration of the one already
    //   there, or either one from inside a callback, is refused and the table is not touched.
    bool listen(OperatorCallListener &listener);
    bool stop_listening(OperatorCallListener &listener);

    int depth() const { return depth_; }

    //   One call: it runs the named implementation on the three values, lands what the answer wrote, and hands the
    //   answer back. The session it ran on is the one it lands on.
    //   The sink is the consumer's: it exists before the call, the implementation writes its typed values into it, and the
    //   door appends its own keys after the answer lands. A call whose answer nobody reads passes none.
    CallStatus call(const std::string &name, const Params &params, session::Session &the_session, OperatorResult &out,
                    io::DataSink *sink = &io::null_sink());

    //   One call made from inside a script: what it runs on was named by the scope the script opened. Outside one there
    //   is nothing to run on, and that is answered rather than guessed.
    CallStatus call_in_the_script(const std::string &name, const Params &params, OperatorResult &out,
                                  io::DataSink *sink = &io::null_sink());

  private:
    OperatorDoor() = default;
    OperatorDoor(const OperatorDoor &) = delete;
    OperatorDoor &operator=(const OperatorDoor &) = delete;

    CallStatus run_the_call(const std::string &name, const Params &params, session::Session &the_session,
                            OperatorResult &out, const Operator *&the_operator, io::DataSink *sink);
    void open_the_scope(bool it_is_a_call);
    void shut_the_scope(bool tell_the_listeners);
    void say_the_call(const OperatorCallEvent &the_call);
    void say_the_scope_closed(const OperatorScopeReport &the_scope);

    std::vector<OperatorCallListener *> listeners_;
    //   The session the script that is running right now stands on: null between scripts.
    session::Session *the_scripts_session_ = nullptr;
    int depth_ = 0;
    //   How many listeners are hearing something right now: a listener that comes or goes inside a callback would
    //   walk the table the door is walking.
    int a_listener_is_running_ = 0;
    OperatorScopeReport the_scope_;
};

}
}
