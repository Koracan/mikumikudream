#pragma once

#include "control/host.h"

#include <memory>
#include <string>

namespace mmdm {

struct PortWireStart {
    bool listening = false;
    bool refused = false;
    int exit_code = 0;
    std::string message;
    std::string address;
    int port = 0;
};

class ControlPort final : public QueueDrainer {
  public:
    ControlPort();
    ~ControlPort();
    ControlPort(const ControlPort &) = delete;
    ControlPort &operator=(const ControlPort &) = delete;

    void use_the_session(mmdm::gui::AppSession &session);

    void use_the_session_access(mmdm::SessionAccess &access);

    void attach_the_view(HostView &view);

    PortWireStart start_the_wire(int wanted_port);
    void stop();

    void drain_once() override;

    bool wait_for_a_named_quit(int wait_ms);

    void refresh_modal();

    bool listening() const;
    int port() const;
    std::string address() const;
    long long polls() const;
    long long served() const;
    long long dropped() const;
    bool modal_up() const;
    long long wire_polls() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}
