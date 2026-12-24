#include "cli/script_entry.h"

#include "core/text_builder.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "operators/answer.h"
#include "runtime/process_log.h"

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

int run_a_script(const std::vector<std::string> &args) {
    const ScriptArguments named = script_this_line_names(args);
    if (!named.problem.empty()) {
        ProcessLog::instance().note_front_problem(
            TextBuilder().literal(named.problem).literal("; nothing was done").take());
        return operators::kRefused;
    }
    host::SessionHost host{false};
    host::NoWindowFront front{host};
    return front.run_script(named);
}

}
}
