#pragma once

import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

import mmdm.operators;

#include <string_view>

namespace mmdm {
namespace host {

class HostObserver final : public operators::OperatorCallListener {
  public:
    HostObserver();
    ~HostObserver() override;
    HostObserver(const HostObserver &) = delete;
    HostObserver &operator=(const HostObserver &) = delete;

    bool reads_call(operators::OperatorId id, const operators::Writes &writes, operators::CallStatus status,
                    int depth) const override;
    bool reads_failures() const override;
    void note_call(const operators::OperatorCallEvent &call) override;
    void note_scope_closed(const operators::OperatorScopeReport &scope) override;
};

void note_toast(std::string_view text, bool failure);
void note_export_terminal(const operators::ExportProgress &report);

}
}
