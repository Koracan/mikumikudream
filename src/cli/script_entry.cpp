import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

import mmdm.text;
#include "cli/script_entry.h"

#include "host/python_script.h"
#include "host/session_host.h"
import mmdm.operator_base;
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
