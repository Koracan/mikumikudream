#include "control/host_session_access.h"

namespace mmdm {

mmdm::InteractionContext &HostSessionAccess::borrow_interaction_context(const std::string &operator_name) {
    return session_.borrow_interaction_context(operator_name, the_site_of_this_run(), surface_, gesture_);
}

}
