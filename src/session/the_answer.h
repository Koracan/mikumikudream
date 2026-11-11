#pragma once

#include "session/app_state.h"

#include <string>

namespace mmdm {
namespace session {

struct AppOutcome;
struct AppVerdict;

//   一条答案的两头，落在会话之上：头只写命令与它这一次的名字，收尾收这一次的读数（一次公开读数由调用者
//   交进来）、把那一行日志画出来，并把宿主那一格"上一句判词"写上。会话不在任何一头的签名里。
AppOutcome begin(const char *command, const std::string &action);
AppOutcome finish(AppOutcome outcome, const AppState &state, AppVerdict &verdict);

}
}
