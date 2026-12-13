#pragma once

#include "host/host_hooks.h"

#include <memory>
#include <string>

namespace mmdm {

class CommandFront;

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
    explicit ControlPort(CommandFront &front);
    ~ControlPort();
    ControlPort(const ControlPort &) = delete;
    ControlPort &operator=(const ControlPort &) = delete;

    PortWireStart start_wire(int wanted_port);
    void stop();

    void drain_once() override;

    bool listening() const;
    int port() const;
    std::string address() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}
