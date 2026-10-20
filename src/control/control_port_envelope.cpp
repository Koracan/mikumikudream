#include "control/control_port.h"

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/session_state_json.h"
#include "session/timeline.h"
#include "session/undo.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#error "the control port is implemented for Windows only (the GUI target is built with vcvars64)"
#endif

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

namespace control_port_detail {

std::string trim(const std::string &text) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' || text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin &&
           (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' || text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

std::string declared_field_names(const std::vector<ControlPortField> &fields) {
    std::string out;
    for (const ControlPortField &field : fields) {
        if (!out.empty())
            out += ", ";
        out += field.name;
    }
    return out;
}

std::string declared_op_names_text() {
    std::string out;
    for (const ControlPortOpDecl &op : control_port_ops()) {
        if (!out.empty())
            out += " / ";
        out += op.op;
    }
    return out;
}

long long now_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

long long process_id() { return static_cast<long long>(GetCurrentProcessId()); }

bool declares_edit_writes(const std::string &name) {
    const mmdm::Operator *op = mmdm::Registry::instance().find(name);
    return op != nullptr && op->declaration.writes_edit_data;
}

bool declares_data_answer(const std::string &name) {
    const mmdm::Operator *op = mmdm::Registry::instance().find(name);
    return op != nullptr && op->declaration.answer_carries_data;
}

std::string peer_name(const sockaddr_in &peer) {
    char host[64] = {0};
    if (::inet_ntop(AF_INET, &peer.sin_addr, host, sizeof(host)) == nullptr) {
        std::snprintf(host, sizeof(host), "(unreadable address)");
    }
    return std::string(host) + ":" + std::to_string(ntohs(peer.sin_port));
}

const JsonValue *member_of(const JsonValue &object, const std::string &name) {
    for (const auto &pair : object.members) {
        if (pair.first == name)
            return &pair.second;
    }
    return nullptr;
}

bool is_one_json_object(const std::string &text) {
    JsonValue value;
    std::string problem;
    JsonReader reader(text);
    return reader.parse(&value, &problem) && value.kind == JsonValue::Kind::Object;
}

std::string string_array_json(const std::vector<std::string> &lines) {
    std::string out = "[";
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (i != 0)
            out += ",";
        out += json::quote(lines[i]);
    }
    out += "]";
    return out;
}

std::string first_line_of(const std::string &text, std::size_t limit) {
    std::size_t begin = 0;
    for (;;) {
        const std::size_t end = text.find('\n', begin);
        const std::string line = trim(text.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        if (!line.empty()) {
            return line.size() > limit ? line.substr(0, limit) + "..." : line;
        }
        if (end == std::string::npos)
            return std::string();
        begin = end + 1;
    }
}

std::string undeclared_field_refusal(const JsonValue &root) {
    for (const auto &pair : root.members) {
        bool declared = false;
        for (const ControlPortField &field : control_port_request_fields()) {
            declared = declared || field.name == pair.first;
        }
        if (declared)
            continue;
        return "control_port: refusing: the request has no field named '" + pair.first +
               "' (it declares: " + declared_field_names(control_port_request_fields()) +
               "); an undeclared field would be silently ignored, so it is refused; nothing was done";
    }
    return std::string();
}

RequestName name_of(const std::string &text) {
    RequestName name;
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object)
        return name;
    const JsonValue *op = member_of(root, "op");
    if (op == nullptr || op->kind != JsonValue::Kind::String)
        return name;
    name.op = op->text;
    if (name.op == "run_script") {
        const JsonValue *code = member_of(root, "script");
        const JsonValue *path = member_of(root, "script_path");
        if (code != nullptr && code->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + first_line_of(code->text, 60);
        } else if (path != nullptr && path->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + path->text;
        } else {
            name.summary = "run_script";
        }
    } else if (name.op == "run_operator") {
        const JsonValue *which = member_of(root, "operator");
        name.summary = which != nullptr && which->kind == JsonValue::Kind::String ? "run_operator: " + which->text
                                                                                  : std::string("run_operator");
    } else {
        name.summary = name.op;
    }
    return name;
}

bool is_control_request(const RequestName &name, std::string *op) {
    if (name.op.empty())
        return false;
    for (const ControlPortControlRequest &request : control_port_control_requests()) {
        if (name.op == request.op) {
            *op = name.op;
            return true;
        }
    }
    return false;
}

bool control_request_takes(const std::string &op, const std::string &field) {
    for (const ControlPortControlRequest &request : control_port_control_requests()) {
        if (op != request.op)
            continue;
        const std::string list = request.takes;
        std::size_t begin = 0;
        for (;;) {
            const std::size_t comma = list.find(',', begin);
            const std::string token =
                trim(list.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin));
            if (!token.empty() && token == field)
                return true;
            if (comma == std::string::npos)
                return false;
            begin = comma + 1;
        }
    }
    return false;
}

std::string control_request_takes_text(const std::string &op) {
    for (const ControlPortControlRequest &request : control_port_control_requests()) {
        if (op != request.op)
            continue;
        const std::string takes = request.takes;
        return takes.empty() ? std::string("no argument at all") : ("these fields: " + takes);
    }
    return "no argument at all";
}

bool outcome_judged_yes(const PortOutcome &outcome) { return outcome.exit_code == 0 && !outcome.refused; }

const char *ok_json(const PortOutcome &outcome) { return outcome_judged_yes(outcome) ? "true" : "false"; }

std::string status_bits_json() {
    std::string out = "{";
    out += json::quote("state") + ":\"finished\",";
    out += json::quote("complete") + ":true,";
    out += json::quote("deferred") + ":false";
    out += "}";
    return out;
}

std::string queue_json(const PortQueue &queue) {
    std::string out = "{";
    out += json::quote("polls") + ":" + json::integer(queue.polls);
    out += "," + json::quote("accepted") + ":" + json::integer(queue.accepted);
    out += "," + json::quote("received") + ":" + json::integer(queue.received);
    out += "," + json::quote("queued") + ":" + json::integer(queue.queued);
    out += "," + json::quote("started") + ":" + json::integer(queue.started);
    out += "," + json::quote("answers") + ":" + json::integer(queue.answers);
    out += "," + json::quote("control_answers") + ":" + json::integer(queue.control_answers);
    out += "," + json::quote("cleared") + ":" + json::integer(queue.cleared);
    out += "," + json::quote("delivered") + ":" + json::integer(queue.delivered);
    out += "," + json::quote("undelivered") + ":" + json::integer(queue.undelivered);
    out += "," + json::quote("send_errors") + ":" + json::integer(queue.send_errors);
    out += "," + json::quote("send_zero") + ":" + json::integer(queue.send_zero);
    out += "," + json::quote("abandoned") + ":" + json::integer(queue.abandoned);
    out += "," + json::quote("depth") + ":" + json::integer(queue.depth);
    out += "," + json::quote("waited_ms") + ":" + json::integer(queue.waited_ms);
    out += "," + json::quote("waited_polls") + ":" + json::integer(queue.waited_polls);
    out += "," + json::quote("modal_when_read") + ":" + std::string(queue.modal_when_read ? "true" : "false");
    out += "}";
    return out;
}

std::string state_block_json(HostView *view, const mmdm::gui::AppSession *session) {
    if (view != nullptr)
        return view->session_state_json();
    if (session == nullptr)
        return "{}";
    return mmdm::gui::session_state_json(*session, std::string(kControlPortSurface), nullptr, nullptr, nullptr);
}

std::string served_ops_json() {
    std::string out = "[";
    bool first = true;
    for (const ControlPortOpDecl &op : control_port_ops()) {
        if (!first)
            out += ",";
        first = false;
        out += json::quote(op.op);
    }
    out += "]";
    return out;
}

const ControlPortOpDecl *declared_on_demand_op(const std::string &op) {
    for (const ControlPortOpDecl &row : control_port_ops()) {
        if (op == row.op && row.block != nullptr && row.block->declared != nullptr)
            return &row;
    }
    return nullptr;
}

const ControlPortOpBlock *declared_block_reader(const std::string &block) {
    for (const ControlPortOpDecl &row : control_port_ops()) {
        if (row.block != nullptr && row.block->declared != nullptr && block == row.block->declared->block) {
            return row.block;
        }
    }
    return nullptr;
}

std::string response_json(HostView *view, const mmdm::gui::AppSession *session, const PortOutcome &outcome,
                          long long duration_ms, int port, const PortQueue &queue) {
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + ok_json(outcome);
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("traceback") + ":" + json::quote(outcome.traceback);
    out += "," + json::quote("log") + ":" + string_array_json(outcome.log);
    out += "," + json::quote("outputs") + ":[";
    for (std::size_t i = 0; i < outcome.outputs.size(); ++i) {
        if (i != 0)
            out += ",";
        out += "{" + json::quote("role") + ":" + json::quote(outcome.outputs[i].role);
        out += "," + json::quote("path") + ":" + json::quote(outcome.outputs[i].path);
        out += "," + json::quote("bytes") + ":" + json::integer(outcome.outputs[i].bytes);
        out += "," + json::quote("sha256") + ":" + json::quote(outcome.outputs[i].sha256) + "}";
    }
    out += "]";
    out += "," + json::quote("state") + ":" + state_block_json(view, session);
    if (!outcome.block_json.empty()) {
        out += "," + json::quote(outcome.on_demand_block) + ":" + outcome.block_json;
    }
    if (!outcome.data.empty()) {
        out += "," + json::quote("data") + ":" + outcome.data;
    }
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + control_port_limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

PortOutcome refusal_outcome(const std::string &op, const std::string &context, const std::string &line) {
    PortOutcome outcome;
    outcome.op = op;
    outcome.context = context;
    outcome.refused = true;
    outcome.exit_code = mmdm::exit_code_refused();
    outcome.refusal = line;
    outcome.text = line;
    return outcome;
}

std::string control_response_json(const PortOutcome &outcome, long long duration_ms, const PortQueue &queue,
                                  const ControlFacts &facts, int port) {
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + ok_json(outcome);
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    if (!outcome.serves.empty()) {
        out += "," + json::quote("ops") + ":" + outcome.serves;
    }
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("control") + ":{" + json::quote("killed") + ":";
    if (facts.killed) {
        out += "{" + json::quote("op") + ":" + json::quote(facts.killed_op);
        out += "," + json::quote("connection") + ":" + json::integer(static_cast<long long>(facts.killed_connection));
        out += "," + json::quote("peer") + ":" + json::quote(facts.killed_peer);
        out += "," + json::quote("running_ms") + ":" + json::integer(facts.killed_running_ms);
        out += "}";
    } else {
        out += "null";
    }
    out += "," + json::quote("cleared") + ":" + json::integer(facts.cleared);
    out += "," + json::quote("abandoned") + ":" + json::integer(facts.abandoned);
    out += "," + json::quote("running") + ":";
    if (facts.running.active) {
        out += "{" + json::quote("op") + ":" + json::quote(facts.running.op);
        out += "," + json::quote("connection") + ":" + json::integer(static_cast<long long>(facts.running.sequence));
        out += "," + json::quote("peer") + ":" + json::quote(facts.running.peer);
        out += "," + json::quote("running_ms") + ":" + json::integer(facts.running_ms);
        out += "}";
    } else {
        out += "null";
    }
    out += "}";
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + control_port_limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

}

}
