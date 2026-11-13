#pragma once

#include "cli/embedded_python.h"
#include "host_next/app_session_host.h"
#include "session/app_session.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace host {

class HostSessionLender final : public mmdm::SessionLender {
  public:
    //  这一份出借方只借给这一跑控制端口上跑的那几段脚本：借条上的前台名由构造它的那一处说，
    //  于是"谁在问"跟着这一次调用进来，不是会话上的一格。
    HostSessionLender(mmdm::session::AppSession &session, std::string surface)
        : session_(session), surface_(std::move(surface)) {}

    void attach_the_view(HostView *view) { view_ = view; }
    //  这一台宿主装配的那块画布：没有窗口时，借条上那一对像素就是它（有窗口时由窗口自己回答）。
    void the_canvas_is(int width, int height) {
        canvas_.width = width > 0 ? width : 0;
        canvas_.height = height > 0 ? height : 0;
    }

    //  这一跑那一对视口像素：有窗口就是控件那一对，没有窗口就是这一台宿主自己的画布。
    mmdm::ViewportSite the_site_of_this_run() const { return view_ != nullptr ? view_->the_viewport_site() : canvas_; }
    HostView *the_view() const { return view_; }

    mmdm::WritingContext &borrow_writing_context(const std::string &operator_name) override;
    //  这一份绑定写下的编辑数据落在会话此刻那一份文档手里：给的就是它，不在这里另造一个。
    mmdm::LandTheEdit &the_landing_pad() override { return session_.timeline_session(); }

  private:
    mmdm::session::AppSession &session_;
    std::string surface_;
    HostView *view_ = nullptr;
    mmdm::ViewportSite canvas_;
};

}
}
