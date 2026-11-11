#include "core/operator_call.h"

#include "core/log_line.h"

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

std::string missing_interface_layer_reason(const std::string &what) {
    return what +
           ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

}
