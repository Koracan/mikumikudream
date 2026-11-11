#pragma once

#include "session/digest_sources.h"
#include "core/__TO_REMOVE_operator_call.h"

#include <string>

namespace mmdm {
namespace session {

class AppSession;
class TimelineSession;
struct GizmoGesture;

void borrow_session_for_operator(const std::string &operator_name, TimelineSession &session, WritingContext &ctx);

//   The one place a ticket comes from: the host lays it down once when it hands the session out, and every call only
//   fills the cells that belong to that call (who asks, the pixel pair, the gesture). The ticket is not optional:
//   the host either has a session to lend or it has no door to call.
class SessionBorrow {
  public:
    SessionBorrow(AppSession &session, std::string surface, AppVerdict &the_verdict);

    mmdm::WritingContext &borrow(const std::string &operator_name, ViewportSite site, session::GizmoGesture &gesture);

    //  这一段代码的前台名：默认是本绑定自己的那一个。控制台借外层那一份 access 跑一段代码时把它
    //  临时定成"console"（那段代码是控制台这个前台在跑），跑完由调用方恢复。
    void set_surface(std::string surface) { surface_ = std::move(surface); }

    //  换人：手里这张借条指向的是刚换进来的那一层，借条本身不重建（这一次调用还在用它）。
    void the_project_is_now(TimelineSession &timeline);

  private:
    AppSession &session_;
    std::string surface_;
    std::string operator_name_;
    AppSessionDigests digests_;
    mmdm::WritingContext ticket_;
};

}
}
