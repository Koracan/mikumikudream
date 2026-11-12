#pragma once

#include "operators_next/operator.h"
#include "operators_next/the_answer.h"
#include "session_next/session.h"

#include <string>

namespace mmdm {
namespace host {

//   The host: the three values this run stands on, and the one call an interface or a script makes. It holds no
//   accounting cells and no store: what an operator may read or write beyond the values belongs to the layer that
//   answers for it.
class SessionHost {
  public:
    explicit SessionHost(session::Session the_session);

    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);

    const session::Session &the_session() const { return the_session_; }

  private:
    session::Session the_session_;
};

}
}
