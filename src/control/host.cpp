#include "control/host.h"

#include "control/control_port.h"   // 端口核心：要完整类型（这里持有它）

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
    : session_(std::move(session_facts)), port_(new ControlPort())
{
    //   会话归**宿主**持有：这一条端口只借它（构造它的这一刻交一次）。
    port_->use_the_session(session_);
}

SessionHost::~SessionHost() = default;

mmdm::gui::AppSession& SessionHost::session() { return session_; }

ControlPort& SessionHost::port() { return *port_; }

void SessionHost::attach_the_view(HostView& view) { port_->attach_the_view(view); }

}  // namespace mmdm
