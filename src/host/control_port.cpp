import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

#include "host/control_port.h"
#include "core/env.h"
#include "core/stop_request.h"

#include "host/control_port_declaration.h"
#include "host/python_script.h"
import mmdm.operator_base;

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

void ControlPort::Impl::answer_one_request() {
    PendingRequest item;
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (queue.empty())
            return;
        item = queue.front();
        queue.pop_front();
        killed_by = ScriptKiller::Nobody;
        forget_stop_request();
        running.active = true;
        running.sequence = item.sequence;
        running.summary = item.summary;
        running.peer = item.peer;
        running.started_ms = now_ms();
    }
    run_code_request(item);
}

void ControlPort::Impl::cancel_once() {
    {
        std::lock_guard<std::mutex> lock(mutex);
        if (!a_cancel_is_owed)
            return;
        a_cancel_is_owed = false;
    }
    const BusyFlag busy_here(&busy);
    (void)code_interpreter.run_fresh("import mmdm\nmmdm.ops.cancel_export()\n");
}

void ControlPort::Impl::drain_once() {
    if (busy)
        return;
    //  A kill's cancel is older than anything waiting in the queue, and it is this turn that owes it.
    cancel_once();
    answer_one_request();
}

ControlPort::ControlPort(CommandFront &front) : impl_(std::make_unique<Impl>(front)) {}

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
void ControlPort::drain_once() { impl_->drain_once(); }

PortWireStart ControlPort::start_wire(int wanted_port) {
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
        started.exit_code = mmdm::operators::kRefused;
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
}

}
