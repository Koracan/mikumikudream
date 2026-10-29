#pragma once

#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace gui {

std::string session_state_json(const AppSession &session, const std::string &surface,
                               const AppEvidence *evidence = nullptr, const AppAppearance *appearance = nullptr,
                               const AppDigest *digest = nullptr, const AppIkGraph *ik_graph = nullptr,
                               const AppControllerValue *controller = nullptr,
                               const mmdm::SessionModelUsage *model_usage = nullptr);

}
}
