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

constexpr int kShutdownFlushTicks = 20;

void ControlPort::Impl::set_non_blocking(SOCKET socket)
    {
        u_long mode = 1;
        ::ioctlsocket(socket, FIONBIO, &mode);
    }

void ControlPort::Impl::stop_thread()
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (!thread.joinable()) {
                listening = false;
                return;
            }
            stop_requested = true;
        }
        wakeup.notify_all();
        thread.join();
        std::lock_guard<std::mutex> lock(mutex);
        listening = false;
    }

std::string ControlPort::Impl::cannot_listen_message(int port_number, const std::string& why) const
    {
        return "[FAIL] the control port cannot listen on " +
               std::string(control_port_loopback_address()) + ":" + std::to_string(port_number) + ": " +
               why + "; nothing was done (the window did not start)";
    }

void ControlPort::Impl::publish_startup_failure(const std::string& message)
    {
        std::lock_guard<std::mutex> lock(mutex);
        startup_problem = message;
        startup_ready = true;
    }

bool ControlPort::Impl::open_listener()
    {
        WSADATA startup;
        if (WSAStartup(MAKEWORD(2, 2), &startup) != 0) {
            publish_startup_failure(cannot_listen_message(wanted_port, "the socket library did not start "
                                                                       "(WSAStartup failed)"));
            return false;
        }
        winsock_ready = true;
        const SOCKET opened = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        if (opened == INVALID_SOCKET) {
            publish_startup_failure(cannot_listen_message(wanted_port, "the socket could not be created"));
            return false;
        }
        set_non_blocking(opened);
        sockaddr_in local;
        std::memset(&local, 0, sizeof(local));
        local.sin_family = AF_INET;
        local.sin_port = htons(static_cast<unsigned short>(wanted_port));
        local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (::bind(opened, reinterpret_cast<sockaddr*>(&local), sizeof(local)) != 0 ||
            ::listen(opened, SOMAXCONN) != 0) {
            const int failure = WSAGetLastError();
            ::closesocket(opened);
            const std::string why =
                failure == WSAEADDRINUSE
                    ? std::string("that port number is already in use")
                    : ("the socket refused to listen (Win32 error " + std::to_string(failure) + ")");
            publish_startup_failure(cannot_listen_message(wanted_port, why));
            return false;
        }
        sockaddr_in bound;
        std::memset(&bound, 0, sizeof(bound));
        int bound_size = sizeof(bound);
        ::getsockname(opened, reinterpret_cast<sockaddr*>(&bound), &bound_size);
        listener = opened;
        std::lock_guard<std::mutex> lock(mutex);
        port = ntohs(bound.sin_port);
        address = control_port_loopback_address();
        return true;
    }

void ControlPort::Impl::close_all()
    {
        if (listener != INVALID_SOCKET) {
            ::closesocket(listener);
            listener = INVALID_SOCKET;
        }
        for (Client& client : clients) {
            if (client.socket != INVALID_SOCKET) ::closesocket(client.socket);
        }
        clients.clear();
        if (winsock_ready) {
            WSACleanup();
            winsock_ready = false;
        }
        std::lock_guard<std::mutex> lock(mutex);
        listening = false;
    }

void ControlPort::Impl::wire_loop()
    {
        const bool opened = open_listener();
        {
            std::lock_guard<std::mutex> lock(mutex);
            startup_ready = true;
        }
        started_cv.notify_all();
        while (opened) {
            wire_tick();
            std::unique_lock<std::mutex> lock(mutex);
            if (stop_requested) break;
            wakeup.wait_for(lock, std::chrono::milliseconds(control_port_poll_interval_ms()));
            if (stop_requested) break;
        }
        for (int flush = 0; opened && flush < kShutdownFlushTicks; ++flush) {
            if (nothing_is_going_out()) break;
            wire_tick();
            if (nothing_is_going_out()) break;
            std::unique_lock<std::mutex> lock(mutex);
            wakeup.wait_for(lock, std::chrono::milliseconds(control_port_poll_interval_ms()));
        }
        close_all();
    }

bool ControlPort::Impl::nothing_is_going_out() const
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (!finished.empty()) return false;
        for (const Client& client : clients) {
            if (!client.dead && client.answered && client.sent < client.outgoing.size()) return false;
        }
        return true;
    }

void ControlPort::Impl::wire_tick()
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.polls_wire;
        }
        accept_new();
        read_clients();
        hand_requests_over();
        notice_abandoned_requests();
        timeout_clients();
        collect_answers();
        write_clients();
        apply_send_timeout();
        reap_dead();
    }

void ControlPort::Impl::accept_new()
    {
        for (;;) {
            sockaddr_in peer;
            int peer_size = sizeof(peer);
            const SOCKET accepted = ::accept(listener, reinterpret_cast<sockaddr*>(&peer), &peer_size);
            if (accepted == INVALID_SOCKET) return;
            set_non_blocking(accepted);
            Client client;
            client.socket = accepted;
            client.sequence = next_sequence++;
            client.peer = peer_name(peer);
            client.last_progress_ms = now_ms();
            const bool too_many = clients.size() >= control_port_max_clients();
            clients.push_back(client);
            if (too_many) {
                clients.back().ready = true;
                clients.back().answer_pending = true;
                clients.back().refused_unfinished = true;
            }
            PendingRequest item;
            item.sequence = client.sequence;
            item.read_ms = now_ms();
            item.modal_when_read = modal.load();
            if (too_many) {
                item.refusal = "control_port: refusing: " + std::to_string(control_port_max_clients()) +
                               " connections are already open on this port; this one was not run; "
                               "nothing was done";
            }
            std::lock_guard<std::mutex> lock(mutex);
            item.read_polls = counters.polls_wire;
            ++counters.accepted;
            if (too_many) {
                ++counters.dropped;
                refusals.push_back(item);
            }
        }
    }

void ControlPort::Impl::read_clients()
    {
        for (Client& client : clients) {
            if (client.dead) continue;
            if (client.draining) {
                drain_client(client);
                continue;
            }
            if (client.ready || client.answer_pending) continue;
            read_client(client);
        }
    }

void ControlPort::Impl::read_client(Client& client)
    {
        char buffer[16384];
        for (;;) {
            const int got = ::recv(client.socket, buffer, sizeof(buffer), 0);
            if (got > 0) {
                client.last_progress_ms = now_ms();
                if (client.overflow) {
                    if (memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr) client.ready = true;
                    continue;
                }
                if (client.incoming.size() + static_cast<std::size_t>(got) > control_port_max_request_bytes()) {
                    client.overflow = true;
                    client.incoming.clear();
                    continue;
                }
                client.incoming.append(buffer, static_cast<std::size_t>(got));
                continue;
            }
            if (got == 0) {
                client.saw_eof = true;
                break;
            }
            const int failure = WSAGetLastError();
            if (failure == WSAEWOULDBLOCK) break;
            client.dead = true;
            break;
        }
        if (client.ready) {
            if (client.ready_ms == 0) client.ready_ms = now_ms();
            return;
        }
        if (client.overflow) {
            if (client.saw_eof) {
                client.ready = true;
                client.ready_ms = now_ms();
            }
            return;
        }
        const std::size_t nul = client.incoming.find('\0');
        if (nul != std::string::npos) {
            client.request = client.incoming.substr(0, nul);
            client.incoming.erase(0, nul + 1);
            client.ready = true;
            client.ready_ms = now_ms();
            return;
        }
        if (client.saw_eof && !client.incoming.empty()) {
            client.request = client.incoming;
            client.incoming.clear();
            client.ready = true;
            client.ready_ms = now_ms();
        }
    }

        // 超限分支半关发送侧而不是 RST：RST 会把刚写出去的那句拒绝冲掉。

void ControlPort::Impl::drain_client(Client& client)
    {
        char buffer[16384];
        for (;;) {
            const int got = ::recv(client.socket, buffer, sizeof(buffer), 0);
            if (got > 0) {
                client.last_progress_ms = now_ms();
                if (memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr) {
                    client.dead = true;
                    return;
                }
                continue;
            }
            if (got == 0) {
                client.dead = true;
                return;
            }
            if (WSAGetLastError() == WSAEWOULDBLOCK) return;
            client.dead = true;
            return;
        }
    }

void ControlPort::Impl::hand_requests_over()
    {
        for (Client& client : clients) {
            if (client.dead || !client.ready || client.answer_pending) continue;
            const std::string text = client.request;
            const RequestName name = name_of(text);
            std::string control_op;
            const bool control = !client.overflow && is_control_request(name, &control_op);
            PendingRequest item;
            item.sequence = client.sequence;
            item.peer = client.peer;
            item.read_ms = client.ready_ms;
            item.modal_when_read = modal.load();
            item.op = control ? control_op : name.op;
            item.summary = name.summary;
            {
                std::lock_guard<std::mutex> lock(mutex);
                item.read_polls = counters.polls_wire;
                ++counters.received;
                if (client.overflow) {
                    item.refusal = "control_port: refusing: the request is larger than " +
                                   control_port_limits_text() +
                                   "; it was not run and nothing was done";
                    ++counters.dropped;
                    refusals.push_back(item);
                } else if (!control) {
                    item.text = text;
                    ++counters.queued;
                    queue.push_back(item);
                }
            }
            client.request.clear();
            client.answer_pending = true;
            if (control) answer_control_request(text, item);
        }
    }

void ControlPort::Impl::notice_abandoned_requests()
    {
        for (Client& client : clients) {
            if (client.dead || client.draining || client.abandoned) continue;
            if (!client.answer_pending || client.answered) continue;
            char peeked = 0;
            if (::recv(client.socket, &peeked, 1, MSG_PEEK) != 0) continue;
            client.abandoned = true;
            mark_abandoned(client.sequence);
        }
    }

void ControlPort::Impl::mark_abandoned(unsigned long long sequence)
    {
        std::lock_guard<std::mutex> lock(mutex);
        bool counted = false;
        if (running.active && running.sequence == sequence && !running.abandoned) {
            running.abandoned = true;
            counted = true;
        }
        for (PendingRequest& waiting : queue) {
            if (waiting.sequence != sequence || waiting.abandoned) continue;
            waiting.abandoned = true;
            counted = true;
        }
        if (counted) ++counters.abandoned;
    }

void ControlPort::Impl::timeout_clients()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            if (client.dead) continue;
            if (client.draining) {
                if (clock - client.last_progress_ms <= control_port_client_timeout_ms()) continue;
                client.dead = true;
                continue;
            }
            if (client.ready || client.answer_pending) continue;
            if (clock - client.last_progress_ms <= control_port_client_timeout_ms()) continue;
            PendingRequest item;
            item.sequence = client.sequence;
            item.read_ms = clock;
            item.modal_when_read = modal.load();
            item.refusal =
                "control_port: refusing: the client had not delivered a whole request within " +
                std::to_string(control_port_client_timeout_ms()) + " ms (" + control_port_limits_text() +
                "); that limit is about delivering the request, not about how long the answer may "
                "run; the connection was dropped and nothing was done";
            {
                std::lock_guard<std::mutex> lock(mutex);
                item.read_polls = counters.polls_wire;
                ++counters.dropped;
                refusals.push_back(item);
            }
            client.answer_pending = true;
            client.refused_unfinished = true;
        }
    }

void ControlPort::Impl::collect_answers()
    {
        std::deque<FinishedAnswer> taken;
        {
            std::lock_guard<std::mutex> lock(mutex);
            taken.swap(finished);
        }
        for (const FinishedAnswer& answer : taken) {
            Client* client = nullptr;
            for (Client& candidate : clients) {
                if (!candidate.dead && candidate.sequence == answer.sequence) {
                    client = &candidate;
                    break;
                }
            }
            if (client == nullptr) {
                std::lock_guard<std::mutex> lock(mutex);
                ++counters.undelivered;
                continue;
            }
            client->outgoing = answer.body;
            client->sent = 0;
            client->queued_ms = now_ms();
            client->answered = true;
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.delivered;
        }
    }

bool ControlPort::Impl::take_injected_send(int* result)
    {
        if (send_faults.empty()) return false;
        const SendFault fault = send_faults.front();
        send_faults.erase(send_faults.begin());
        if (fault == SendFault::Zero) {
            *result = 0;
            return true;
        }
        ::WSASetLastError(WSAENOBUFS);
        *result = -1;
        return true;
    }

void ControlPort::Impl::write_clients()
    {
        for (Client& client : clients) {
            if (client.dead || !client.answered) continue;
            while (client.sent < client.outgoing.size()) {
                const std::size_t left = client.outgoing.size() - client.sent;
                const int chunk = static_cast<int>(left > 0x4000 ? 0x4000 : left);
                int sent = 0;
                if (!take_injected_send(&sent)) {
                    sent = ::send(client.socket, client.outgoing.data() + client.sent, chunk, 0);
                }
                if (sent > 0) {
                    client.sent += static_cast<std::size_t>(sent);
                    continue;
                }
                if (sent < 0) {
                    const int failure = WSAGetLastError();
                    if (failure == WSAEWOULDBLOCK) break;
                    {
                        std::lock_guard<std::mutex> lock(mutex);
                        ++counters.dropped;
                        ++counters.send_errors;
                    }
                    std::fprintf(stderr,
                                 "[WARN] control_port: a response could not be written (%lld of %lld bytes "
                                 "were on the wire, Win32 error %d); the connection was dropped\n",
                                 static_cast<long long>(client.sent),
                                 static_cast<long long>(client.outgoing.size()), failure);
                    std::fflush(stderr);
                    client.dead = true;
                    break;
                }
                {
                    std::lock_guard<std::mutex> lock(mutex);
                    ++counters.dropped;
                    ++counters.send_zero;
                }
                std::fprintf(stderr,
                             "[WARN] control_port: a response stopped at a zero-byte send (%lld of %lld "
                             "bytes were on the wire); the connection was dropped\n",
                             static_cast<long long>(client.sent),
                             static_cast<long long>(client.outgoing.size()));
                std::fflush(stderr);
                client.dead = true;
                break;
            }
            if (!client.dead && !client.draining && !client.outgoing.empty() &&
                client.sent >= client.outgoing.size()) {
                mark_the_quit_answer_as_out(client.sequence);
                if (client.refused_unfinished) {
                    if (::shutdown(client.socket, SD_SEND) != 0) {
                        client.dead = true;
                    } else {
                        client.draining = true;
                        client.last_progress_ms = now_ms();
                    }
                } else {
                    client.dead = true;
                }
            }
        }
    }

void ControlPort::Impl::apply_send_timeout()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            if (client.dead || client.draining || !client.answered) continue;
            if (clock - client.queued_ms <= control_port_send_timeout_ms()) continue;
            {
                std::lock_guard<std::mutex> lock(mutex);
                ++counters.dropped;
            }
            std::fprintf(stderr,
                         "[WARN] control_port: a response was still unsent %lld ms after it was "
                         "queued (%s); the connection was dropped\n",
                         static_cast<long long>(clock - client.queued_ms),
                         control_port_limits_text().c_str());
            std::fflush(stderr);
            client.dead = true;
        }
    }

void ControlPort::Impl::reap_dead()
    {
        for (std::size_t i = 0; i < clients.size();) {
            if (clients[i].dead) {
                if (clients[i].socket != INVALID_SOCKET) ::closesocket(clients[i].socket);
                clients.erase(clients.begin() + static_cast<std::ptrdiff_t>(i));
                continue;
            }
            ++i;
        }
    }
void ControlPort::Impl::mark_the_quit_answer_as_out(unsigned long long sequence)
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (quit_sequence == 0 || quit_sequence != sequence) return;
        quit_answered = true;
        quit_cv.notify_all();
    }

void ControlPort::Impl::deliver_on_wire(unsigned long long sequence, const std::string& body)
    {
        Client* client = nullptr;
        for (Client& candidate : clients) {
            if (!candidate.dead && candidate.sequence == sequence) {
                client = &candidate;
                break;
            }
        }
        if (client == nullptr) {
            {
                std::lock_guard<std::mutex> lock(mutex);
                ++counters.undelivered;
            }
            mark_the_quit_answer_as_out(sequence);
            return;
        }
        client->outgoing = body;
        client->sent = 0;
        client->queued_ms = now_ms();
        client->answered = true;
        std::lock_guard<std::mutex> lock(mutex);
        ++counters.delivered;
    }

}
