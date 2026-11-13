#include "host_next/host_session_lender.h"

namespace mmdm {
namespace host {

mmdm::WritingContext &HostSessionLender::borrow_writing_context(const std::string &operator_name) {
    return session_.borrow_writing_context(operator_name, the_site_of_this_run(), surface_);
}

}
}
