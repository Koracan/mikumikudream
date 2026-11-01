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

std::function<std::string(const Params &, const InteractionContext &)>
the_session_row_context_rule(const SessionDecl &row);

} // namespace session
}
