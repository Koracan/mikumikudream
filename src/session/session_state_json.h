#pragma once

#include "operators/operator_call.h"
#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

std::string session_state_json(const AppState &state, const std::string &surface, const AppEvidence *evidence = nullptr,
                               const AppAppearance *appearance = nullptr, const AppDigest *digest = nullptr,
                               const AppIkGraph *ik_graph = nullptr, const AppControllerValue *controller = nullptr,
                               const SessionModelUsage *model_usage = nullptr);

std::string session_state_json(const AppSession &session, const std::string &surface,
                               const AppEvidence *evidence = nullptr, const AppAppearance *appearance = nullptr,
                               const AppDigest *digest = nullptr, const AppIkGraph *ik_graph = nullptr,
                               const AppControllerValue *controller = nullptr,
                               const SessionModelUsage *model_usage = nullptr);

//  这一份状态自己的答案：那个类型加上它序列化出来的那一份文本。
OperatorAnswer state_answer(const AppSession &session, const std::string &surface);

//  一份状态自己的那一句（状态行读它）：答案那一格与这一句由 describe_state 一处写。
std::string state_text_of(const AppState &state);

}
}
