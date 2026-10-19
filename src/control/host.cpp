#include "control/host.h"

#include "control/control_port.h"
#include "control/host_session_access.h"

#include <utility>

namespace mmdm {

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
    port_->use_the_session(session_);
    port_->use_the_session_access(*session_access_);
}

SessionHost::~SessionHost() = default;

mmdm::gui::AppSession& SessionHost::session() { return session_; }

ControlPort& SessionHost::port() { return *port_; }

mmdm::SessionAccess& SessionHost::session_access() { return *session_access_; }

void SessionHost::attach_the_view(HostView& view)
{
    session_access_->attach_the_view(&view);
    port_->attach_the_view(view);
}

}
