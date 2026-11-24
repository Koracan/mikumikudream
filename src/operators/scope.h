#pragma once

#include "operators/door.h"
#include "session/session.h"

namespace mmdm {
namespace operators {

//   The one scope this process has open at a time: the session the calls made inside it land on, and the facts its
//   close reports. A front end makes it to open a layer and lets it go to close one; a front end that finds one open
//   joins it instead of making a second.
class Scope {
  public:
    explicit Scope(session::Session &session);
    ~Scope();
    Scope(const Scope &) = delete;
    Scope &operator=(const Scope &) = delete;

    const session::Session &session() const { return session_; }
    const OperatorScopeReport &report() const { return report_; }

  private:
    friend class OperatorDoor;

    session::Session &session_;
    OperatorScopeReport report_;
    //   A call that threw out of this layer closes it without telling the listeners; the door sets this before it
    //   lets the exception go.
    bool it_keeps_quiet_ = false;
};

}
}
