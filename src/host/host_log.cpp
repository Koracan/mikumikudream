module;

#include <string_view>

module mmdm.host;

import mmdm.operators;
import mmdm.runtime;

namespace mmdm {
namespace host {
namespace {

constexpr operators::OperatorId kMilestones[] = {
    operators::OperatorId::new_project,   operators::OperatorId::open_project,     operators::OperatorId::open_motion,
    operators::OperatorId::open_camera,   operators::OperatorId::add_model,        operators::OperatorId::save_project,
    operators::OperatorId::export_camera, operators::OperatorId::export_baked_vmd,
};

bool is_milestone(operators::OperatorId id) {
    for (const operators::OperatorId milestone : kMilestones) {
        if (milestone == id)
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

bool HostObserver::reads_call(operators::OperatorId id, const operators::Writes &, operators::CallStatus, int) const {
    return is_milestone(id);
}

bool HostObserver::reads_failures() const { return true; }

void HostObserver::note_call(const operators::OperatorCallEvent &call) {
    if (call.error) {
        const std::string_view problem = call.error->empty() ? std::string_view() : std::string_view(*call.error);
        ProcessLog::instance().note_operator_failed(operators::name_of(call.id), problem);
        return;
    }
    if (call.status != operators::CallStatus::Ran) {
        ProcessLog::instance().note_operator_refused(operators::name_of(call.id), refusal_of(call.status));
        return;
    }
    if (is_milestone(call.id))
        ProcessLog::instance().note_milestone(operators::name_of(call.id));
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
