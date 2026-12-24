#pragma once

#include "operators/door.h"

#include <string>
#include <string_view>

namespace mmdm {
namespace host {

class HostObserver final : public operators::OperatorCallListener {
  public:
    HostObserver();
    ~HostObserver() override;
    HostObserver(const HostObserver &) = delete;
    HostObserver &operator=(const HostObserver &) = delete;

    bool reads_call(const std::string &name, const operators::Writes &writes, operators::CallStatus status,
                    int depth) const override;
    bool reads_failures() const override;
    void note_call(const operators::OperatorCallEvent &call) override;
    void note_scope_closed(const operators::OperatorScopeReport &scope) override;
};

struct ExportFact {
    bool ok = false;
    bool cancelled = false;
    long long frame_last = 0;
    long long frame_total = 0;
    long long products_wanted = 0;
    long long products = 0;
    long long bytes = 0;
    std::string problem;
};

void note_toast(std::string_view text, bool failure);
void note_export_terminal(const ExportFact &fact);

}
}
