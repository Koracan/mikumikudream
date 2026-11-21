#pragma once

#include "host/python_script.h"

#include "io/data_sink.h"
#include "operators/answer.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "session/session.h"

#include <memory>
#include <string>

namespace mmdm {
namespace host {

class SessionHost;

//   The checkpoint an outermost scope closes with. The host owns this listener and registers it when the host is
//   made, because the three values are the host's and the call that lands the checkpoint is the host's own call; a
//   listener that held no session would have to fetch one from the environment, and there is nowhere to fetch it
//   from.
//
//   The door reports the end of an outermost scope twice - a call that is its own scope says so in its own
//   broadcast, a script says so when it closes - and both reports land in one push. A scope asks for the checkpoint
//   only when some call in it declared writing the edit data: no other face can have moved the value. A one-call
//   scope pushes on its broadcast, before the listeners registered after this one hear it, so they look at a session
//   the checkpoint has already landed on.
//
//   Recursion stops in the door's depth and not in a flag here: while a listener hears a close the scope is still
//   open, so the checkpoint's own call runs one level deeper and its close is told to nobody.
class CheckpointOnClose final : public operators::OperatorCallListener {
  public:
    explicit CheckpointOnClose(SessionHost &host);
    ~CheckpointOnClose() override;
    CheckpointOnClose(const CheckpointOnClose &) = delete;
    CheckpointOnClose &operator=(const CheckpointOnClose &) = delete;

    bool reads_call(const std::string &name, const operators::Writes &writes, operators::CallStatus status,
                    int depth) const override;
    void note_call(const operators::OperatorCallEvent &call) override;
    void note_scope_closed(const operators::OperatorScopeReport &scope) override;

  private:
    void push(const std::string &label);

    SessionHost &host_;
};

//   The host: the three values this run stands on, and the one call an interface or a script makes. It holds no
//   accounting cells and no store: what an operator may read or write beyond the values belongs to the layer that
//   answers for it. Its one listener is the checkpoint: a step is a scope, and the scope closes here.
class SessionHost {
  public:
    //   A session born here, standing on the birth view of this front end: a host with a real window behind it is born
    //   on the real-time preview and on the frame the document starts at, one with no window on the export rule.
    explicit SessionHost(bool a_real_window);

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    //   The sink is the front end's own: it exists before the call and this host hands it to the door, so the answer's
    //   typed values land where the caller that will read them put them. A caller with no reader passes none.
    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer, io::DataSink *sink = &io::null_sink());

    //   A script stands on this host's session: the scope the script opens here is the one the door lands the calls
    //   made inside it on, so the front end that runs a script never reaches for the session itself.
    operators::OperatorDoor::ScriptScope open_a_script_scope();

    //   The scope one command opens: the same door a script opens, so a command called from inside a script lands on the
    //   session that script named and does not open a second.
    std::unique_ptr<operators::OperatorDoor::ScriptScope> open_a_command_scope();

    const session::Session &session() const { return session_; }

  private:
    session::Session session_;
    CheckpointOnClose checkpoint_;
};

//   The front end of a run with no window: a command's door opens on the host it stands on, and what a command failed
//   with goes where such a run says everything else.
class NoWindowFront final : public CommandFront {
  public:
    explicit NoWindowFront(SessionHost &host);

    std::unique_ptr<operators::OperatorDoor::ScriptScope> open_a_command_scope() override;
    void command_failed(const std::string &line) override;

  private:
    SessionHost &host_;
};

}
}
