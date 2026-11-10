#pragma once

#include "operators/registry.h"
#include "session/app_session.h"
#include "session/gizmo_gesture.h"
#include "session/offscreen_session.h"

#include <cstddef>
#include <memory>
#include <string>
#include <type_traits>
#include <vector>

namespace mmdm {

class ControlPort;
class SessionLender;
class HostSessionLender;
struct WritingContext;

class HostView {
  public:
    virtual ~HostView() = default;

    // 有没有模态挡着从活控件树现算，不能只问 activeModalWidget()（offscreen 下它答错）。

    virtual bool modal_is_up() = 0;

    //  这一条请求要画的那一对像素：有窗口的宿主问窗口，没有窗口的宿主交给 HostSessionLender 那块画布。
    virtual mmdm::ViewportSite the_viewport_site() const = 0;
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

    ControlPort &port();
    //   这一跑的手势现场：它由宿主握着（会话一个字节都不留），每一次指针 / 按键调用把它带进会话。
    mmdm::session::GizmoGesture &gesture() { return gesture_; }
    //  一次调用的借条：从这一份会话借出来，这一次的现场（像素）由这一跑的那一扇窗口说，前台名随调用者进来。
    mmdm::WritingContext &borrow_a_ticket(const std::string &operator_name, const std::string &surface);
    //  这一份绑定写下的编辑数据落在宿主那一份会话此刻那一份文档上：落地点就是那一份文档自己的两个入口，
    //  宿主与界面层都不另造一个。换文档的那条调用不交编辑数据，所以这一次调用里的落地点不会跨过一次换人。
    mmdm::LandTheEdit &the_landing_pad() { return session_.timeline_session(); }
    //  界面层发起一次调用只有这一处：借条、口、判词都在这里，调用结束借条就放掉。
    mmdm::CallStatus call(const std::string &name, const mmdm::Params &params, mmdm::OperatorResult &out,
                          const std::string &surface, std::string *problem = nullptr);
    //  问人是宿主的半件事：这一跑怎么问（无人值守驱动者注入的那一串答案）住在宿主上，不是会话的一格。
    mmdm::session::FileDialogAnswers &file_dialog_answers();
    void attach_the_view(HostView *view);
    //  这一扇窗口走了：宿主把那一份视口与它那一口钟一起还回来（宿主比窗口活得久）。
    void forget_the_view(HostView *view);
    //  这一台宿主的画布：它装配出来的那一张图就是这一对像素。
    void the_canvas_is(int width, int height);

    //   离屏那几张图要的设备、目标与核心：这一台宿主持有它们（渲染器表是函数表，挂不住状态），
    //   第一次有人要时才建，之后按"设备 + 尺寸"判复用。
    mmdm::session::OffscreenSession *offscreen();
    //   点名还给它们：这一台宿主比 QApplication 活得久，靠栈序释放就是在退出时用一块已经放下的设备。
    std::string let_go_of_the_offscreen_session();

    //  一段脚本也是一个最外层作用域，与一次调用同一格：这一段骑在哪一份会话上由持有它的宿主说，
    //  于是界面层与命令行不必拿得到会话。这一处只把会话借给作用域，不替调用者做任何一步。
    mmdm::OperatorDoor::ScriptScope open_a_script_scope(mmdm::SessionLender &access) {
        return mmdm::OperatorDoor::ScriptScope(access);
    }

    ~SessionHost();

  private:
    //  会话的实例只有这一处持有：宿主自己的管道（常驻拍的钟、控制端口的分派、收尾）从这里取它，
    //  口外没有第二个地方把它交出去。
    mmdm::session::AppSession &session();
    mmdm::SessionLender &session_lender();
    explicit SessionHost(mmdm::session::HostFacts session_facts);
    SessionHost(const SessionHost &) = delete;
    SessionHost &operator=(const SessionHost &) = delete;
    SessionHost(SessionHost &&) = delete;
    SessionHost &operator=(SessionHost &&) = delete;

    //   这台宿主是派生存储唯一的主人：它在会话之前出生、在会话之后消失，换一份项目也不换它。
    mmdm::session::DerivedStore derived_;
    //   手里那一张画面同样归宿主：常驻拍把它交给控件，一次装配往这里落，"交给控件了没有"也在这一格。
    mmdm::session::AppPictureInHand the_picture_;
    mmdm::session::AppSession session_;
    mmdm::session::FileDialogAnswers answers_;
    std::unique_ptr<HostSessionLender> session_lender_;
    std::unique_ptr<ControlPort> port_;
    std::unique_ptr<mmdm::session::OffscreenSession> offscreen_;
    //   手势现场：宿主是它的主人，会话与口都只按调用借它。
    mmdm::session::GizmoGesture gesture_;
};

static_assert(!std::is_copy_constructible<SessionHost>::value,
              "a host cannot be copied: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_constructible<SessionHost>::value,
              "a host cannot be moved: moving it would leave a second object behind");
static_assert(!std::is_copy_assignable<SessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_assignable<SessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");

}
