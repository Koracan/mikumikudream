#include "control/control_port.h"
#include "core/env.h"

#include "cli/embedded_python.h"
#include "control/control_port_declaration.h"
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

#include "control/control_port_internal.h"

namespace mmdm {

using namespace mmdm::control_port_detail;

void ControlPort::Impl::answer_one_request() {
    PendingRequest item;
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (queue.empty())
            return;
        item = queue.front();
        queue.pop_front();
        running.active = true;
        running.sequence = item.sequence;
        running.summary = item.summary;
        running.peer = item.peer;
        running.started_ms = now_ms();
    }
    run_the_code_request(item);
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (running.active && running.sequence == item.sequence)
            running.active = false;
    }
}

void ControlPort::Impl::cancel_once() {
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (!a_cancel_is_owed)
            return;
        a_cancel_is_owed = false;
    }
    if (session_lender == nullptr)
        return;
    //  A kill stops a cancellable long task by one named call, and that call is made here: this is the thread the
    //  door's scopes, its listeners and the window are on. A cancel with no export under way answers a refusal,
    //  which is nobody's answer here (the kill has its own).
    mmdm::OperatorResult ignored;
    const mmdm::Params no_params;
    mmdm::OperatorDoor::instance().call("cancel_export", no_params, ignored,
                                        session_lender->borrow_writing_context("cancel_export"),
                                        session_lender->the_landing_pad(), nullptr);
}

void ControlPort::Impl::drain_once() {
    const bool modal_now = window != nullptr && window->modal_is_up();
    modal.store(modal_now);
    if (busy)
        return;
    //  A kill's cancel is older than anything waiting in the queue, and it is this turn that owes it.
    cancel_once();
    if (modal_now)
        return;
    answer_one_request();
}

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const {
    if (impl_ == nullptr)
        return false;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->listening;
}
int ControlPort::port() const {
    if (impl_ == nullptr)
        return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->port;
}
std::string ControlPort::address() const {
    if (impl_ == nullptr)
        return std::string();
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->address;
}
bool ControlPort::modal_up() const { return impl_ != nullptr && impl_->modal.load(); }

void ControlPort::use_the_session_lender(mmdm::SessionLender &access) { impl_->session_lender = &access; }

void ControlPort::attach_the_view(host::HostView *view) { impl_->window = view; }

void ControlPort::drain_once() { impl_->drain_once(); }

void ControlPort::refresh_modal() { impl_->modal.store(impl_->window != nullptr && impl_->window->modal_is_up()); }

PortWireStart ControlPort::start_the_wire(int wanted_port) {
    PortWireStart started;
    Impl &impl = *impl_;
    impl.wanted_port = wanted_port;
    {
        const char *listed = mmdm::environment("MMDM_CONTROL_PORT_SEND_FAULT");
        const std::string rest = listed != nullptr ? listed : std::string();
        std::size_t at = 0;
        while (!rest.empty() && at <= rest.size()) {
            const std::size_t comma = rest.find(',', at);
            const std::string piece = rest.substr(at, comma == std::string::npos ? std::string::npos : comma - at);
            if (piece == "error")
                impl.send_faults.push_back(Impl::SendFault::Error);
            else if (piece == "zero")
                impl.send_faults.push_back(Impl::SendFault::Zero);
            if (comma == std::string::npos)
                break;
            at = comma + 1;
        }
    }
    Impl *const port_side = &impl;
    impl.thread = std::thread([port_side]() { port_side->wire_loop(); });
    {
        std::unique_lock<std::mutex> lock(impl.mutex);
        impl.started_cv.wait_for(lock, std::chrono::seconds(10), [&impl]() { return impl.startup_ready; });
    }
    if (!impl.startup_problem.empty() || !impl.startup_ready) {
        impl.stop_thread();
        started.refused = true;
        started.exit_code = mmdm::exit_code_refused();
        started.message = impl.startup_problem.empty()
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

void ControlPort::stop() {
    if (impl_ == nullptr)
        return;
    Impl &impl = *impl_;
    impl.stop_thread();
    impl.code_interpreter.reset();
    impl.window = nullptr;
}

}
