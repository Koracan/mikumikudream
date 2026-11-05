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

    //  这一跑那一对视口像素：有窗口就是控件那一对，没有窗口就是这一台宿主自己的画布。
    mmdm::ViewportSite the_site_of_this_run() const { return view_ != nullptr ? view_->the_viewport_site() : canvas_; }
    HostView *the_view() const { return view_; }

    mmdm::InteractionContext &borrow_interaction_context(const std::string &operator_name) override;

    mmdm::UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) override;
    mmdm::UiAskAnswer ask_path(const std::string &kind) override;

  private:
    mmdm::session::AppSession &session_;
    HostView *view_ = nullptr;
    mmdm::ViewportSite canvas_;
};

}
