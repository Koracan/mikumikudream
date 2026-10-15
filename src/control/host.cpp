#include "control/host.h"

#include "control/control_port.h"          // 端口核心：要完整类型（这里持有它）
#include "control/host_session_access.h"   // 宿主那一侧那份会话访问（要完整类型：这里持有它）

#include <utility>

namespace mmdm {

//   唯一的那一台宿主：函数局部的 static 由语言保证只构造一次，而构造函数私有 + 拷贝 / 移动都删了
//   （见头文件那一段），所以这里也是**唯一**的构造点。
SessionHost& SessionHost::the_one(mmdm::gui::HostFacts session_facts)
{
    static SessionHost the_host(std::move(session_facts));
    return the_host;
}

SessionHost::SessionHost(mmdm::gui::HostFacts session_facts)
    : session_(std::move(session_facts)),
      session_access_(new HostSessionAccess(session_)),
      port_(new ControlPort())
{
    //   会话归**宿主**持有：这一条端口只借它（构造它的这一刻交一次）。
    port_->use_the_session(session_);
    //   脚本那条路借的那句会话访问也归宿主给：它与会话同一刻交进端口。视图不再交这一份
    //   —— 窗口那一跑里它只把界面层那两条（问一句 / 要一个路径）转发给接上来的视图。
    port_->use_the_session_access(*session_access_);
}

SessionHost::~SessionHost() = default;

mmdm::gui::AppSession& SessionHost::session() { return session_; }

ControlPort& SessionHost::port() { return *port_; }

mmdm::SessionAccess& SessionHost::session_access() { return *session_access_; }

void SessionHost::attach_the_view(HostView& view)
{
    //   视图接上：界面层那几样（问一句 / 把会话显示出来 / 两条按需读数 / 前端口记录）从此问它，
    //   而脚本那条路借的会话访问仍然是宿主给的这一份（它只是把问一句那两条转给视图）。
    //   两条缝都在**排水开始之前**接上：那之后取件流水与答案组装才有这些可问。
    session_access_->attach_the_view(&view);
    port_->attach_the_view(view);
}

}  // namespace mmdm
