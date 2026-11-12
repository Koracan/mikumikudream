#include "host_next/session_host.h"

#include "operators_next/the_door.h"

#include <utility>

namespace mmdm {
namespace host {

SessionHost::SessionHost(session::Session the_session, const operators::TheRunMode &the_run_mode)
    : the_session_(std::move(the_session)) {
    the_cells_.run_mode = the_run_mode;
    the_cells_it_replaced_ = operators::install_the_host_cells(&the_cells_);
}

SessionHost::~SessionHost() { operators::install_the_host_cells(the_cells_it_replaced_); }

operators::CallStatus SessionHost::call(const std::string &name, const operators::Params &params,
                                        operators::OperatorResult &answer) {
    const operators::CallStatus status =
        operators::OperatorDoor::instance().call(name, params, the_session_, derived_, answer);
    write_the_verdict(status, answer);
    return status;
}

void SessionHost::write_the_verdict(operators::CallStatus status, const operators::OperatorResult &answer) {
    the_cells_.the_verdict.status = operators::call_status_text(status, answer.ok);
    the_cells_.the_verdict.message = answer.refused ? answer.refusal : operators::first_fail_text(answer.log);
}

}
}
