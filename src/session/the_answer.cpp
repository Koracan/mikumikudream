#include "session/the_answer.h"

#include "session/app_session.h"

#include <utility>

#include "session/app_session_internal.h"

namespace mmdm {
namespace session {

AppOutcome begin(const char *command, const std::string &action) {
    AppOutcome outcome;
    outcome.command = command;
    outcome.action = action.empty() ? std::string(command) : action;
    return outcome;
}

AppOutcome finish(AppOutcome outcome, const AppState &state, AppVerdict &verdict) {
    //  一条命令的答案在这里画出来：这一次的读数、那一行日志，最后是宿主那一格"上一句判词"。
    outcome.state = state;
    outcome.log_line = std::string(outcome.ok ? "[OK]" : "[FAIL]") + " " + outcome.command + ": " + outcome.message +
                       " | " + app_session_detail::describe_state(outcome.state);
    verdict.generation += 1;
    verdict.notes = outcome.notes;
    verdict.product_summary = outcome.product_summary;
    verdict.export_progress = outcome.export_progress;
    verdict.file_path = outcome.file_path;
    verdict.file_source = outcome.file_source;
    verdict.file_from_queue = outcome.file_from_queue;
    verdict.log_line = outcome.log_line;
    verdict.status = outcome.status;
    verdict.message = outcome.message;
    verdict.help_kind = outcome.help_kind;
    verdict.help_payload = outcome.help_payload;
    verdict.view_nav = outcome.view_nav;
    return outcome;
}

}
}
