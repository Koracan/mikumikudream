#include "session/app_session.h"

namespace {

const char *const kProfileDefault = mmdm::session::kAppSessionProfileDefault;

}

void witness_whitelist_header() {
    static_cast<void>(kProfileDefault);
}
