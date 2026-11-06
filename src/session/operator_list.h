#pragma once

#include <functional>
#include <string>
#include <vector>

#include "operators/registry.h"
#include "session/session_decls.h"

namespace mmdm {
namespace session {

std::vector<Operator> session_operators();

//  这一跑打开会话时用的那一份声明与它点名的档位：两条各有自己的实现，不是声明表里的会话动作。
Operator make_open_session_operator();
Operator make_set_profile_operator();

OperatorResult invoke_the_session_row(const SessionDecl &row, const Params &params, ReadingContext &ctx);

std::function<std::string(const Params &, const InteractionContext &)>
the_session_row_context_rule(const SessionDecl &row);

} // namespace session
}
