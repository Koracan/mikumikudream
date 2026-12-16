#pragma once

#include "host/python_script.h"

#include "io/data_sink.h"
#include "operators/answer.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "operators/scope.h"
#include "session/session.h"

#include <memory>
#include <string>

namespace mmdm {
namespace host {

class SessionHost;

//   The checkpoint a scope closes with. The host owns this listener and registers it when the host is made, because
//   the three values are the host's and the call that lands the checkpoint is the host's own call; a listener that
//   held no session would have to fetch one from the environment, and there is nowhere to fetch it from.
//
//   A scope asks for the checkpoint only when some call in it declared writing the edit data and judged yes: no other
//   face can have moved the value, and a call that wrote nothing leaves nothing to push. That is one condition for
//   every kind of layer, so a call that is its own layer and a script push the same way. This listener is registered
//   before the ones a close also wakes, so they look at a session the checkpoint has already landed on.
//
//   Recursion stops in the door and not in a flag here: while a listener hears a close the scope is still open, so
//   the checkpoint's own call joins it instead of closing a second layer.
class CheckpointOnClose final : public operators::OperatorCallListener {
  public:
    explicit CheckpointOnClose(SessionHost &host);
    ~CheckpointOnClose() override;
    CheckpointOnClose(const CheckpointOnClose &) = delete;
    CheckpointOnClose &operator=(const CheckpointOnClose &) = delete;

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
    //   on the real-time preview and on the frame the edit data starts at, one with no window on the export rule.
    explicit SessionHost(bool a_real_window);

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    //   The sink is the front end's own: it exists before the call and this host hands it to the door, so the answer's
    //   typed values land where the caller that will read them put them. A caller with no reader passes none.
    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer, io::DataSink *sink = &io::null_sink());

    template <operators::RegisteredCall Args> auto call(const Args &args, io::DataSink &sink = io::null_sink()) {
        return args.invoke(operators::Target(session_), sink);
    }

    operators::CallStatus call(const operators::OperatorDoor::Binding &binding, const operators::Params &params,
                               operators::OperatorResult &answer, io::DataSink *sink = &io::null_sink()) {
        return operators::OperatorDoor::instance().call(binding, params, session_, answer, sink);
    }

    //   The one scope a front end opens, and the one entry a script, a command, a console line and a request all take:
    //   the calls made inside it land on this host's session, so the front end that opens one never reaches for the
    //   session itself. An empty answer is a scope somebody else has open, and this caller joins it.
    std::unique_ptr<operators::Scope> open_a_scope();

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

    std::unique_ptr<operators::Scope> open_a_scope() override;
    void command_failed(const std::string &line) override;

  private:
    SessionHost &host_;
};

}
}
