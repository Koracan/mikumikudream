#pragma once

#include "operators/registry.h"
#include "session/app_session.h"
#include "session/offscreen_session.h"

#include <memory>
#include <string>
#include <type_traits>
#include <vector>

namespace mmdm {

class ControlPort;
class SessionAccess;
struct UiAskAnswer;
class HostSessionAccess;

class HostView {
  public:
    virtual ~HostView() = default;

    // 有没有模态挡着从活控件树现算，不能只问 activeModalWidget()（offscreen 下它答错）。

    virtual bool modal_is_up() = 0;

    virtual void ask_choice(const std::string &question, const std::vector<std::string> &options,
                            mmdm::UiAskAnswer *answer) = 0;

    //  这一条请求要画的那一对像素：有窗口的宿主问窗口，没有窗口的宿主交给 HostSessionAccess 那块画布。
    virtual mmdm::ViewportSite the_viewport_site() = 0;
};

class QueueDrainer {
  public:
    virtual ~QueueDrainer() = default;
    virtual void drain_once() = 0;
};

class HostDrain {
  public:
    virtual ~HostDrain() = default;
    virtual void begin(QueueDrainer &queue) = 0;
    virtual void end() = 0;
};

class SessionHost {
  public:
    static SessionHost &the_one(mmdm::session::HostFacts session_facts);

    mmdm::session::AppSession &session();
    ControlPort &port();
    mmdm::SessionAccess &session_access();
    //  问人是宿主的半件事：这一跑怎么问（无人值守驱动者注入的那一串答案）住在宿主上，不是会话的一格。
    mmdm::session::FileDialogAnswers &file_dialog_answers();
    void attach_the_view(HostView &view);
    //  这一台宿主的画布：它装配出来的那一张图就是这一对像素。
    void the_canvas_is(int width, int height);

    //   离屏那几张图要的设备、目标与核心：这一台宿主持有它们（渲染器表是函数表，挂不住状态），
    //   第一次有人要时才建，之后按"设备 + 尺寸"判复用。
    mmdm::session::OffscreenSession *offscreen();
    //   点名还给它们：这一台宿主比 QApplication 活得久，靠栈序释放就是在退出时用一块已经放下的设备。
    std::string let_go_of_the_offscreen_session();

    ~SessionHost();

  private:
    explicit SessionHost(mmdm::session::HostFacts session_facts);
    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    mmdm::session::AppSession session_;
    mmdm::session::FileDialogAnswers answers_;
    std::unique_ptr<HostSessionAccess> session_access_;
    std::unique_ptr<ControlPort> port_;
    std::unique_ptr<mmdm::session::OffscreenSession> offscreen_;
};

static_assert(!std::is_copy_constructible<SessionHost>::value,
              "a host cannot be copied: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_constructible<SessionHost>::value,
              "a host cannot be moved: moving it would leave a second object behind");
static_assert(!std::is_copy_assignable<SessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_assignable<SessionHost>::value,
              "a host cannot be assigned: moving it would leave a second object behind");

}
