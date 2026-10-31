#ifndef MMDM_CONTROL_CONTROL_PORT_INTERNAL_H
#define MMDM_CONTROL_CONTROL_PORT_INTERNAL_H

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
#error "the control port is implemented for Windows only (winsock2 is the wire there)"
#endif

namespace mmdm {

namespace control_port_detail {

struct JsonValue {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    std::string text;
    std::vector<JsonValue> items;
    std::vector<std::pair<std::string, JsonValue>> members;
};

class JsonReader {
  public:
    explicit JsonReader(const std::string &source) : text_(source) {}

    bool parse(JsonValue *out, std::string *error) {
        skip_space();
        if (!value(out, 0)) {
            *error = problem_;
            return false;
        }
        skip_space();
        if (at_ != text_.size()) {
            *error = "there is text after the JSON value at byte " + std::to_string(at_);
            return false;
        }
        return true;
    }

  private:
    static constexpr int kMaxDepth = 32;

    void skip_space() {
        while (at_ < text_.size()) {
            const char c = text_[at_];
            if (c != ' ' && c != '\t' && c != '\n' && c != '\r')
                break;
            ++at_;
        }
    }

    bool literal(const char *word) {
        const std::size_t size = std::char_traits<char>::length(word);
        if (text_.compare(at_, size, word) != 0)
            return false;
        at_ += size;
        return true;
    }

    static void append_utf8(std::string &out, std::uint32_t code) {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool hex4(std::uint32_t *out) {
        if (at_ + 4 > text_.size())
            return false;
        std::uint32_t code = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = text_[at_++];
            code <<= 4;
            if (c >= '0' && c <= '9') {
                code |= static_cast<std::uint32_t>(c - '0');
            } else if (c >= 'a' && c <= 'f') {
                code |= static_cast<std::uint32_t>(c - 'a' + 10);
            } else if (c >= 'A' && c <= 'F') {
                code |= static_cast<std::uint32_t>(c - 'A' + 10);
            } else {
                return false;
            }
        }
        *out = code;
        return true;
    }

    bool string_value(std::string *out) {
        if (at_ >= text_.size() || text_[at_] != '"')
            return false;
        ++at_;
        out->clear();
        while (at_ < text_.size()) {
            const char c = text_[at_++];
            if (c == '"')
                return true;
            if (c != '\\') {
                out->push_back(c);
                continue;
            }
            if (at_ >= text_.size())
                return false;
            const char escape = text_[at_++];
            switch (escape) {
            case '"':
                out->push_back('"');
                break;
            case '\\':
                out->push_back('\\');
                break;
            case '/':
                out->push_back('/');
                break;
            case 'b':
                out->push_back('\b');
                break;
            case 'f':
                out->push_back('\f');
                break;
            case 'n':
                out->push_back('\n');
                break;
            case 'r':
                out->push_back('\r');
                break;
            case 't':
                out->push_back('\t');
                break;
            case 'u': {
                std::uint32_t code = 0;
                if (!hex4(&code))
                    return false;
                if (code >= 0xD800 && code <= 0xDBFF && at_ + 1 < text_.size() && text_[at_] == '\\' &&
                    text_[at_ + 1] == 'u') {
                    at_ += 2;
                    std::uint32_t low = 0;
                    if (!hex4(&low))
                        return false;
                    if (low >= 0xDC00 && low <= 0xDFFF) {
                        code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    } else {
                        append_utf8(*out, 0xFFFD);
                        code = low;
                    }
                }
                append_utf8(*out, code);
                break;
            }
            default:
                return false;
            }
        }
        return false;
    }

    bool value(JsonValue *out, int depth) {
        if (depth > kMaxDepth) {
            problem_ = "it nests deeper than " + std::to_string(kMaxDepth) + " levels";
            return false;
        }
        if (at_ >= text_.size()) {
            problem_ = "it ends before the value";
            return false;
        }
        const char c = text_[at_];
        if (c == '{') {
            ++at_;
            out->kind = JsonValue::Kind::Object;
            skip_space();
            if (at_ < text_.size() && text_[at_] == '}') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                std::string key;
                if (!string_value(&key)) {
                    problem_ = "an object key at byte " + std::to_string(at_) + " is not a quoted name";
                    return false;
                }
                skip_space();
                if (at_ >= text_.size() || text_[at_] != ':') {
                    problem_ = "the key '" + key + "' is not followed by ':'";
                    return false;
                }
                ++at_;
                skip_space();
                JsonValue member;
                if (!value(&member, depth + 1))
                    return false;
                out->members.emplace_back(key, std::move(member));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == '}') {
                    ++at_;
                    return true;
                }
                problem_ = "the object is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '[') {
            ++at_;
            out->kind = JsonValue::Kind::Array;
            skip_space();
            if (at_ < text_.size() && text_[at_] == ']') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                JsonValue item;
                if (!value(&item, depth + 1))
                    return false;
                out->items.push_back(std::move(item));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == ']') {
                    ++at_;
                    return true;
                }
                problem_ = "the array is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '"') {
            out->kind = JsonValue::Kind::String;
            if (!string_value(&out->text)) {
                problem_ = "a string is not closed at byte " + std::to_string(at_);
                return false;
            }
            return true;
        }
        if (literal("true")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = true;
            return true;
        }
        if (literal("false")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = false;
            return true;
        }
        if (literal("null")) {
            out->kind = JsonValue::Kind::Null;
            return true;
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            std::size_t end = at_;
            if (text_[end] == '-')
                ++end;
            while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9')
                ++end;
            if (end < text_.size() && text_[end] == '.') {
                ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9')
                    ++end;
            }
            if (end < text_.size() && (text_[end] == 'e' || text_[end] == 'E')) {
                ++end;
                if (end < text_.size() && (text_[end] == '+' || text_[end] == '-'))
                    ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9')
                    ++end;
            }
            const std::string token = text_.substr(at_, end - at_);
            char *stop = nullptr;
            const double number = std::strtod(token.c_str(), &stop);
            if (stop == nullptr || *stop != '\0') {
                problem_ = "'" + token + "' is not a number";
                return false;
            }
            at_ = end;
            out->kind = JsonValue::Kind::Number;
            out->number = number;
            return true;
        }
        problem_ = "byte " + std::to_string(at_) + " is not the start of a JSON value";
        return false;
    }

    const std::string &text_;
    std::size_t at_ = 0;
    std::string problem_;
};

struct RequestName {
    std::string op;
    std::string summary;
};

struct PortOutcome {
    bool refused = false;
    int exit_code = 0;
    std::string op;
    std::string on_demand_block;
    std::string block_json;
    std::string serves;
    std::string data;
    std::string context = "execute";
    std::string text;
    std::string traceback;
    std::vector<std::string> log;
    std::vector<mmdm::OperatorOutput> outputs;
    std::string refusal;
};

struct ScriptAnswer {
    bool ok = true;
    std::string result_json = "{}";
    std::string standard_output;
    std::string standard_error;
    std::string message;
};

struct PortQueue {
    long long polls = 0;
    long long accepted = 0;
    long long received = 0;
    long long queued = 0;
    long long started = 0;
    long long answers = 0;
    long long control_answers = 0;
    long long cleared = 0;
    long long delivered = 0;
    long long undelivered = 0;
    long long send_errors = 0;
    long long send_zero = 0;
    long long abandoned = 0;
    long long depth = 0;
    long long waited_ms = 0;
    long long waited_polls = 0;
    bool modal_when_read = false;
};

struct RunningRequest {
    bool active = false;
    unsigned long long sequence = 0;
    std::string op;
    std::string summary;
    std::string peer;
    long long started_ms = 0;
    bool abandoned = false;
};

struct ControlFacts {
    bool killed = false;
    std::string killed_op;
    unsigned long long killed_connection = 0;
    std::string killed_peer;
    long long killed_running_ms = 0;
    long long cleared = 0;
    RunningRequest running;
    long long running_ms = 0;
    long long abandoned = 0;
};

//  这一格只由清队那条路写：当前这一跑是被谁打断的（kill / 宿主被叫停）。答案组装读它，不另猜。

enum class ScriptKiller { Nobody, Kill, Quit };

struct ClearedWork {
    RunningRequest victim;
    long long cleared = 0;
    bool interrupted = false;
    std::string victim_text;
};

struct Client {
    SOCKET socket = INVALID_SOCKET;
    unsigned long long sequence = 0;
    std::string peer;
    std::string incoming;
    std::string request;
    std::string head;
    bool overflow = false;
    bool saw_eof = false;
    bool abandoned = false;
    bool ready = false;
    long long ready_ms = 0;
    bool answer_pending = false;
    bool refused_unfinished = false;
    bool draining = false;
    bool answered = false;
    bool dead = false;
    long long last_progress_ms = 0;
    std::string outgoing;
    std::size_t sent = 0;
    long long queued_ms = 0;
};

struct PendingRequest {
    unsigned long long sequence = 0;
    std::string peer;
    std::string text;
    bool code_request = false;
    std::string refusal;
    std::string op;
    std::string summary;
    long long read_ms = 0;
    long long read_polls = 0;
    long long started_ms = 0;
    long long started_polls = 0;
    bool abandoned = false;
    bool modal_when_read = false;
};

struct FinishedAnswer {
    unsigned long long sequence = 0;
    std::string body;
};

struct PortCounters {
    long long polls = 0;
    long long served = 0;
    long long dropped = 0;
    long long send_errors = 0;
    long long send_zero = 0;
    long long accepted = 0;
    long long received = 0;
    long long queued = 0;
    long long polls_wire = 0;
    long long started = 0;
    long long answers = 0;
    long long control_answers = 0;
    long long cleared = 0;
    long long delivered = 0;
    long long undelivered = 0;
    long long abandoned = 0;
};

PortOutcome refusal_outcome(const std::string &op, const std::string &context, const std::string &line);
RequestName name_of(const std::string &text);
bool a_new_shape_request(const std::string &text);
bool a_new_shape_request_in_a_head(const std::string &head);
ScriptAnswer script_answer_of(const mmdm::ScriptReport &report);
std::string script_answer_json(const ScriptAnswer &answer);
std::string the_interrupted_line(ScriptKiller killer);
std::string the_dropped_from_the_queue_line(ScriptKiller killer);
bool control_request_takes(const std::string &op, const std::string &field);
bool declares_data_answer(const std::string &name);
bool declares_edit_writes(const std::string &name);
bool is_control_request(const RequestName &name, std::string *op);
bool is_one_json_object(const std::string &text);
const ControlPortOpBlock *declared_block_reader(const std::string &block);
const ControlPortOpDecl *declared_on_demand_op(const std::string &op);
const JsonValue *member_of(const JsonValue &object, const std::string &name);
long long now_ms();
std::string control_request_takes_text(const std::string &op);
std::string control_response_json(const PortOutcome &outcome, long long duration_ms, const PortQueue &queue,
                                  const ControlFacts &facts, int port);
std::string declared_op_names_text();
std::string peer_name(const sockaddr_in &peer);
std::string response_json(HostView *view, const mmdm::gui::AppSession *session, const PortOutcome &outcome,
                          long long duration_ms, int port, const PortQueue &queue);
std::string served_ops_json();
std::string undeclared_field_refusal(const JsonValue &root);

struct BusyFlag {
    bool *flag;
    explicit BusyFlag(bool *target) : flag(target) { *flag = true; }
    ~BusyFlag() { *flag = false; }
};

struct ScriptRunningFlag {
    std::atomic<bool> *flag;
    explicit ScriptRunningFlag(std::atomic<bool> *target) : flag(target) { flag->store(true); }
    ~ScriptRunningFlag() { flag->store(false); }
};

}

using namespace control_port_detail;

struct ControlPort::Impl {
    HostView *window = nullptr;
    mmdm::gui::AppSession *session = nullptr;
    mmdm::SessionAccess *session_access = nullptr;
    std::unique_ptr<mmdm::ScriptInterpreter> interpreter;
    std::unique_ptr<mmdm::ScriptInterpreter> code_interpreter;
    bool busy = false;
    std::atomic<bool> modal{false};
    std::atomic<bool> script_running{false};
    std::atomic<mmdm::gui::AppSession *> session_for_cancel{nullptr};
    enum class SendFault { Error, Zero };
    std::vector<SendFault> send_faults;

    mutable std::mutex mutex;
    std::condition_variable wakeup;
    std::condition_variable started_cv;
    std::thread thread;
    bool stop_requested = false;
    bool startup_ready = false;
    std::string startup_problem;
    std::deque<PendingRequest> queue;
    std::deque<PendingRequest> refusals;
    std::deque<FinishedAnswer> finished;
    RunningRequest running;
    ScriptKiller killed_by = ScriptKiller::Nobody;
    std::atomic<bool> quit_requested{false};
    bool quit_answered = false;
    unsigned long long quit_sequence = 0;
    std::condition_variable quit_cv;
    PortCounters counters;
    unsigned long long next_sequence = 1;

    SOCKET listener = INVALID_SOCKET;
    bool winsock_ready = false;
    std::vector<Client> clients;
    int wanted_port = 0;
    bool listening = false;
    int port = 0;
    std::string address;

    ~Impl() { stop_thread(); }

    void set_non_blocking(SOCKET socket);
    void stop_thread();
    PortQueue readings_of(const PendingRequest &item) const;
    PortQueue wire_readings() const;
    PortQueue killed_wait_readings(const PendingRequest &queued) const;
    void finish(const PendingRequest &item, const PortOutcome &outcome, long long duration_ms);
    void answer_wire_refusals();
    void answer_one_request();
    void drain_once();
    std::string cannot_listen_message(int port_number, const std::string &why) const;
    void publish_startup_failure(const std::string &message);
    bool open_listener();
    void close_all();
    void wire_loop();
    void wire_tick();
    void accept_new();
    void read_clients();
    void read_client(Client &client);
    void drain_client(Client &client);
    void hand_requests_over();
    void notice_abandoned_requests();
    void mark_abandoned(unsigned long long sequence);
    void timeout_clients();
    void collect_answers();
    bool take_injected_send(int *result);
    void write_clients();
    void apply_send_timeout();
    void reap_dead();
    bool nothing_is_going_out() const;
    void mark_the_quit_answer_as_out(unsigned long long sequence);
    void deliver_on_wire(unsigned long long sequence, const std::string &body);
    PortOutcome do_status(const PendingRequest &item);
    ClearedWork clear_the_running_one_and_the_queue(const std::string &why, ScriptKiller killer, ControlFacts *facts);
    PortOutcome do_quit(const PendingRequest &item, ControlFacts *facts);
    PortOutcome do_kill(const PendingRequest &item, ControlFacts *facts);
    void answer_control_request(const std::string &text, const PendingRequest &item);
    void hand_a_new_request_over(const std::string &text, bool overflow, const PendingRequest &item);
    void answer_a_new_request_error(unsigned long long sequence, const std::string &message);
    void answer_a_kill(const PendingRequest &item);
    void run_the_code_request(const PendingRequest &item);
    void finish_a_code_request(const PendingRequest &item, const std::string &body);
    PortOutcome run_request(const std::string &text);
    bool context_of(const JsonValue &root, std::string *context, std::string *problem);
    PortOutcome run_operator(const JsonValue &root);
    PortOutcome run_script(const JsonValue &root);
};

}

#endif
