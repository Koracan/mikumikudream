#include "session/app_session.h"

namespace {

const char *const kProfileDefault = mmdm::gui::kAppSessionProfileDefault;

}

void witness_whitelist_header() {
    static_cast<void>(kProfileDefault);
}
