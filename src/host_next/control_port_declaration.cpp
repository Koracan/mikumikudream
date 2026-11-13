#include "host_next/control_port_declaration.h"

#include "io/json_writer.h"

#include <string>
#include <vector>

namespace mmdm {

const std::vector<ControlPortRequestDecl> &control_port_requests() {
    static const std::vector<ControlPortRequestDecl> kRequests = {
        {"run_script",
         "run Python code in this host's session; the answer carries what the code left in the global named "
         "result, what it wrote to its two streams, and one line when it raised",
         "code", "", false, ""},
        {"kill",
         "kill the request that is running now and drop the queue that is waiting for the host's thread; ok "
         "only when it really stopped something",
         "", "", true,
         "it has to answer while the host's thread is stuck inside the very request it is meant to stop, so"
         " it is answered on the wire thread itself, without taking a place in the queue - and for the same reason"
         " it is the one place outside the operator layer that reaches into the session: asking a cancellable long"
         " task to cancel itself is a direct write, because an operator call would queue behind the very work the"
         " kill exists to stop (every other session write is an operator)"},
    };
    return kRequests;
}

const std::vector<ControlPortField> &control_port_response_fields() {
    static const std::vector<ControlPortField> kFields = {
        {"status", true, "ok or error; every other cell is there in both cases"},
        {"result", true,
         "what the code left in the global named result ({} when it left the initial value, and what it had "
         "put there when it raised)"},
        {"stdout", true, "everything this run would have written to standard output"},
        {"stderr", true, "everything this run would have written to standard error, the traceback included"},
        {"message", true, "one human line about what went wrong; an empty string when the status is ok"},
    };
    return kFields;
}

// 协议号是这条线读法的故事：格子意思变了必须换号，旧号的意思不许被悄悄改写。

const char *control_port_protocol() { return "mmdm.control/8"; }
const char *control_port_preference_file_name() { return "control-port"; }
const char *control_port_published_file_name() { return "control-port.json"; }
const char *control_port_loopback_address() { return "127.0.0.1"; }

constexpr std::size_t kMaxRequestBytes = 1024 * 1024;
constexpr int kClientTimeoutMs = 1000;
constexpr int kSendTimeoutMs = 10000;
constexpr int kPollIntervalMs = 50;
constexpr std::size_t kMaxClients = 32;

std::size_t control_port_max_request_bytes() { return kMaxRequestBytes; }
int control_port_client_timeout_ms() { return kClientTimeoutMs; }
int control_port_send_timeout_ms() { return kSendTimeoutMs; }
int control_port_poll_interval_ms() { return kPollIntervalMs; }
std::size_t control_port_max_clients() { return kMaxClients; }

namespace {

std::string limits_json() {
    std::string out = "{";
    out += "\"max_request_bytes\":" + json::integer(static_cast<long long>(kMaxRequestBytes));
    out += ",\"client_timeout_ms\":" + json::integer(kClientTimeoutMs);
    out += ",\"send_timeout_ms\":" + json::integer(kSendTimeoutMs);
    out += "}";
    return out;
}

}

std::string control_port_limits_json() { return limits_json(); }

std::string control_port_limits_text() {
    return "max_request_bytes=" + std::to_string(kMaxRequestBytes) +
           " client_timeout_ms=" + std::to_string(kClientTimeoutMs) +
           " send_timeout_ms=" + std::to_string(kSendTimeoutMs);
}

}
