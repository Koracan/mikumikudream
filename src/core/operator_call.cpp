#include "core/operator_call.h"

#include "core/log_line.h"

#include <cstring>

namespace mmdm {

bool SwitchCells::the_cell(const std::string &name, bool *on) const {
    for (const Cell &cell : cells) {
        if (cell.name != name)
            continue;
        if (on != nullptr)
            *on = cell.on;
        return true;
    }
    return false;
}

void OperatorResult::refuse(const std::string &why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

namespace {

constexpr const char *kFailPrefix = "[FAIL] ";

}

std::string call_status_text(CallStatus status, bool ok) {
    switch (status) {
    case CallStatus::Ran:
        return ok ? "ok" : "operator-failed";
    case CallStatus::UnknownOperator:
        return "unknown-operator";
    case CallStatus::InvalidParams:
        return "invalid-params";
    case CallStatus::FlagScopeRefused:
        return "flag-scope-refused";
    case CallStatus::ContextRefused:
        return "operator-failed";
    }
    return "?";
}

std::string first_fail_text(const std::vector<std::string> &log) {
    for (const std::string &line : log) {
        if (line.compare(0, std::strlen(kFailPrefix), kFailPrefix) == 0) {
            return line.substr(std::strlen(kFailPrefix));
        }
    }
    return std::string();
}

std::string joined_log_text(const std::vector<std::string> &log) {
    std::string out;
    for (const std::string &line : log) {
        if (!out.empty())
            out += "\n";
        out += line;
    }
    return out;
}

std::string missing_interface_layer_reason(const std::string &what) {
    return what +
           ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

}
