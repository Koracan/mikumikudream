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

    void use_the_session(mmdm::session::AppSession &session);

    void use_the_session_access(mmdm::SessionAccess &access);

    void attach_the_view(HostView *view);

    PortWireStart start_the_wire(int wanted_port);
    void stop();

    void drain_once() override;

    void refresh_modal();

    bool listening() const;
    int port() const;
    std::string address() const;
    bool modal_up() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}
