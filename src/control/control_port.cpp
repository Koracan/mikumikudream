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


// 控制端口的服务本体：宿主那条线程那一侧（执行与响应组装）与对外那几个口。
// 线那一侧在 control_port_wire.cpp，控制类与派发在 control_port_dispatch.cpp，
// 请求信封与答案那几样结构在 control_port_envelope.cpp。

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;


    //   「此刻有没有模态」由**视图**在活控件树上现算（window->modal_is_up()，只有界面层碰控件树）：
    //   每轮取件时重算一次、存进那个原子标志，端口线程读它（"这一条到的时候模态挡着吗"）。

    //   一条正在答的请求的那一份读数（调用方持锁）。
PortQueue ControlPort::Impl::readings_of(const PendingRequest& item) const
    {
        PortQueue out;
        out.polls = counters.polls_wire;
        out.accepted = counters.accepted;
        out.received = counters.received;
        out.queued = counters.queued;
        out.started = counters.started;
        out.answers = counters.answers;
        out.control_answers = counters.control_answers;
        out.cleared = counters.cleared;
        out.delivered = counters.delivered;
        out.undelivered = counters.undelivered;
        out.send_errors = counters.send_errors;
        out.send_zero = counters.send_zero;
        out.abandoned = counters.abandoned;
        out.depth = static_cast<long long>(queue.size());
        //   这一条等的那一段：从端口线程读完它，到窗口线程把它取出来跑（没跑过的那种量到这一刻）。
        const long long started_ms = item.started_ms > 0 ? item.started_ms : now_ms();
        const long long started_polls =
            item.started_polls > 0 ? item.started_polls : counters.polls_wire;
        out.waited_ms = started_ms - item.read_ms;
        out.waited_polls = started_polls - item.read_polls;
        out.modal_when_read = item.modal_when_read;
        return out;
    }

    //   端口线程自己答的那一条的一份读数：它**没有进过队列**，所以等的那两格是 0（不是"等了
    //   一会儿"）——「绕过队列」因此是一个读数，不是一句自报的散文。
PortQueue ControlPort::Impl::wire_readings() const
    {
        std::lock_guard<std::mutex> lock(mutex);
        PortQueue out;
        out.polls = counters.polls_wire;
        out.accepted = counters.accepted;
        out.received = counters.received;
        out.queued = counters.queued;
        out.started = counters.started;
        out.answers = counters.answers;
        out.control_answers = counters.control_answers;
        out.cleared = counters.cleared;
        out.delivered = counters.delivered;
        out.undelivered = counters.undelivered;
        out.send_errors = counters.send_errors;
        out.send_zero = counters.send_zero;
        out.abandoned = counters.abandoned;
        out.depth = static_cast<long long>(queue.size());
        out.waited_ms = 0;
        out.waited_polls = 0;
        out.modal_when_read = modal.load();
        return out;
    }

    //   被 kill 清掉的那一条的读数：它**等过**（那一段是真的，说 0 就是撒谎），只是没跑起来。
PortQueue ControlPort::Impl::killed_wait_readings(const PendingRequest& queued) const
    {
        std::lock_guard<std::mutex> lock(mutex);
        PendingRequest as_if = queued;
        as_if.started_ms = now_ms();
        as_if.started_polls = counters.polls_wire;
        return readings_of(as_if);
    }

    //   一条答案的出口（**唯一**组装响应的地方）：现取活会话与活控件的读数 → 组装 → 记一笔 →
    //   把那条完整响应按序号交回端口线程。响应里的读数因此只可能在这条线程上取。
void ControlPort::Impl::finish(const PendingRequest& item, const PortOutcome& outcome, long long duration_ms)
    {
        long long polls = 0;
        long long served = 0;
        long long dropped = 0;
        PortQueue readings;
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.answers;
            ++counters.served;
            readings = readings_of(item);
            polls = counters.polls;
            served = counters.served;
            dropped = counters.dropped;
        }
        PortOutcome final_outcome = outcome;
        if (!final_outcome.on_demand_block.empty()) {
            //   这一条点名要的那一块读数：**这一条线程上现读**，而读的是哪一块、谁来读，都由界面层
            //   那一半的声明说了算（核心认得的是"这一条要带一块"，不是那一块的名字）。
            const ControlPortOpBlock* block = declared_block_reader(final_outcome.on_demand_block);
            ControlPortHostReadings host_readings;
            host_readings.polls = polls;
            host_readings.served = served;
            host_readings.dropped = dropped;
            //   「此刻有没有模态」是**活控件**上的一件事，所以它只在**这一条真的报窗口读数**时现读
            //   一次（别的答案一格都不读控件树 —— 那正是把窗口那几格搬进按需块的理由）。
            host_readings.modal = window != nullptr && window->modal_is_up();
            const std::string json =
                block != nullptr && block->read != nullptr ? block->read(window, host_readings)
                                                          : std::string();
            if (json.empty()) {
                //   这一台此刻读不出来（端口已经听着了，而窗口还没把视图接上来）：**具名拒绝**，
                //   什么都没做 —— 不是悄悄给一格空对象，也不是一个沉默的默认。
                final_outcome =
                    refusal_outcome(final_outcome.op, final_outcome.context,
                                    "control_port: refusing: op '" + final_outcome.op +
                                        "' answers with this host's " + final_outcome.on_demand_block +
                                        " readings, and this host is not ready to read them right now "
                                        "(its port is up before the window came up); nothing was done");
            } else {
                final_outcome.block_json = json;
            }
        }
        const std::string body = response_json(window, session, final_outcome, duration_ms, port,
                                              readings) + std::string(1, '\0');
        {
            std::lock_guard<std::mutex> lock(mutex);
            finished.push_back(FinishedAnswer{item.sequence, body});
        }
        wakeup.notify_all();   // 端口线程马上把这一条写出去，不必等下一个 tick
    }

    //   线那一层自己判定的那几条（连接数超限 / 请求超限 / 客户端没把请求发完）：它们什么都不执行，
    //   所以窗口线程一空下来就先答掉，不让它们排在要执行的请求后面。
void ControlPort::Impl::answer_wire_refusals()
    {
        for (;;) {
            PendingRequest item;
            {
                std::lock_guard<std::mutex> lock(mutex);
                if (refusals.empty()) return;
                item = refusals.front();
                refusals.pop_front();
            }
            finish(item, refusal_outcome("", "execute", item.refusal), 0);
        }
    }

    //   从队列头取一条（到达顺序）跑掉。**一次一条**：跑着的时候忙旗标立着，所以导出泵起来的那些
    //   嵌套事件循环帧里取不走第二条，也不会有第二个响应被组装出来。
void ControlPort::Impl::answer_one_request()
    {
        PendingRequest item;
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (queue.empty()) return;
            item = queue.front();
            queue.pop_front();
            item.started_ms = now_ms();
            item.started_polls = counters.polls_wire;
            ++counters.started;
            //   「正在跑的是哪一条」只有一个位置（串行队列至多一条在跑，所以不需要 job id）：
            //   kill 靠它说出它杀掉了哪条请求、谁的、跑了多久。
            running.active = true;
            running.sequence = item.sequence;
            running.op = item.op;
            running.summary = item.summary;
            running.peer = item.peer;
            running.started_ms = item.started_ms;
            //   它是不是**在排队的时候**就已经没人要了 —— 这个事实随它一起进 running，
            //   否则"此刻无主"这条读数会在它被取走的那一刻凭空消失。
            running.abandoned = item.abandoned;
        }
        const long long began = now_ms();
        PortOutcome outcome;
        {
            BusyFlag busy_here(&busy);
            outcome = run_request(item.text);
        }
        finish(item, outcome, now_ms() - began);
        {
            std::lock_guard<std::mutex> lock(mutex);
            //   kill 可能已经把这一条杀掉了（它先把 running 清掉）：那一次收尾是它的事，这里只在
            //   还是**这一条**的时候收尾。
            if (running.active && running.sequence == item.sequence) running.active = false;
        }
    }

    //   取件流水（**那一份**排水逻辑：宿主按自己的节拍叫它，见 host.h 的排水口；**不许**每请求
    //   一个定时器）：① 从活控件树上重算「有没有模态」存进原子标志（端口线程读它）；② 线那一层
    //   已经判定好的那几条先答掉（它们不执行任何东西）；③ 正在跑的那条没完 ⇒ 谁都不取；④ 模态挡着
    //   ⇒ 不取要执行的（队伍等的是对话框关掉 —— 旧版在这里是具名拒绝且不排队）；⑤ 取一条执行。
void ControlPort::Impl::drain_once()
    {
        //   模态是**活控件**上的一件事：没有视图的宿主上它恒为假（没有控件能挡着），取件流水因此
        //   永远不会因为一个不存在的对话框停下来。
        const bool modal_now = window != nullptr && window->modal_is_up();
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.polls;
        }
        modal.store(modal_now);
        if (busy) return;
        answer_wire_refusals();
        if (modal_now) return;
        answer_one_request();
    }

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const
{
    if (impl_ == nullptr) return false;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->listening;
}
int ControlPort::port() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->port;
}
std::string ControlPort::address() const
{
    if (impl_ == nullptr) return std::string();
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->address;
}
long long ControlPort::polls() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.polls;
}
long long ControlPort::served() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.served;
}
long long ControlPort::dropped() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.dropped;
}
long long ControlPort::wire_polls() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.polls_wire;
}
bool ControlPort::modal_up() const { return impl_ != nullptr && impl_->modal.load(); }

void ControlPort::use_the_session(mmdm::gui::AppSession& session)
{
    //   宿主持有的那一份活会话交进来：**宿主**在构造它这一条端口的那一刻交（之后不再变）。
    //   核心不持有会话，只借它 —— 读会话账、开编辑事务、以及在 kill 那一刻请它取消长活。
    impl_->session = &session;
}

void ControlPort::use_the_session_access(mmdm::SessionAccess& access)
{
    //   脚本那条路借的那句会话访问：**宿主**在构造这一条端口的那一刻交（之后不再变）。
    //   核心不持有它，只借 —— 跑脚本那条路把这一次执行绑给它，算子那条 invoke 路从它借上下文。
    impl_->session_access = &access;
}

void ControlPort::attach_the_view(HostView& view)
{
    //   视图接上（界面层那一半）。宿主那一侧保证它接在**排水开始之前**：那之后取件流水与答案
    //   组装才有窗口那几样读数可问。只有宿主那条线程动这一格。
    impl_->window = &view;
}

void ControlPort::drain_once() { impl_->drain_once(); }

bool ControlPort::wait_for_a_named_quit(int wait_ms)
{
    Impl& impl = *impl_;
    std::unique_lock<std::mutex> lock(impl.mutex);
    //   有界：到点就醒（宿主那条线程拿这个节拍去跑队列里那条请求）。条件为真 = 那条具名的 quit
    //   已经**答完**（答案写出去 / 没有连接可写），宿主可以收摊了；quit_requested 单独那一格是
    //   "有人点过名"，答案还没出去时它不构成"可以收摊"的理由。
    impl.quit_cv.wait_for(lock, std::chrono::milliseconds(wait_ms > 0 ? wait_ms : 0), [&impl]() {
        return impl.quit_requested.load() && impl.quit_answered;
    });
    return impl.quit_requested.load() && impl.quit_answered;
}

void ControlPort::refresh_modal()
{
    //   没有视图的宿主上没有活控件：模态恒为假（这一格只在窗口那一跑里被维护）。
    impl_->modal.store(impl_->window != nullptr && impl_->window->modal_is_up());
}

// ============================ 起停：线那一侧（界面层那一半把它包起来） ============================

PortWireStart ControlPort::start_the_wire(int wanted_port)
{
    PortWireStart started;
    Impl& impl = *impl_;
    impl.wanted_port = wanted_port;
    //   可协作取消的长活那一端交给端口线程的是**这个指针**（AppSession::request_export_cancel
    //   是任何线程都可以置的）：端口线程因此不碰宿主那条线程上的那些对象，也不碰控件。
    impl.session_for_cancel.store(impl.session);
    //   验收注入（判据的开关，不是产品行为）：$MMDM_CONTROL_PORT_SEND_FAULT=error,zero 是一个
    //   逗号分开的队列，按顺序各放一枪 —— 第一次能放的那一次 send() 用掉头一档。认不出来的名字跳过
    //   那一项（它是判据的开关，不是这条线的契约，不该让宿主起不来）。
    //   必须在端口线程起来**之前**填好：这之后只有那条线程读它。
    {
        const char* listed = std::getenv("MMDM_CONTROL_PORT_SEND_FAULT");
        const std::string rest = listed != nullptr ? listed : std::string();
        std::size_t at = 0;
        while (!rest.empty() && at <= rest.size()) {
            const std::size_t comma = rest.find(',', at);
            const std::string piece =
                rest.substr(at, comma == std::string::npos ? std::string::npos : comma - at);
            if (piece == "error") impl.send_faults.push_back(Impl::SendFault::Error);
            else if (piece == "zero") impl.send_faults.push_back(Impl::SendFault::Zero);
            if (comma == std::string::npos) break;
            at = comma + 1;
        }
    }
    Impl* const port_side = &impl;   // 端口线程按**指针**拿这一份实现：start 返回后引用就没了
    impl.thread = std::thread([port_side]() { port_side->wire_loop(); });
    {
        std::unique_lock<std::mutex> lock(impl.mutex);
        impl.started_cv.wait_for(lock, std::chrono::seconds(10),
                                 [&impl]() { return impl.startup_ready; });
    }
    if (!impl.startup_problem.empty() || !impl.startup_ready) {
        impl.stop_thread();
        //   开不起来 = **具名拒绝**：宿主那一侧不接着做后面的事，进程按 rc=2 退出。
        started.refused = true;
        started.exit_code = mmdm::exit_code_refused();
        started.message =
            impl.startup_problem.empty()
                ? impl.cannot_listen_message(wanted_port, "the port thread did not come up in 10 s")
                : impl.startup_problem;
        return started;
    }
    {
        std::lock_guard<std::mutex> lock(impl.mutex);
        impl.listening = true;
    }
    started.listening = true;
    started.address = impl.address;
    started.port = impl.port;
    return started;
}

void ControlPort::stop()
{
    if (impl_ == nullptr) return;
    Impl& impl = *impl_;
    //   端口线程收回来之后再动别的东西：join 之后它已经把监听、连接与 socket 库全收干净了
    //   （关连接只发生在它那一条线程上）。
    impl.stop_thread();
    impl.session_for_cancel.store(nullptr);   // 那一份活已经收回来了，它不再需要这个指针
    impl.interpreter.reset();
    impl.window = nullptr;   // 视图脱开：之后再叫取件流水也没有窗口可问
}


}  // namespace mmdm
