#pragma once

#include "host_next/app_session_host.h"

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

class ControlPort final : public host::QueueDrainer {
  public:
    ControlPort();
    ~ControlPort();
    ControlPort(const ControlPort &) = delete;
    ControlPort &operator=(const ControlPort &) = delete;

    //   The port knows the door and the one that lends a ticket; it does not hold the session.
    void use_the_session_lender(mmdm::SessionLender &access);

    void attach_the_view(host::HostView *view);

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
