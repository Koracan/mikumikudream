#include "control/control_port.h"

#include "cli/embedded_python.h"      // ScriptInterpreter / SessionAccess / set_session_access
#include "control/control_port_declaration.h"   // 协议号 / 绑定地址 / 三条限额 / 两半的逐 op 声明表
#include "session/app_session.h"      // 宿主持有的那一份活会话（借来的指针）
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "session/session_state_json.h"   // state 那一块**唯一**那份共享渲染（没有视图的宿主读它）
#include "session/timeline.h"         // TimelineSession：改编辑数据那条路要它那个撤销栈
#include "session/undo.h"             // EditGesture：改编辑数据的算子在**一个事务**里跑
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


// 端口线程那一侧：监听、accept、收、队列、写，以及收摊与超时。
// 这一层只碰 socket / 连接表 / 共享队列 / 计数器，不碰界面层。

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

//   收摊那一刻等"手里的答案写出去"的上限（拍数；一拍 = control_port_poll_interval_ms()）。
//   它只管**已经组装好**的那几条，所以闲时一点都不花。
constexpr int kShutdownFlushTicks = 20;

void ControlPort::Impl::set_non_blocking(SOCKET socket)
    {
        u_long mode = 1;
        ::ioctlsocket(socket, FIONBIO, &mode);
    }

    // ================= 停：把端口线程收回来（幂等） =================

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
    // ================= 端口线程：线那一侧 =================
    //
    //   这个线程碰的东西只有这些：socket、连接表、共享队列、计数器、以及那个只读的模态原子标志。
    //   它**不碰**界面层与控件 —— 那些读数只能在宿主那条线程（窗口那一跑就是窗口线程）上取。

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

    //   监听是**这个线程**的事（绑定、listen、拿到真的端口号），做完才让 start() 往下走。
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
        //   只绑回环：INADDR_ANY（0.0.0.0）会让别的机器连上来，而这一族**没有鉴权**。
        local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        //   backlog 是**收连接那一侧的容量**，不是这条线的契约（三条声明限额里没有它，
        //   control_port_limit_fields() 一个字都不动）。它原来是 8，而实测一次 400 条并发连接里
        //   有三百多条拿到 WSAECONNREFUSED、64 条那一档也掉十一条 —— 那些调用方看到的是"连不上"，
        //   与"没人开着窗口"长得一模一样。这里用 SOMAXCONN（这个平台上就是内核自己的上限）：accept
        //   队列不再是我们自己钉的一个数，而端口自己那个"同时在挂 32 条"仍是唯一**有名字**的上限
        //   （超出它的那些会被具名拒绝，不是连不上）。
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
        //   收摊之前把**已经组装好、还没写完**的答案写完：宿主那条线程在"让它退"那一刻交回来的
        //   那几条（正在被中断的那条请求自己那封答案就在里面）不该跟着连接一起消失 —— 这条线的
        //   读法是"一封请求一封答案"。它**有界**：一条一直不回来的活不在这里等（它还没组装出
        //   答案），而写不出去的答案有它自己的名字（dropped / send_errors / undelivered）。
        //   闲时这一遍立刻返回（没有东西在往出走），所以正常收摊一点都没变慢。
        for (int flush = 0; opened && flush < kShutdownFlushTicks; ++flush) {
            if (nothing_is_going_out()) break;
            wire_tick();
            if (nothing_is_going_out()) break;
            std::unique_lock<std::mutex> lock(mutex);
            wakeup.wait_for(lock, std::chrono::milliseconds(control_port_poll_interval_ms()));
        }
        close_all();
    }

    //   还有没有"已经组装好、这一拍还没写完"的答案（见上面收摊那一遍）。一次发送只写它这一拍
    //   能写的部分，所以一条大答案可能要几拍才写完。
bool ControlPort::Impl::nothing_is_going_out() const
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (!finished.empty()) return false;
        for (const Client& client : clients) {
            if (!client.dead && client.answered && client.sent < client.outgoing.size()) return false;
        }
        return true;
    }

    //   一次线那一侧的轮询：accept / 收 / 交给队列 / 两条超时 / 收答案 / 写 / 收尸。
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
            if (accepted == INVALID_SOCKET) return;   // 非阻塞监听：没有新连接就走这里
            set_non_blocking(accepted);
            Client client;
            client.socket = accepted;
            client.sequence = next_sequence++;
            client.peer = peer_name(peer);
            client.last_progress_ms = now_ms();
            //   名额用完了：具名拒绝 + 关闭（失败要看得见）。它不读请求 —— 反正没人听。
            const bool too_many = clients.size() >= control_port_max_clients();
            clients.push_back(client);
            if (too_many) {
                clients.back().ready = true;
                clients.back().answer_pending = true;
                //   这条拒绝必须**送得到**。它从不读请求，所以入站一定留着没读的字节 —— 带着
                //   那些字节 close，系统会把刚写出去的拒绝换成 RST，客户端只拿到一个裸 socket 错误。
                //   走的就是 timeout_clients() 那条具名拒绝同一条收尾路（写完之后半关发送那一半，再
                //   由 drain_client() 把入站读干才关），不新开第二条路。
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
            //   已经给出具名拒绝、发送那一半也半关了的那些：在这里接着读 —— 读到的字节**丢掉**。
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
                    //   超限之后仍然把这一批读完，但只找那个 NUL：客户端要能把请求发完，
                    //   否则我们在它还在写的时候关连接，它读不到那句点名拒绝（只会看到 reset）。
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
            //   超限的那一条：等那个 NUL 或者对端关掉写的那一半，再给点名拒绝。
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
        //   半关也算一条请求的结尾（客户端发完就 shutdown(WRITE) 是自然的「我说完了」）。
        if (client.saw_eof && !client.incoming.empty()) {
            client.request = client.incoming;
            client.incoming.clear();
            client.ready = true;
            client.ready_ms = now_ms();
        }
    }

    //   已经写出去那句具名拒绝、发送那一半也半关（FIN）之后的收尾：把客户端**还在写**的东西读完。
    //   这一条就是那句拒绝能**送到对端**的前提 —— 带着没读完的入站字节关一个 socket，系统会把它
    //   换成 RST，刚写出去的那句拒绝被冲掉，客户端只拿到一个裸 socket 错误。理由是 read_client()
    //   超限那条分支里写着的那一句（"客户端要能把请求发完，否则我们在它还在写的时候关连接，它读不到
    //   那句点名拒绝（只会看到 reset）"），这里照同一份说法的口径。
    //   读到的字节一律**丢掉**：这条请求已经具名拒绝过，什么都不做（它**不**进队列）。
    //   什么时候算"读干了"：对端关掉写的那一半（recv 返回 0），或者它终于把整条请求发完（见到结尾
    //   那个 NUL）—— 与超限那条分支等的是同两样东西。它一直写、也不收尾，就一直留着这条连接
    //   （名额仍受 control_port_max_clients() 管）：这是"那句拒绝必须送得到"要付的价，超限那条分支
    //   今天付的是同一笔。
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
            if (WSAGetLastError() == WSAEWOULDBLOCK) return;   // 现在没得读：下一次轮询再来
            client.dead = true;
            return;
        }
    }

    //   一条完整请求从连接上搬进队列：这是**唯一**一个把请求交给窗口线程的地方。
    //   控制类请求（答案不依赖窗口线程）**不走这里**：本线程当场就把它答掉（绕过队列）。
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
            //   这一条不排队：它在**这条线程**上被答掉，所以窗口线程被卡住时照样答得出来。
            if (control) answer_control_request(text, item);
        }
    }

    //   调用方还在不在等这条答案。对"答案还没写出去"的连接做一次**非阻塞 peek**（只看不动）：
    //   读到 0 字节 = 对端关掉了写的那一半（FIN）⇒ 那条请求从此**无主**；读到字节 = 还有没读的东西
    //   （**不许消费**，那是别人发来的东西）；WSAEWOULDBLOCK = 现在没得读。别的错误也不在这条路上
    //   判：不在这里新造死法 —— 发送那一侧失败有它自己的名字。
void ControlPort::Impl::notice_abandoned_requests()
    {
        for (Client& client : clients) {
            if (client.dead || client.draining || client.abandoned) continue;
            //   答案已经写出去的那些：没人在等这件事不再有意义（也不该再动那一格计数）。
            if (!client.answer_pending || client.answered) continue;
            char peeked = 0;
            if (::recv(client.socket, &peeked, 1, MSG_PEEK) != 0) continue;
            //   只有"读得到 0 字节"这一种是 FIN。看一眼就够，所以这一格只置一次；这条连接怎么收尾
            //   一个字都不改（答案照旧写出去，对端可能只是半关、还在读）。
            client.abandoned = true;
            mark_abandoned(client.sequence);
        }
    }

    //   这条序号上的请求（在跑的 / 还排着的）被标成无主：同一个调用方只数一次（累计那一格）。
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
            //   已经把那句拒绝送出去、发送那一半也半关了的那些（draining）：那句拒绝不重复，但
            //   **无进展**那道时钟照样管它们 —— 收到拒绝之后既不接着写、也不收尾的客户端不能永远
            //   占着一个连接位。它还在写就是有进展（drain_client() 每收到一段字节都把那一格推到当下），
            //   所以"还在把整条请求送完"的客户端照旧留着；停下来了就按**同一个数**收掉，名额还回去。
            if (client.draining) {
                if (clock - client.last_progress_ms <= control_port_client_timeout_ms()) continue;
                client.dead = true;
                continue;
            }
            if (client.ready || client.answer_pending) continue;
            if (clock - client.last_progress_ms <= control_port_client_timeout_ms()) continue;
            //   客户端连上了却没把一条请求发完：具名拒绝 + 关闭（不静默挂着）—— 收尾那一步走
            //   "半关 + 把入站读干再关"，见 write_clients() 与 drain_client()。
            //   这句话要说清**这条限额管的是什么**：管的是"把整条请求送达"，不是"答案最多跑多久"
            //   —— 一条长活在这条限额下照样跑得完（它自己的限额是 send_timeout_ms，报在同一句里）。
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
            //   这一条拒绝不按"回完即关"关：客户端只是停了下来，随时可能接着写（见 drain_client()）。
            client.refused_unfinished = true;
        }
    }

    //   把窗口线程组装好的答案按序号交回它的连接。连接已经不在了（客户端超时那一档、对端关掉、
    //   发送超时把连接收了）就记一次 undelivered —— 看一眼计数就知道有没有答案写到了空处。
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

    //   这一次 send 要不要换成一次"失败的发送"。注入只放一枪：放过的档位立刻从队头走人，
    //   于是"第一次能放的那一次"之后这台窗口照旧正常服务（判据把随后那条正常请求当反证）。
    //   返回 true = 这一次是注入的，*result 就是那一次 send 的结果：0 = 零字节那一档；-1 = 错误
    //   那一档（last error 被设成注入的那个码，下面那条路照原样读它，读到的就是那行字里的数）。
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
        //   部分发送**排队**，下一次轮询续写。非阻塞 socket 上用阻塞式 sendall 会在这里抛
        //   WSAEWOULDBLOCK 或者干脆把线程挂住 —— 两种都留下半截响应。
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
                    if (failure == WSAEWOULDBLOCK) break;   // 下一次轮询续写
                    //   这条路上今天没有任何一处告诉你发生过 —— 对端手里是**半截响应**，
                    //   而错误码（内存压力下的 WSAENOBUFS 之类）只有这里知道。回完即关 ⇒ 那条答案
                    //   永远拼不齐，所以它算一次"写不出去"（dropped），并**另加**自己那一格。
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
                //   send() 返回 **0 字节**：不是错误，也不是"写出去了一部分" —— 它单独是一件事，
                //   所以单独一行、单独一格（与上面那条错误分开数，不许合成一句含糊的"写失败"）。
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
            //   draining 的那些**不再进这一支**：它们的响应早就写完了，再进来一次会把下面那格
            //   "无进展"的起点一直往后推，那道界就永远不响。
            if (!client.dead && !client.draining && !client.outgoing.empty() &&
                client.sent >= client.outgoing.size()) {
                //   一条具名的 quit 写到这儿就算**答完**了：宿主那条线程的退出循环等的是这一格
                //   （见 wait_for_a_named_quit —— 半截答案不算答完）。
                mark_the_quit_answer_as_out(client.sequence);
                //   回完即关，只有一档例外：那条拒绝的理由是「整条请求没送达」的时候，客户端可能
                //   还在写，而带着没读完的入站字节关 socket 会被系统换成 RST，把刚送出去的那句拒绝
                //   冲掉。于是这里先把它那一半**半关**（已经写出去的那句拒绝 + FIN 照样送到），剩下的
                //   交给 drain_client()：它把客户端还在写的读完（或者对端关掉写的那一半）才关。
                if (client.refused_unfinished) {
                    if (::shutdown(client.socket, SD_SEND) != 0) {
                        client.dead = true;
                    } else {
                        client.draining = true;
                        //   那句拒绝刚刚送出去：从现在起数"无进展"（客户端要么接着写、要么收尾），
                        //   见 timeout_clients() 里管 draining 的那一支。
                        client.last_progress_ms = now_ms();
                    }
                } else {
                    client.dead = true;   // 回完即关
                }
            }
        }
    }

void ControlPort::Impl::apply_send_timeout()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            //   已经写完、只是还留着让客户端把该发的发完的那些（draining）不算：这条限额管的是
            //   "响应从排队到写完"，它的响应已经写完了。
            if (client.dead || client.draining || !client.answered) continue;
            if (clock - client.queued_ms <= control_port_send_timeout_ms()) continue;
            //   响应写不出去（客户端不收）：到这里就**放弃**并关掉，而不是永远挂着。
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
    //   那条具名的 quit 的答案**写出去了**（或者已经没有连接可写了）：宿主那条线程等的就是这一格。
    //   为什么非等不可：回完即关 —— 宿主一收摊就把连接关掉，那封答案只写了一半的话，发起人手里
    //   就是半截响应。这个记号只认那一条连接（sequence 对得上），别的请求不受影响，别的答案也不
    //   走这条路（它们等的是它们自己的连接）。
void ControlPort::Impl::mark_the_quit_answer_as_out(unsigned long long sequence)
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (quit_sequence == 0 || quit_sequence != sequence) return;
        quit_answered = true;
        quit_cv.notify_all();
    }

    //   端口线程**直接**把一条答案交给它那条连接：控制类回答，以及清队列那一刻给每条排队请求的
    //   具名拒绝（kill 与"让宿主退"那一条读的是同一处）。同一条线程，所以不经过 finished 那条交回
    //   的路 —— 窗口线程被卡住时这条路照样走得通。回完即关由 write_clients() 照旧负责。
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
            //   没有连接可写了（调用方已经走了）：那一格也算"走完了"—— 宿主不该为一条没人读的
            //   答案一直等着（那次 un-delivery 自己是一格计数，看得见）。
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

}  // namespace mmdm
