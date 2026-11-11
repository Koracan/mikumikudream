#pragma once

#include "session/app_state.h"

#include <string>

namespace mmdm {
namespace session {

struct AppOutcome;
struct AppVerdict;
struct GizmoOpResult;

//   一条答案的两头，落在会话之上：头只写命令与它这一次的名字，收尾收这一次的读数（一次公开读数由调用者
//   交进来）、把那一行日志画出来，并把宿主那一格"上一句判词"写上。会话不在任何一头的签名里。
AppOutcome begin(const char *command, const std::string &action);
//   判词那一格可以缺席：库里自己铺的借条（写回缝落一笔写用的）上没有它，而那些借条从不收尾一条调用。
AppOutcome finish(AppOutcome outcome, const AppState &state, AppVerdict *verdict);
//   写回缝交回来的那一批读数落在答案的哪几格：这一次写试过没有、成没有、写的是哪根骨哪一帧。
void fill_edit(AppOutcome *outcome, const GizmoOpResult &result);
//   答案里的数、向量与名字：数是 %.9g，名字带单引号。答案文本是输出的一部分，所以这一处是全树唯一的拼法。
std::string number_text(double value);
std::string vec3_text(const Vec3 &value);
std::string quote(const std::string &text);

}
}
