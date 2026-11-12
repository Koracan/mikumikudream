#include "host_next/session_host.h"

#include "operators_next/operator.h"
#include "operators_next/the_door.h"

#include <utility>

namespace mmdm {
namespace host {

SessionHost::SessionHost(session::Session the_session) : the_session_(std::move(the_session)) {}

operators::CallStatus SessionHost::call(const std::string &name, const operators::Params &params,
                                        operators::OperatorResult &answer) {
    return operators::OperatorDoor::instance().call(name, params, the_session_, answer);
}

}
}
