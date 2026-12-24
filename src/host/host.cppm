module;

#include <cstddef>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

#include "host/python_script.h"
#include "io/data_sink.h"

export module mmdm.host;

import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.operators;
import mmdm.runtime;
import mmdm.session;
import mmdm.text;
import mmdm.viewport;

export namespace mmdm {

//   The one document both front ends answer with: the schema string that names its shape, the four exit codes, the
//   Python module a script imports, the operator table this build registered, and the control port. Two front ends,
//   one shape - a reader of either document finds the same sections in the same order, and the table is the only part
//   that differs because the interface layer registers names of its own that the windowless front end does not carry.
//
//   The version is passed in: the executable knows which version it was built as, this layer does not.
std::string api_json_text(const std::string &version);

struct ControlPortField {
    const char *name;
    bool required;
    const char *meaning;
};

struct ControlPortRequestDecl {
    const char *type;
    const char *summary;
    std::vector<std::string> required;
    std::vector<std::string> optional;
    bool skips_queue;
    const char *why;
};

const std::vector<ControlPortRequestDecl> &control_port_requests();

const std::vector<ControlPortField> &control_port_response_fields();

constexpr const char *kControlPortSurface = "control_port";
const char *control_port_preference_file_name();
const char *control_port_published_file_name();
const char *control_port_loopback_address();

std::size_t control_port_max_request_bytes();
int control_port_client_timeout_ms();
int control_port_send_timeout_ms();
int control_port_poll_interval_ms();
std::size_t control_port_max_clients();

void write_control_port_limits(TextBuilder &out);
void write_control_port_limits_text(TextBuilder &out);
std::string control_port_limits_json();
std::string control_port_limits_text();

namespace host {

//   What a window answers about itself, and the clock its port runs on: those live with the host because a port is a
//   run's own, not a window's.

class HostView {
  public:
    virtual ~HostView() = default;

    //  The pixel pair this request would draw into: a host with a window asks the window, a host without one hands over
    //  the canvas it was given.
    virtual mmdm::ViewportSite viewport_site() const = 0;
};

class QueueDrainer {
  public:
    virtual ~QueueDrainer() = default;
    virtual void drain_once() = 0;
};

class HostDrain {
  public:
    virtual ~HostDrain() = default;
    virtual void begin(QueueDrainer &queue) = 0;
    virtual void end() = 0;
};

}

namespace host {

class HostObserver final : public operators::OperatorCallListener {
  public:
    HostObserver();
    ~HostObserver() override;
    HostObserver(const HostObserver &) = delete;
    HostObserver &operator=(const HostObserver &) = delete;

    bool reads_call(operators::OperatorId id, const operators::Writes &writes, operators::CallStatus status,
                    int depth) const override;
    bool reads_failures() const override;
    void note_call(const operators::OperatorCallEvent &call) override;
    void note_scope_closed(const operators::OperatorScopeReport &scope) override;
};

void note_toast(std::string_view text, bool failure);
void note_export_terminal(const operators::ExportProgress &report);

}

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
    void push(std::string_view label);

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
    ~SessionHost();

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    //   The sink is the front end's own: it exists before the call and this host hands it to the door, so the answer's
    //   typed values land where the caller that will read them put them. A caller with no reader passes none.
    template <operators::RegisteredCall Args>
    operators::Error call(const Args &args, io::DataSink &sink = io::null_sink()) {
        operators::CallStatus status;
        return args.invoke(operators::Target(session_), sink, status);
    }

    //   The one scope a front end opens, and the one entry a script, a command, a console line and a request all take:
    //   the calls made inside it land on this host's session, so the front end that opens one never reaches for the
    //   session itself. An empty answer is a scope somebody else has open, and this caller joins it.
    std::unique_ptr<operators::Scope> open_a_scope();

    const session::Session &session() const { return session_; }

  private:
    session::Session session_;
    CheckpointOnClose checkpoint_;
    HostObserver observer_;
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
