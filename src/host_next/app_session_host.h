#pragma once

#include "operators/registry.h"
#include "session/app_session.h"
#include "session/offscreen_session.h"

#include <cstddef>
#include <memory>
#include <string>
#include <type_traits>
#include <vector>

namespace mmdm {

class ControlPort;
struct WritingContext;

namespace host {

class AppSessionHost;
class HostSessionLender;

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

//   一层最外层作用域收尾时推一次检查点：编辑史的三条写者之一。它只认识借条源 —— 借一张借条、按名喊那一条
//   算子，于是"谁持有会话"不必知道这件事；一层里最后写过哪条命令只用来给这一格起名字。
//
//   "最外层收尾了"有两处看得到：一条调用自己就是最外层（界面上一次点击，它不在任何脚本里），与一段脚本收尾。
//   两个观察点落在这个类里，落进同一个 push：事实是一处，观察点是两处。
//
//   重入在这里停住，不靠旗子：口在说给监听者听的时候这一层还开着，于是检查点那一条调用开出来的是内层；
//   它收尾时口不再告诉任何人，它自己那一步也过不了"深度就是 1"这一关，递归就停在结构上。
class CheckpointOnScopeClose final : public mmdm::OperatorCallListener {
  public:
    explicit CheckpointOnScopeClose(mmdm::SessionLender &the_lender);
    ~CheckpointOnScopeClose();
    CheckpointOnScopeClose(const CheckpointOnScopeClose &) = delete;
    CheckpointOnScopeClose &operator=(const CheckpointOnScopeClose &) = delete;

    //   口说的两处收尾：一条自己就是最外层作用域的调用，与一段脚本。两个都落在这一个函数上。
    void note_the_call(const mmdm::OperatorCallEvent &the_call) override;
    void note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) override;

  private:
    void push(const std::string &label);

    mmdm::SessionLender &lender_;
};

//   这一台宿主是口的监听者里最先注册的那一个（检查点那条），于是窗口跟上时读到的是压完那一格之后的会话。
class AppSessionHost {
  public:
    ControlPort &port();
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

    ~AppSessionHost();

  private:
    //  会话的实例只有这一处持有：宿主自己的管道（常驻拍的钟、控制端口的分派、收尾）从这里取它，
    //  口外没有第二个地方把它交出去。
    mmdm::session::AppSession &session();
    mmdm::SessionLender &session_lender();
    explicit AppSessionHost(mmdm::session::HostFacts session_facts);
    friend AppSessionHost &the_host_of_this_run(mmdm::session::HostFacts session_facts);
    AppSessionHost(const AppSessionHost &) = delete;
    AppSessionHost &operator=(const AppSessionHost &) = delete;
    AppSessionHost(AppSessionHost &&) = delete;
    AppSessionHost &operator=(AppSessionHost &&) = delete;

    //   这台宿主是派生存储唯一的主人：它在会话之前出生、在会话之后消失，换一份项目也不换它。
    mmdm::session::DerivedStore derived_;
    //   手里那一张画面同样归宿主：常驻拍把它交给控件，一次装配往这里落，"交给控件了没有"也在这一格。
    mmdm::session::AppPictureInHand the_picture_;
    //   上一句判词也归宿主：跨调用留住的那几格与"内层调用落下了没有"那个号都在这一处。
    mmdm::session::AppVerdict verdict_;
    mmdm::session::AppSession session_;
    mmdm::session::FileDialogAnswers answers_;
    std::unique_ptr<HostSessionLender> session_lender_;
    //   检查点那条监听者：它在借条源造好之后、窗口注册之前来，于是它是口上最先听见的那一个。
    CheckpointOnScopeClose checkpoint_;
    std::unique_ptr<ControlPort> port_;
    std::unique_ptr<mmdm::session::OffscreenSession> offscreen_;
};

//   The host this run stands on: the first asking makes it with that asking's facts and every asking after gets
//   that same one, so a run has one host and asking for a host cannot leave a second one behind.
AppSessionHost &the_host_of_this_run(mmdm::session::HostFacts session_facts);

static_assert(!std::is_copy_constructible<AppSessionHost>::value,
              "a host cannot be copied: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_constructible<AppSessionHost>::value,
              "a host cannot be moved: moving it would leave a second object behind");
static_assert(!std::is_copy_assignable<AppSessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_assignable<AppSessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");

}
}
