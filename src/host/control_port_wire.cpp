#include "host/control_port.h"

#include "host/control_port_declaration.h"
#include "io/text_builder.h"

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

#include "host/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

constexpr int kShutdownFlushTicks = 20;

//  超过限额的请求留不下全文，只留开头：形状按这一段读得到的顶层键名认。

constexpr std::size_t kOverflowHeadBytes = 4096;

void ControlPort::Impl::set_non_blocking(SOCKET socket) {
#ifdef _WIN32
    u_long mode = 1;
    ::ioctlsocket(socket, FIONBIO, &mode);
#else
    const int flags = ::fcntl(socket, F_GETFL, 0);
    if (flags != -1)
        ::fcntl(socket, F_SETFL, flags | O_NONBLOCK);
#endif
}

void ControlPort::Impl::stop_thread() {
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

std::string ControlPort::Impl::cannot_listen_message(int port_number, const std::string &why) const {
    return io::TextBuilder()
        .literal("[FAIL] the control port cannot listen on ")
        .literal(control_port_loopback_address())
        .literal(":")
        .integer(port_number)
        .literal(": ")
        .literal(why)
        .literal("; nothing was done (the window did not start)")
        .take();
}

void ControlPort::Impl::publish_startup_failure(const std::string &message) {
    std::lock_guard<std::mutex> lock(mutex);
    startup_problem = message;
    startup_ready = true;
}

bool ControlPort::Impl::open_listener() {
#ifdef _WIN32
    WSADATA startup;
    if (WSAStartup(MAKEWORD(2, 2), &startup) != 0) {
        publish_startup_failure(cannot_listen_message(wanted_port, "the socket library did not start "
                                                                   "(WSAStartup failed)"));
        return false;
    }
    winsock_ready = true;
#endif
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
    if (::bind(opened, reinterpret_cast<sockaddr *>(&local), sizeof(local)) != 0 || ::listen(opened, SOMAXCONN) != 0) {
        const int failure = WSAGetLastError();
        ::closesocket(opened);
        const std::string why = failure == WSAEADDRINUSE ? std::string("that port number is already in use")
                                                         : io::TextBuilder()
                                                               .literal("the socket refused to listen (")
                                                               .literal(kSocketErrorName)
                                                               .literal(" ")
                                                               .integer(failure)
                                                               .literal(")")
                                                               .take();
        publish_startup_failure(cannot_listen_message(wanted_port, why));
        return false;
    }
    sockaddr_in bound;
    std::memset(&bound, 0, sizeof(bound));
#ifdef _WIN32
    int bound_size = sizeof(bound);
#else
    socklen_t bound_size = sizeof(bound);
#endif
    ::getsockname(opened, reinterpret_cast<sockaddr *>(&bound), &bound_size);
    listener = opened;
    std::lock_guard<std::mutex> lock(mutex);
    port = ntohs(bound.sin_port);
    address = control_port_loopback_address();
    return true;
}

void ControlPort::Impl::close_all() {
    if (listener != INVALID_SOCKET) {
        ::closesocket(listener);
        listener = INVALID_SOCKET;
    }
    for (Client &client : clients) {
        if (client.socket != INVALID_SOCKET)
            ::closesocket(client.socket);
    }
    clients.clear();
#ifdef _WIN32
    if (winsock_ready) {
        WSACleanup();
        winsock_ready = false;
    }
#endif
    std::lock_guard<std::mutex> lock(mutex);
    listening = false;
}

void ControlPort::Impl::wire_loop() {
    const bool opened = open_listener();
    {
        std::lock_guard<std::mutex> lock(mutex);
        startup_ready = true;
    }
    started_cv.notify_all();
    while (opened) {
        wire_tick();
        std::unique_lock<std::mutex> lock(mutex);
        if (stop_requested)
            break;
        wakeup.wait_for(lock, std::chrono::milliseconds(control_port_poll_interval_ms()));
        if (stop_requested)
            break;
    }
    for (int flush = 0; opened && flush < kShutdownFlushTicks; ++flush) {
        if (nothing_is_going_out())
            break;
        wire_tick();
        if (nothing_is_going_out())
            break;
        std::unique_lock<std::mutex> lock(mutex);
        wakeup.wait_for(lock, std::chrono::milliseconds(control_port_poll_interval_ms()));
    }
    close_all();
}

bool ControlPort::Impl::nothing_is_going_out() const {
    std::lock_guard<std::mutex> lock(mutex);
    if (!finished.empty())
        return false;
    for (const Client &client : clients) {
        if (!client.dead && client.answered && client.sent < client.outgoing.size())
            return false;
    }
    return true;
}

void ControlPort::Impl::wire_tick() {
    accept_new();
    read_clients();
    hand_requests_over();
    timeout_clients();
    collect_answers();
    write_clients();
    apply_send_timeout();
    reap_dead();
}

void ControlPort::Impl::accept_new() {
    for (;;) {
        sockaddr_in peer;
#ifdef _WIN32
        int peer_size = sizeof(peer);
#else
        socklen_t peer_size = sizeof(peer);
#endif
        const SOCKET accepted = ::accept(listener, reinterpret_cast<sockaddr *>(&peer), &peer_size);
        if (accepted == INVALID_SOCKET)
            return;
        set_non_blocking(accepted);
        Client client;
        client.socket = accepted;
        client.sequence = next_sequence++;
        client.peer = peer_name(peer);
        client.last_progress_ms = now_ms();
        const bool too_many = clients.size() >= control_port_max_clients();
        clients.push_back(client);
        if (!too_many)
            continue;
        clients.back().ready = true;
        clients.back().answer_pending = true;
        clients.back().refused_unfinished = true;
        answer_a_new_request_error(
            client.sequence,
            io::TextBuilder()
                .literal("control_port: refusing: ")
                .integer(static_cast<long long>(control_port_max_clients()))
                .literal(" connections are already open on this port; this one was not run; nothing was done")
                .take());
    }
}

void ControlPort::Impl::read_clients() {
    for (Client &client : clients) {
        if (client.dead)
            continue;
        if (client.draining) {
            drain_client(client);
            continue;
        }
        if (client.ready || client.answer_pending)
            continue;
        read_client(client);
    }
}

void ControlPort::Impl::read_client(Client &client) {
    char buffer[16384];
    for (;;) {
        const int got = static_cast<int>(::recv(client.socket, buffer, sizeof(buffer), 0));
        if (got > 0) {
            client.last_progress_ms = now_ms();
            if (client.overflow) {
                if (memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr)
                    client.ready = true;
                continue;
            }
            if (client.incoming.size() + static_cast<std::size_t>(got) > control_port_max_request_bytes()) {
                client.overflow = true;
                if (client.head.size() < kOverflowHeadBytes) {
                    const std::size_t room = kOverflowHeadBytes - client.head.size();
                    client.head += client.incoming.substr(0, room);
                    const std::size_t left = kOverflowHeadBytes - client.head.size();
                    const std::size_t take =
                        left < static_cast<std::size_t>(got) ? left : static_cast<std::size_t>(got);
                    if (take > 0)
                        client.head.append(buffer, take);
                }
                client.incoming.clear();
                //  超限的请求当场认下来：它已经跑不成，而客户端手里那一段只能等答案出去之后再丢。
                if (a_new_shape_request_in_a_head(client.head))
                    client.ready = true;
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
        if (failure == WSAEWOULDBLOCK)
            break;
        client.dead = true;
        break;
    }
    if (client.ready) {
        if (client.ready_ms == 0)
            client.ready_ms = now_ms();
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

void ControlPort::Impl::drain_client(Client &client) {
    char buffer[16384];
    for (;;) {
        const int got = static_cast<int>(::recv(client.socket, buffer, sizeof(buffer), 0));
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
        if (WSAGetLastError() == WSAEWOULDBLOCK)
            return;
        client.dead = true;
        return;
    }
}

void ControlPort::Impl::hand_requests_over() {
    for (Client &client : clients) {
        if (client.dead || !client.ready || client.answer_pending)
            continue;
        const std::string text = client.request;
        PendingRequest item;
        item.sequence = client.sequence;
        item.peer = client.peer;
        item.read_ms = client.ready_ms;
        client.request.clear();
        client.head.clear();
        client.answer_pending = true;
        client.refused_unfinished = client.overflow;
        hand_a_new_request_over(text, client.overflow, item);
    }
}

void ControlPort::Impl::timeout_clients() {
    const long long clock = now_ms();
    for (Client &client : clients) {
        if (client.dead)
            continue;
        if (client.draining) {
            if (clock - client.last_progress_ms <= control_port_client_timeout_ms())
                continue;
            client.dead = true;
            continue;
        }
        if (client.ready || client.answer_pending)
            continue;
        if (clock - client.last_progress_ms <= control_port_client_timeout_ms())
            continue;
        client.answer_pending = true;
        client.refused_unfinished = true;
        io::TextBuilder refusal;
        refusal.literal("control_port: refusing: the client had not delivered a whole request within ")
            .integer(control_port_client_timeout_ms())
            .literal(" ms (");
        write_control_port_limits_text(refusal);
        refusal.literal("); that limit is about delivering the request, not about how long the answer may run; the "
                        "connection was dropped and nothing was done");
        answer_a_new_request_error(client.sequence, refusal.take());
    }
}

void ControlPort::Impl::collect_answers() {
    std::deque<FinishedAnswer> taken;
    {
        std::lock_guard<std::mutex> lock(mutex);
        taken.swap(finished);
    }
    for (const FinishedAnswer &answer : taken) {
        Client *client = nullptr;
        for (Client &candidate : clients) {
            if (!candidate.dead && candidate.sequence == answer.sequence) {
                client = &candidate;
                break;
            }
        }
        if (client == nullptr)
            continue;
        client->outgoing = answer.body;
        client->sent = 0;
        client->queued_ms = now_ms();
        client->answered = true;
    }
}

bool ControlPort::Impl::take_injected_send(int *result) {
    if (send_faults.empty())
        return false;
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

void ControlPort::Impl::write_clients() {
    for (Client &client : clients) {
        if (client.dead || !client.answered)
            continue;
        while (client.sent < client.outgoing.size()) {
            const std::size_t left = client.outgoing.size() - client.sent;
            const int chunk = static_cast<int>(left > 0x4000 ? 0x4000 : left);
            int sent = 0;
            if (!take_injected_send(&sent)) {
                sent = static_cast<int>(::send(client.socket, client.outgoing.data() + client.sent, chunk, kSendFlags));
            }
            if (sent > 0) {
                client.sent += static_cast<std::size_t>(sent);
                continue;
            }
            if (sent < 0) {
                const int failure = WSAGetLastError();
                if (failure == WSAEWOULDBLOCK)
                    break;
                std::fprintf(stderr,
                             "[WARN] control_port: a response could not be written (%lld of %lld bytes "
                             "were on the wire, %s %d); the connection was dropped\n",
                             static_cast<long long>(client.sent), static_cast<long long>(client.outgoing.size()),
                             kSocketErrorName, failure);
                std::fflush(stderr);
                client.dead = true;
                break;
            }
            std::fprintf(stderr,
                         "[WARN] control_port: a response stopped at a zero-byte send (%lld of %lld "
                         "bytes were on the wire); the connection was dropped\n",
                         static_cast<long long>(client.sent), static_cast<long long>(client.outgoing.size()));
            std::fflush(stderr);
            client.dead = true;
            break;
        }
        if (!client.dead && !client.draining && !client.outgoing.empty() && client.sent >= client.outgoing.size()) {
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

void ControlPort::Impl::apply_send_timeout() {
    const long long clock = now_ms();
    for (Client &client : clients) {
        if (client.dead || client.draining || !client.answered)
            continue;
        if (clock - client.queued_ms <= control_port_send_timeout_ms())
            continue;
        std::fprintf(stderr,
                     "[WARN] control_port: a response was still unsent %lld ms after it was "
                     "queued (%s); the connection was dropped\n",
                     static_cast<long long>(clock - client.queued_ms), control_port_limits_text().c_str());
        std::fflush(stderr);
        client.dead = true;
    }
}

void ControlPort::Impl::reap_dead() {
    for (std::size_t i = 0; i < clients.size();) {
        if (clients[i].dead) {
            if (clients[i].socket != INVALID_SOCKET)
                ::closesocket(clients[i].socket);
            clients.erase(clients.begin() + static_cast<std::ptrdiff_t>(i));
            continue;
        }
        ++i;
    }
}

void ControlPort::Impl::deliver_on_wire(unsigned long long sequence, const std::string &body) {
    Client *client = nullptr;
    for (Client &candidate : clients) {
        if (!candidate.dead && candidate.sequence == sequence) {
            client = &candidate;
            break;
        }
    }
    if (client == nullptr)
        return;
    client->outgoing = body;
    client->sent = 0;
    client->queued_ms = now_ms();
    client->answered = true;
}

}
