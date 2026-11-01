#pragma once

#include "session/digest_sources.h"
#include "operators/interaction_context.h"

#include <optional>
#include <string>

namespace mmdm {
namespace session {

class AppSession;
class TimelineSession;

void borrow_session_for_operator(const std::string &operator_name, TimelineSession &session, InteractionContext &ctx);

//  借条的唯一起点：它属于会话，外面拿不到一个"先默认构造再填"的空壳。这一次调用的现场由借出会话的那一方
//  在 borrow 这一处交进来 —— 尺寸不是会话的一格，于是它必须跟着每一张借条走一遍。
class SessionBorrow {
  public:
    SessionBorrow(AppSession &session, std::string surface);

    mmdm::InteractionContext &borrow(const std::string &operator_name, ViewportSite site);

    //  这一段代码的前台名：默认是本绑定自己的那一个。控制台借外层那一份 access 跑一段代码时把它
    //  临时定成"console"（那段代码是控制台这个前台在跑），跑完由调用方恢复。
    void set_surface(std::string surface) { surface_ = std::move(surface); }

  private:
    AppSession &session_;
    std::string surface_;
    AppSessionDigests digests_;
    mmdm::BoneSelection selection_;
    std::optional<mmdm::InteractionContext> ticket_;
};

}
}
