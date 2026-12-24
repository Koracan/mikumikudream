module;

#include <string>
#include <vector>
#include <cstddef>

module mmdm.host;

import mmdm.text;

namespace mmdm {

const std::vector<ControlPortRequestDecl> &control_port_requests() {
    static const std::vector<ControlPortRequestDecl> kRequests = {
        {"run_script",
         "run Python code in this host's session; the answer carries what the code left in the global named "
         "result, what it wrote to its two streams, and one line when it raised",
         {"code"},
         {},
         false,
         ""},
        {"kill",
         "kill the request that is running now and drop the queue that is waiting for the host's thread; ok "
         "only when it really stopped something",
         {},
         {},
         true,
         "it interrupts the running script and clears the queue on the wire thread; on its next turn the host"
         " asks mmdm.ops.cancel_export() to cancel a pending export"},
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

void write_control_port_limits(TextBuilder &out) {
    out.literal("{\"max_request_bytes\":").integer(static_cast<long long>(kMaxRequestBytes));
    out.literal(",\"client_timeout_ms\":").integer(kClientTimeoutMs);
    out.literal(",\"send_timeout_ms\":").integer(kSendTimeoutMs);
    out.literal("}");
}

std::string control_port_limits_json() {
    TextBuilder out;
    write_control_port_limits(out);
    return out.take();
}

void write_control_port_limits_text(TextBuilder &out) {
    out.literal("max_request_bytes=").integer(static_cast<long long>(kMaxRequestBytes));
    out.literal(" client_timeout_ms=").integer(kClientTimeoutMs);
    out.literal(" send_timeout_ms=").integer(kSendTimeoutMs);
}

std::string control_port_limits_text() {
    TextBuilder out;
    write_control_port_limits_text(out);
    return out.take();
}

}
