#pragma once

//   **宿主**：持有活会话、控制端口与那条**串行队列**的那一个东西，连同它的两条缝
//   （**视图**与**排水口**）。
//
//   一个进程里**至多一台**宿主 —— 这件事是**类型**上的事实，不是靠纪律（机制写在下面 SessionHost
//   那一段里）。窗口那一跑是宿主，窗口自己**附着**在它上面当一个视图；命令行点明"起会话"之后起的
//   那个后台进程将来也是宿主，两处持有的是**同一个 class**（同一个 SessionHost、同一个 port）。
//
//   为什么这几样住在一个不链 Qt 的库里（src/control）：分层不依赖由**库图**说 ——
//   "端口可以不装会话、会话可以没有端口"这两句只有两个库能同时说清。所以这一份里一格 Qt 头都没有、
//   一格界面层的头都没有：
//     * 窗口那几样读数（活控件 / 模态 / 会话读数今天那份渲染）、那一处"把会话画出去"、界面层那一层
//       给脚本的两条能力（问一句 / 要一个路径）与前端记录由**视图**交进来（HostView，界面层自己
//       声明与实现）；
//     * 脚本那条路借的那句**会话访问**由**宿主**自己给出（HostSessionAccess，见
//       control/host_session_access.h）：它碰的是会话自己那些东西，视图不再交这一份；
//     * "什么时候把队列里那条请求跑掉"由**排水口**交进来（HostDrain：窗口宿主接在窗口线程的
//       定时器上，命令行宿主接在自己的主循环上）。
//   于是端口核心既不认得窗口，也不认得定时器。

#include "operators/registry.h"    // CallStatus / Params / OperatorResult：视图那一格跑算子用
#include "session/app_session.h"   // 宿主持有的那一份活会话（AppSession）与它的 HostFacts

#include <memory>
#include <string>
#include <type_traits>
#include <vector>

namespace mmdm {

class ControlPort;    // 端口核心（control/control_port.h）：线 / 队列 / 信封 / 控制类 / 派发
class SessionAccess;  // 脚本那条路的会话访问那一层接口（cli/embedded_python.h）
struct UiAskAnswer;   // "问一句 / 要一个路径"的那一份答复（cli/embedded_python.h）
class HostSessionAccess;  // 宿主给出的那一份会话访问（control/host_session_access.h）

// ---- 「视图」：附着在宿主上的**窗口那一半**（界面层声明与实现）----
//
//   端口核心只经这几条问它，所以它不认得 MainWindow，也不认得 Qt。每一格都是**窗口线程**上才
//   取得到的东西，加上那一处"把会话画出去"。没有视图的宿主（命令行那一台）不接它：它答的东西里
//   本来就没有窗口那几块（"本宿主服务哪些请求"由端口那一侧说出来，那是无窗口宿主的事）。
class HostView {
public:
    virtual ~HostView() = default;

    //   答案里「state」那一块（会话读数）。**渲染**住在共享那一半（session/session_state_json.h）：
    //   视图这一条只负责把**它自己那两格**交出去（有没有真窗口、它自称的 surface），因为那两格是
    //   "谁在问"的事，不是"这一份长什么样"的事。会话里没有窗口这个概念那一步收掉的是 has_window
    //   **那一格**，不是这条缝。
    virtual std::string session_state_json() = 0;

    //   窗口读数那一块（宽高 / 取件计数 / 模态 / 状态栏那两格：**活控件读数**，不是缓存的一份）：
    //   只有界面层拿得到。它是一块**按需**的读数 —— 只有点名问它的那条请求才带，所以端口核心
    //   只在那一处问它一次（不是每条答案都问）。
    virtual std::string window_readings_json(long long polls, long long served, long long dropped,
                                             bool modal) = 0;

    //   此刻有没有模态挡着：从**活控件树**上现算一次。为什么不是光问 activeModalWidget()：offscreen
    //   下没有真的激活，那个函数会答 nullptr，于是无头下这一档会被绕过去。**只有窗口线程**碰控件树。
    virtual bool modal_is_up() = 0;

    //   活控件读数那一块（**按需**：只有点名问它的那条请求才带）：视口与时间轴面板自己那一份。
    virtual std::string live_widgets_json() = 0;

    //   这一次执行里**有人点名要了外观** ⇒ 窗口跟着会话走。窗口上"显示会话此刻的样子"只有一处
    //   （MainWindow::show_the_session_now），视图只在**点名了**的那条请求上走它。
    virtual void show_the_session_now() = 0;

    //   界面层那一层给脚本的两条能力（问一句 / 要一个路径）：答复由**这一层**喂（答案队列 / 真
    //   对话框），宿主那一份会话访问只把问法转过来。答案的形状是执行器那一侧那一份（UiAskAnswer）：
    //   它说的就是"答复 / 拒绝 + 要原样打出来的那几行"，这一层不另立一种形状。
    virtual void ask_choice(const std::string& question, const std::vector<std::string>& options,
                            mmdm::UiAskAnswer* answer) = 0;
    virtual void ask_path(const std::string& kind, mmdm::UiAskAnswer* answer) = 0;
    //   这一段脚本刚刚跑过的那条名字**点名要了外观**吗：判定"哪几条"与那一位都住前端记录这一侧
    //   （那一位同时也是"把窗口交出去"那条收尾读的那一位），所以它仍由视图记、端口那条收尾问视图。
    virtual void the_script_named(const std::string& operator_name) = 0;
    //   这一次执行点名要过外观、而窗口还没被交过没有（读走即清）。
    virtual bool take_the_naming() = 0;

    //   在这个前端上跑一条 invoke 算子：窗口那一台上这一次调用**要经窗口自己那一份会话访问**
    //   （窗口自己的那两件杂务在那里：跑之前交像素、跑完问那一拍）。没有视图的宿主上这条缝
    //   用不到（那一台走的是会话访问的默认那一份）。
    virtual mmdm::CallStatus run_the_operator(const std::string& operator_name,
                                              const mmdm::Params& params,
                                              mmdm::OperatorResult& out, std::string* problem) = 0;
};

// ---- 排水口：**唯一**一处声明 ----
//
//   「谁跑队列里那条请求」：由宿主的节拍叫**串行队列**那一侧（QueueDrainer）。每台宿主各实现一份
//   HostDrain：窗口宿主把它接在窗口线程的定时器上（每 control_port_poll_interval_ms() 一拍），
//   命令行宿主接在它自己的主循环上。两处宿主**不各写一份排水**：那份取件流水只有 QueueDrainer
//   那一侧（端口核心）里的一份。

//   串行队列那一侧（端口核心实现它：**那一份**取件流水，两处宿主共用）。
class QueueDrainer {
public:
    virtual ~QueueDrainer() = default;
    //   一次排水：线那一层判定好的具名拒绝先答掉（它们什么都不执行）；正在跑的那条没完 ⇒ 谁都不取；
    //   模态挡着 ⇒ 不取要执行的；否则从队列头取一条执行（**一次一条**、按到达顺序）。
    virtual void drain_once() = 0;
};

//   宿主那一侧（谁、在**哪条线程**上、按**什么节拍**）。
class HostDrain {
public:
    virtual ~HostDrain() = default;
    //   起停这条取件流水。实现里只该有一件事：把自己那条线程上的节拍接到 queue.drain_once() 上。
    virtual void begin(QueueDrainer& queue) = 0;
    virtual void end() = 0;
};

// ---- 宿主本体 ----
//
//   「一个进程里至多一台」是**类型**上的事实，不是一句纪律：
//     ① 构造函数**私有** ⇒ 除了本类自己的成员函数，谁也写不出 `SessionHost host;`（第二台没有
//        可用的构造点）；
//     ② 拷贝 / 移动的构造与赋值**四个都删了** ⇒ 从 the_one() 拿到的那个引用复制不出第二台
//        （下面四条 static_assert 把这件事钉在类型上：它不是靠纪律守出来的）；
//     ③ 唯一的构造点是 the_one() 里那个**函数局部的 static** —— 语言保证它只构造一次（C++11 起
//        连初始化都是线程安全的），所以想要第二台也没有第二个构造点。
//   第二台因此**建不出来**：the_one() 第二次进来拿到的还是同一个对象（同一个地址）。
class SessionHost {
public:
    //   唯一的那一台。第一次调用把宿主构造起来（会话那几样界面层读数就在这一刻交进去，它们与
    //   窗口那一侧的平台名同进同出）；之后的调用只是把同一台拿回去（那一份构造参数不再读）。
    static SessionHost& the_one(mmdm::gui::HostFacts session_facts);

    //   与宿主同生的那一份活会话：**宿主持有它**，窗口手里只有它的一个引用。
    mmdm::gui::AppSession& session();
    //   控制端口核心（线 / 队列 / 信封 / 控制类 / 派发），连同那条串行队列。
    ControlPort& port();
    //   脚本那条路借的那句**会话访问**：宿主给出它（解释器绑的就是它，算子那条 invoke 路也从它借
    //   上下文），所以两台宿主上"这一段 Python 看得见哪个会话"只有这一个答案 —— 视图不交这一份。
    //   窗口那一跑里它把界面层那两条（问一句 / 要一个路径）转发给接上来的视图；没有视图的宿主上
    //   那两条各给一句具名拒绝，别的都一样。
    mmdm::SessionAccess& session_access();
    //   视图附着上来（窗口那一跑在自己的窗口造好之后接一次）：界面层那几样从此问它，而**会话访问**
    //   仍然是宿主给的这一份。没有视图的宿主照样有会话、端口与会话访问。
    void attach_the_view(HostView& view);

    ~SessionHost();

private:
    explicit SessionHost(mmdm::gui::HostFacts session_facts);
    SessionHost(const SessionHost&) = delete;
    SessionHost& operator=(const SessionHost&) = delete;
    SessionHost(SessionHost&&) = delete;
    SessionHost& operator=(SessionHost&&) = delete;

    mmdm::gui::AppSession session_;
    //   下面这一份借的是上面那个会话（声明顺序就是析构顺序的反面）。
    std::unique_ptr<HostSessionAccess> session_access_;
    std::unique_ptr<ControlPort> port_;
};

static_assert(!std::is_copy_constructible<SessionHost>::value,
              "a host cannot be copied: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_constructible<SessionHost>::value,
              "a host cannot be moved: moving it would leave a second object behind");
static_assert(!std::is_copy_assignable<SessionHost>::value,
              "a host cannot be assigned: at most one per process, so a copy would be a second one");
static_assert(!std::is_move_assignable<SessionHost>::value,
              "a host cannot be assigned: moving it would leave a second object behind");

}  // namespace mmdm
