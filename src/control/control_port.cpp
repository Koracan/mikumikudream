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
        const long long started_ms = item.started_ms > 0 ? item.started_ms : now_ms();
        const long long started_polls =
            item.started_polls > 0 ? item.started_polls : counters.polls_wire;
        out.waited_ms = started_ms - item.read_ms;
        out.waited_polls = started_polls - item.read_polls;
        out.modal_when_read = item.modal_when_read;
        return out;
    }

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

PortQueue ControlPort::Impl::killed_wait_readings(const PendingRequest& queued) const
    {
        std::lock_guard<std::mutex> lock(mutex);
        PendingRequest as_if = queued;
        as_if.started_ms = now_ms();
        as_if.started_polls = counters.polls_wire;
        return readings_of(as_if);
    }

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
            const ControlPortOpBlock* block = declared_block_reader(final_outcome.on_demand_block);
            ControlPortHostReadings host_readings;
            host_readings.polls = polls;
            host_readings.served = served;
            host_readings.dropped = dropped;
            host_readings.modal = window != nullptr && window->modal_is_up();
            const std::string json =
                block != nullptr && block->read != nullptr ? block->read(window, host_readings)
                                                          : std::string();
            if (json.empty()) {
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
        wakeup.notify_all();
    }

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
            running.active = true;
            running.sequence = item.sequence;
            running.op = item.op;
            running.summary = item.summary;
            running.peer = item.peer;
            running.started_ms = item.started_ms;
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
            if (running.active && running.sequence == item.sequence) running.active = false;
        }
    }

void ControlPort::Impl::drain_once()
    {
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
    impl_->session = &session;
}

void ControlPort::use_the_session_access(mmdm::SessionAccess& access)
{
    impl_->session_access = &access;
}

void ControlPort::attach_the_view(HostView& view)
{
    impl_->window = &view;
}

void ControlPort::drain_once() { impl_->drain_once(); }

bool ControlPort::wait_for_a_named_quit(int wait_ms)
{
    Impl& impl = *impl_;
    std::unique_lock<std::mutex> lock(impl.mutex);
    impl.quit_cv.wait_for(lock, std::chrono::milliseconds(wait_ms > 0 ? wait_ms : 0), [&impl]() {
        return impl.quit_requested.load() && impl.quit_answered;
    });
    return impl.quit_requested.load() && impl.quit_answered;
}

void ControlPort::refresh_modal()
{
    impl_->modal.store(impl_->window != nullptr && impl_->window->modal_is_up());
}

PortWireStart ControlPort::start_the_wire(int wanted_port)
{
    PortWireStart started;
    Impl& impl = *impl_;
    impl.wanted_port = wanted_port;
    impl.session_for_cancel.store(impl.session);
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
    Impl* const port_side = &impl;
    impl.thread = std::thread([port_side]() { port_side->wire_loop(); });
    {
        std::unique_lock<std::mutex> lock(impl.mutex);
        impl.started_cv.wait_for(lock, std::chrono::seconds(10),
                                 [&impl]() { return impl.startup_ready; });
    }
    if (!impl.startup_problem.empty() || !impl.startup_ready) {
        impl.stop_thread();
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
    impl.stop_thread();
    impl.session_for_cancel.store(nullptr);
    impl.interpreter.reset();
    impl.window = nullptr;
}

}
