#pragma once

#include "session/digest_sources.h"
#include "operators/interaction_context.h"

#include <string>

namespace mmdm {
namespace gui {

class AppSession;
class TimelineSession;

void borrow_session_for_operator(const std::string& operator_name, TimelineSession* session,
                                 InteractionContext* ctx);

class SessionBorrow {
public:
    SessionBorrow(AppSession* session, mmdm::HostMarker* host, std::string surface);

    mmdm::InteractionContext& borrow(const std::string& operator_name);

private:
    AppSession* session_ = nullptr;
    mmdm::HostMarker* host_ = nullptr;
    std::string surface_;
    AppSessionDigests digests_;
    mmdm::BoneSelection selection_;
    mmdm::InteractionContext ctx_;
};

}
}
