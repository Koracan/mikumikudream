#pragma once

#include "cli/embedded_python.h"
#include "control/host.h"
#include "session/app_session.h"

#include <string>
#include <vector>

namespace mmdm {

class HostSessionAccess final : public mmdm::SessionAccess {
  public:
    explicit HostSessionAccess(mmdm::session::AppSession &session) : session_(session) {}

    void attach_the_view(HostView *view) { view_ = view; }
    //  这一台宿主装配的那块画布：没有窗口时，借条上那一对像素就是它（有窗口时由窗口自己回答）。
    void the_canvas_is(int width, int height) {
        canvas_.width = width > 0 ? width : 0;
        canvas_.height = height > 0 ? height : 0;
    }

    mmdm::InteractionContext &borrow_interaction_context(const std::string &operator_name) override;
    mmdm::CallStatus run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                      mmdm::OperatorResult &out, std::string *problem) override;
    unsigned begin_a_scope(bool it_is_a_call) override;
    void end_a_scope(unsigned the_depth_it_took, bool it_did_something) override;
    void begin_an_edit_gesture(const std::string &operator_name) override;
    void end_an_edit_gesture() override;

    mmdm::UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) override;
    mmdm::UiAskAnswer ask_path(const std::string &kind) override;

  private:
    mmdm::session::AppSession &session_;
    HostView *view_ = nullptr;
    mmdm::ViewportSite canvas_;
    bool gesture_open_ = false;
};

}
