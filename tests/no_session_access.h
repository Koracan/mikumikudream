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
struct NoSession : mmdm::Session {};

class NoSessionAccess final : public mmdm::SessionAccess {
  public:
    NoSessionAccess() : context_(session_) {}

    mmdm::InteractionContext &borrow_interaction_context(const std::string &) override { return context_; }
    mmdm::UiAskAnswer ask_choice(const std::string &, const std::vector<std::string> &) override { return no_answer(); }
    mmdm::UiAskAnswer ask_path(const std::string &) override { return no_answer(); }

  private:
    static mmdm::UiAskAnswer no_answer() {
        mmdm::UiAskAnswer out;
        out.refused = true;
        out.refusal = "this criterion's session answers no question";
        return out;
    }

    NoSession session_;
    mmdm::InteractionContext context_;
};

}
