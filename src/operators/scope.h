#pragma once

#include "operators/door.h"
#include "session/session.h"

#include <optional>
#include <string>

namespace mmdm {
namespace operators {

//   The one scope this process has open at a time: the session the calls made inside it land on, and the facts its
//   close reports. A front end makes it to open a layer and lets it go to close one; a front end that finds one open
//   joins it instead of making a second.
//
//   A layer either completes - the checkpoint is pushed, as it always was - or it fails: the whole session goes back to
//   the value the layer started from, no cell is pushed, and the listeners hear a close that carries the verdict.
class Scope {
  public:
    explicit Scope(session::Session &session);
    ~Scope();
    Scope(const Scope &) = delete;
    Scope &operator=(const Scope &) = delete;

    const session::Session &session() const { return session_; }
    //   The facts a close reports, as they stand now: the checkpoint skips a failed layer and the window refreshes on
    //   the value a rollback left behind.
    OperatorScopeReport report() const;

    //   The one place this layer's verdict is written. The first reason is the one it keeps; one that arrives later -
    //   a listener that threw while the layer closed - joins it and does not replace it.
    void it_failed(std::string why);
    bool it_failed() const { return failed_; }

    //   What the door calls before it runs a call that can write one of the three values: the whole session is kept
    //   once, so the value the layer started from is still there if it fails. A layer that never lands keeps nothing.
    void it_is_about_to_land();

  private:
    friend class OperatorDoor;

    session::Session &session_;
    //   What the calls inside this layer leave for the door: the operator a checkpoint takes. The verdict below is the
    //   one source of the other three facts, and report() joins them.
    OperatorScopeReport report_;
    //   The session as it stood just before this layer first landed something, or nothing when it never landed.
    std::optional<session::Session> started_from_;
    bool failed_ = false;
    std::string failure_;
    bool rolled_back_ = false;
    //   How many exceptions were in flight when this layer opened: more than that when it closes means one is leaving
    //   this layer, which is a failure.
    int uncaught_at_birth_ = 0;
};

}
}
