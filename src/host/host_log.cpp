#include "host/host_log.h"

#include "runtime/process_log.h"

#include <string_view>

namespace mmdm {
namespace host {
namespace {

constexpr std::string_view kMilestones[] = {
    "new_project", "open_project", "open_motion",   "open_camera",
    "add_model",   "save_project", "export_camera", "export_baked_vmd",
};

bool is_milestone(const std::string &name) {
    for (const std::string_view milestone : kMilestones) {
        if (milestone == name)
            return true;
    }
    return false;
}

OperatorRefusal refusal_of(operators::CallStatus status) {
    switch (status) {
    case operators::CallStatus::UnknownOperator:
        return OperatorRefusal::UnknownOperator;
    case operators::CallStatus::InvalidParams:
        return OperatorRefusal::InvalidParameters;
    case operators::CallStatus::ContextRefused:
    case operators::CallStatus::Ran:
        break;
    }
    return OperatorRefusal::ContextRefused;
}

}

HostObserver::HostObserver() {
    operators::OperatorDoor::instance().listen(*this);
    operators::set_export_terminal_sink(
        [](const operators::ExportProgress &report) { host::note_export_terminal(report); });
}

HostObserver::~HostObserver() {
    operators::set_export_terminal_sink({});
    operators::OperatorDoor::instance().stop_listening(*this);
}

bool HostObserver::reads_call(const std::string &name, const operators::Writes &, operators::CallStatus, int) const {
    return is_milestone(name);
}

bool HostObserver::reads_failures() const { return true; }

void HostObserver::note_call(const operators::OperatorCallEvent &call) {
    if (call.error) {
        ProcessLog::instance().note_operator_failed(call.name, call.error->empty() ? std::string_view()
                                                                                   : std::string_view(*call.error));
        return;
    }
    if (call.status != operators::CallStatus::Ran) {
        ProcessLog::instance().note_operator_refused(call.name, refusal_of(call.status));
        return;
    }
    if (is_milestone(call.name))
        ProcessLog::instance().note_milestone(call.name);
}

void HostObserver::note_scope_closed(const operators::OperatorScopeReport &scope) {
    if (scope.it_failed)
        ProcessLog::instance().note_scope_failed(scope.failure);
    if (scope.it_was_rolled_back)
        ProcessLog::instance().note_scope_rolled_back();
}

void note_toast(std::string_view text, bool failure) {
    if (text.empty())
        return;
    ProcessLog::instance().note_toast(text, failure);
}

void note_export_terminal(const operators::ExportProgress &report) {
    long long bytes = 0;
    for (const operators::ExportProduct &product : report.products)
        bytes += product.bytes;
    ProcessLog::instance().note_export_terminal(report.ok, report.cancelled, report.frame_last, report.frame_total,
                                                report.products_wanted, static_cast<long long>(report.products.size()),
                                                bytes, report.problem);
}

}
}
