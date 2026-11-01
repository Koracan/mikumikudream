#pragma once

#include "cli/embedded_python.h"
#include "control/host.h"
#include "session/app_session.h"

#include <string>
#include <vector>

namespace mmdm {

class HostSessionAccess final : public mmdm::SessionAccess {
  public:
    explicit HostSessionAccess(mmdm::gui::AppSession &session) : session_(session) {}

    void attach_the_view(HostView *view) { view_ = view; }

    std::vector<std::string> session_account() const override;
    void borrow_interaction_context(const std::string &operator_name, mmdm::InteractionContext *context) override;
    mmdm::CallStatus run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                      mmdm::OperatorResult &out, std::string *problem) override;
    unsigned begin_a_scope(bool it_is_a_call) override;
    void end_a_scope(unsigned the_depth_it_took, bool it_did_something) override;
    void begin_an_edit_gesture(const std::string &operator_name) override;
    void end_an_edit_gesture() override;

    mmdm::UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) override;
    mmdm::UiAskAnswer ask_path(const std::string &kind) override;

  private:
    mmdm::gui::AppSession &session_;
    HostView *view_ = nullptr;
    std::unique_ptr<mmdm::gui::EditGesture> gesture_;
};

}
