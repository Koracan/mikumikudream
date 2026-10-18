#pragma once

//   脚本那条路借的那句**会话访问**（解释器绑它、算子那条 invoke 路也从它借上下文）在**宿主**
//   这一侧的那一份实现：它碰的都是会话自己的东西（会话账、会话自己那条借条），而界面层那一半
//   （问一句 / 要一个路径）由**视图**经 HostView 那条不链 Qt 的缝交进来 —— 没有视图的宿主上那两条
//   各给一句具名拒绝。
//
//   为什么这一份住这里（宿主那一侧的库）：会话访问的持有者是**宿主**，不是窗口那一个前端 —— 于是
//   "这一段 Python 看得见哪个会话"对两台宿主只有一个答案，而这份实现所在的翻译单元一个 Qt 头都不带、
//   一格界面层的头都不 include（那一层那两样只经 HostView 那两条缝要）。视图自己也因此不再交会话
//   访问本身：它只交界面层那几样（问一句、把会话显示出来、两条按需读数、前端口记录）。

#include "cli/embedded_python.h"   // SessionAccess / UiAskAnswer：这一份实现的接口
#include "control/host.h"          // HostView：界面层那一半那两条缝
#include "session/app_session.h"   // 宿主持有的那一份活会话

#include <string>
#include <vector>

namespace mmdm {

class HostSessionAccess final : public mmdm::SessionAccess {
public:
    explicit HostSessionAccess(mmdm::gui::AppSession& session) : session_(session) {}

    //   视图接上（界面层那一半从此问它）；没有视图的宿主不接它。
    void attach_the_view(HostView* view) { view_ = view; }

    //   会话自己那本账（只追加）：控制端口 run 答案里那一段切片读的就是它。
    std::vector<std::string> session_account() const override;
    //   这一段脚本跑了这条名字：判定"哪几条点名要外观"与那一位都住**前端记录**那一侧，所以它转给
    //   视图；没有视图的宿主上没有人要看那一份外观。
    void the_script_named(const std::string& operator_name) override;
    //   一次算子调用借的那份上下文：摆在里面的每一格只有一处代码（会话自己那条借条），宿主这一侧
    //   因此不另摆一份。
    void borrow_interaction_context(const std::string& operator_name,
                                    mmdm::InteractionContext* context) override;
    //   跑一条 invoke 算子：接上视图的那一台上**经视图**走（窗口自己的那两件杂务只有它做得了）；
    //   没有视图的那一台上就是默认那一条路（借会话那条借条 + 那一处 call_operator）。
    mmdm::CallStatus run_the_operator(const std::string& operator_name, const mmdm::Params& params,
                                      mmdm::OperatorResult& out, std::string* problem) override;

    //   界面层那一层给脚本的两条能力：答复由视图给（答案队列 / 真对话框）。没有视图的宿主上那两条
    //   各给一句**具名拒绝**（说的就是这个事实：这一台没有那一层），而不是一个看起来成功的读数。
    mmdm::UiAskAnswer ask_choice(const std::string& question,
                                 const std::vector<std::string>& options) override;
    mmdm::UiAskAnswer ask_path(const std::string& kind) override;

private:
    mmdm::gui::AppSession& session_;
    HostView* view_ = nullptr;
};

}  // namespace mmdm
