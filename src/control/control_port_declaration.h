#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct ControlPortField {
    const char* name;
    bool required;
    const char* meaning;
};

class HostView;

struct ControlPortHostReadings {
    long long polls = 0;
    long long served = 0;
    long long dropped = 0;
    bool modal = false;
};

typedef std::string (*ControlPortBlockReader)(HostView* view,
                                              const ControlPortHostReadings& readings);

struct ControlPortBlockDecl {
    const char* block;
    const char* fields_key;
    const std::vector<ControlPortField>* fields;
};

struct ControlPortOpBlock {
    const ControlPortBlockDecl* declared;
    ControlPortBlockReader read;
};

struct ControlPortOpDecl {
    const char* op;
    const char* summary;
    const char* takes;
    bool control;
    const char* why;
    const ControlPortOpBlock* block;
};

const std::vector<ControlPortOpDecl>& control_port_ops();

const std::vector<ControlPortOpDecl>& control_port_shared_ops();

struct ControlPortControlRequest {
    const char* op;
    const char* takes;
    const char* summary;
    const char* why;
};
const std::vector<ControlPortControlRequest>& control_port_control_requests();

const std::vector<ControlPortField>& control_port_request_fields();

const std::vector<ControlPortField>& control_port_response_fields();

const std::vector<ControlPortField>& control_port_widget_fields();

const std::vector<ControlPortField>& control_port_phase_fields();

const std::vector<ControlPortField>& control_port_window_fields();

const std::vector<ControlPortBlockDecl>& control_port_blocks();

const ControlPortBlockDecl& control_port_widgets_block();
const ControlPortBlockDecl& control_port_phases_block();
const ControlPortBlockDecl& control_port_window_block();

const std::vector<ControlPortField>& control_port_status_fields();

const std::vector<ControlPortField>& control_port_limit_fields();

const std::vector<ControlPortField>& control_port_control_absent_fields();

const std::vector<ControlPortField>& control_port_control_block_fields();

const char* control_port_life_refusal();

const char* control_port_protocol();
constexpr const char* kControlPortSurface = "control_port";
const char* control_port_preference_file_name();
const char* control_port_published_file_name();
const char* control_port_loopback_address();

std::size_t control_port_max_request_bytes();
int control_port_client_timeout_ms();
int control_port_send_timeout_ms();
int control_port_poll_interval_ms();
std::size_t control_port_max_clients();

std::string control_port_limits_json();
std::string control_port_limits_text();

}
