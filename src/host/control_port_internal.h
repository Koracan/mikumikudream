#ifndef MMDM_CONTROL_CONTROL_PORT_INTERNAL_H
#define MMDM_CONTROL_CONTROL_PORT_INTERNAL_H

#include "host/control_port.h"

#include "host/control_port_declaration.h"
#include "host/python_script.h"
#include "core/json_writer.h"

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
#include <arpa/inet.h>
#include <cerrno>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

//  The port is written in winsock's names; the wire on POSIX is socket()'s own, and these are what those names mean
//  here.
using SOCKET = int;
constexpr SOCKET INVALID_SOCKET = -1;
constexpr int SD_SEND = SHUT_WR;
constexpr int WSAEADDRINUSE = EADDRINUSE;
constexpr int WSAEWOULDBLOCK = EWOULDBLOCK;
constexpr int WSAENOBUFS = ENOBUFS;

inline int closesocket(SOCKET socket) { return ::close(socket); }
inline int WSAGetLastError() { return errno; }
inline void WSASetLastError(int error) { errno = error; }
#endif

//  MSG_NOSIGNAL puts a dead peer into send()'s result, the way winsock already does, instead of raising SIGPIPE.
#ifdef _WIN32
constexpr int kSendFlags = 0;
constexpr const char *kSocketErrorName = "Win32 error";
#else
constexpr int kSendFlags = MSG_NOSIGNAL;
constexpr const char *kSocketErrorName = "errno";
#endif

namespace mmdm {

namespace control_port_detail {

struct ScriptAnswer {
    bool ok = true;
    std::string result_json = "{}";
    std::string standard_output;
    std::string standard_error;
    std::string message;
};

struct RunningRequest {
    bool active = false;
    unsigned long long sequence = 0;
    std::string summary;
    std::string peer;
    long long started_ms = 0;
};

enum class ScriptKiller { Nobody, Kill };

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
    std::string summary;
    long long read_ms = 0;
};

struct FinishedAnswer {
    unsigned long long sequence = 0;
    std::string body;
};

ScriptAnswer script_answer_of(const mmdm::ScriptReport &report);
std::string script_answer_json(const ScriptAnswer &answer);
std::string interrupted_line(ScriptKiller killer);
std::string dropped_from_queue_line(ScriptKiller killer);
bool a_new_shape_request_in_a_head(const std::string &head);
long long now_ms();
std::string peer_name(const sockaddr_in &peer);
std::string trim(const std::string &text);
std::string first_line_of(const std::string &text, std::size_t limit);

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
    host::HostView *window = nullptr;
    PortErrands *errands = nullptr;
    std::unique_ptr<mmdm::ScriptInterpreter> code_interpreter;
    bool busy = false;
    std::atomic<bool> script_running{false};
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
    std::deque<FinishedAnswer> finished;
    RunningRequest running;
    //  A kill's cancel is owed to the host's own turn: the wire thread writes this flag, drain_once takes it.
    bool a_cancel_is_owed = false;
    ScriptKiller killed_by = ScriptKiller::Nobody;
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
    void finish_a_code_request(const PendingRequest &item, const std::string &body);
    void run_code_request(const PendingRequest &item);
    void answer_a_new_request_error(unsigned long long sequence, const std::string &message);
    void answer_a_kill(const PendingRequest &item);
    void hand_a_new_request_over(const std::string &text, bool overflow, const PendingRequest &item);
    ClearedWork clear_running_one_and_queue(ScriptKiller killer);
    void cancel_once();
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
    void timeout_clients();
    void collect_answers();
    bool take_injected_send(int *result);
    void write_clients();
    void apply_send_timeout();
    void reap_dead();
    bool nothing_is_going_out() const;
    void deliver_on_wire(unsigned long long sequence, const std::string &body);
};

}

#endif
