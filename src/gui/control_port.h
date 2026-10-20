#pragma once

#include "control/host.h"

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;

struct ControlPortRequest {
    bool no_port = false;
    bool port_given = false;
    int port = 0;
};

struct ControlPortRequestParse {
    ControlPortRequest request;
    bool refused = false;
    int exit_code = 0;
    std::string message;
};

ControlPortRequestParse parse_control_port_request(const std::vector<std::string> &args);

struct ControlPortPlan {
    bool enabled = true;
    int port = 0;
    std::string source;
    std::string reason;
    bool refused = false;
    int exit_code = 0;
    std::string message;
};
ControlPortPlan plan_control_port(const ControlPortRequest &request);

struct ControlPortStart {
    bool listening = false;
    bool refused = false;
    int exit_code = 0;
    std::string message;
    std::string address;
    int port = 0;
    std::string file;
    std::string source;
    std::string reason;
    std::string report_line;
};

struct ControlPortPreference {
    bool enabled = true;
    bool refused = false;
    std::string message;
    std::string source;
    std::string reason;
};
ControlPortPreference read_control_port_preference();

class ControlPort {
  public:
    ControlPort();
    ~ControlPort();
    ControlPort(const ControlPort &) = delete;
    ControlPort &operator=(const ControlPort &) = delete;

    ControlPortStart start(MainWindow &window, const ControlPortPlan &plan);
    void stop();

    bool listening() const;
    int port() const;
    std::string address() const;
    std::string file() const;
    std::string source() const;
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
}
