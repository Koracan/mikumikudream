#pragma once

#include "io/text_builder.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct ControlPortField {
    const char *name;
    bool required;
    const char *meaning;
};

struct ControlPortRequestDecl {
    const char *type;
    const char *summary;
    const char *required;
    const char *optional;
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

void write_control_port_limits(io::TextBuilder &out);
void write_control_port_limits_text(io::TextBuilder &out);
std::string control_port_limits_json();
std::string control_port_limits_text();

}
