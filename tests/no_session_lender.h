#pragma once

#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

namespace mmdm_test {

//  一支器械自己的落地点：一笔编辑落在这一份上，不落任何真会话。
struct NoSession : mmdm::LandTheEdit {
    void take_the_edit(mmdm::EditData, const mmdm::EditDelta &) override {}
};

//  借条建在一份没铺过任何读数的会话上：一条算子在这种借条上只能读写借条本身，于是"答案的数据那一半"与
//  "这一次执行被打断"这两件事可以在没有窗口、没有宿主的地方被判到。
class NoSessionLender final : public mmdm::SessionLender {
  public:
    NoSessionLender() : app_(derived_, the_picture_, verdict_), context_(app_) {}

    mmdm::WritingContext &borrow_writing_context(const std::string &) override { return context_; }
    mmdm::LandTheEdit &the_landing_pad() override { return session_; }

  private:
    mmdm::session::DerivedStore derived_;
    mmdm::session::AppPictureInHand the_picture_;
    mmdm::session::AppVerdict verdict_;
    mmdm::session::AppSession app_;
    NoSession session_;
    mmdm::WritingContext context_;
};

}
