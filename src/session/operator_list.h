#pragma once

#include <functional>
#include <string>
#include <vector>

#include "operators/registry.h"
#include "session/session_decls.h"

namespace mmdm {
namespace session {

std::vector<Operator> session_operators();

OperatorResult invoke_the_session_row(const SessionDecl &row, const Params &params, ReadingContext &ctx);

class AppSession;

//  行模型那条读数的答案本身：窗口的时间视图与结构视图读的是这一份（不是它们各自再问一遍会话）。
OperatorAnswer row_model_answer(const AppSession &session);

std::function<std::string(const Params &, const InteractionContext &)>
the_session_row_context_rule(const SessionDecl &row);

} // namespace session
}
