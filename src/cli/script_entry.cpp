#include "cli/script_entry.h"

#include "core/log_line.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "operators/answer.h"
#include "operators/door.h"
#include "session/session.h"

#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace cli {

int run_a_script(const std::vector<std::string> &args) {
    if (args.empty()) {
        std::cerr
            << log_line(
                   LogLevel::Fail,
                   "python needs a script path: python <script.py|-> [-- args...] ('-' reads the script from stdin)")
            << "\n";
        return operators::kRefused;
    }
    const std::string script = args.front();
    std::size_t from = 1;
    if (from < args.size()) {
        if (args[from] != "--") {
            std::cerr << log_line(LogLevel::Fail,
                                  "python: '" + args[from] +
                                      "' is not an argument of this gesture; a script's own arguments go after '--'")
                      << "\n";
            return operators::kRefused;
        }
        ++from;
    }
    const std::vector<std::string> script_args(
        args.begin() + static_cast<std::vector<std::string>::difference_type>(from), args.end());

    //   The session a script of its own stands on: one born empty, and no second one behind it.
    host::SessionHost host{false};
    //   A command this run calls stands on that same session, and says its failure where a run with no window says
    //   everything else. It is registered here rather than at the first command, because the first command may arrive
    //   when no script scope is open any more.
    const host::NoWindowFront front{host};
    //   One script is one outermost scope: the calls it makes are its steps, and the checkpoint is pushed once when it
    //   closes. The scope is what names the session those calls land on, so the module never holds one.
    const operators::OperatorDoor::ScriptScope scope = host.open_a_script_scope();
    return run_python_script(script, script_args);
}

}
}
