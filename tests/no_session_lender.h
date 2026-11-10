#pragma once

#include <string>
#include <vector>

#include "cli/embedded_python.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

namespace mmdm_test {

//  一支器械自己那份会话：它不持时间线、不装工程，借条里那几格全是空的。
//  一条算子在这种会话上只能读写借条本身，于是"答案的数据那一半"与"这一次执行被打断"
//  这两件事可以在没有窗口、没有宿主的地方被判到。
struct NoSession : mmdm::Session, mmdm::LandTheEdit {
    //   一笔编辑落在这一份上。
    void take_the_edit(mmdm::EditData, const mmdm::EditDelta &) override {}
};

class NoSessionLender final : public mmdm::SessionLender {
  public:
    NoSessionLender() : context_(session_) {}

    mmdm::WritingContext &borrow_writing_context(const std::string &) override { return context_; }
    mmdm::LandTheEdit &the_landing_pad() override { return session_; }

  private:
    NoSession session_;
    mmdm::WritingContext context_;
};

}
