#include "cli/script_entry.h"

#include "core/log_line.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "operators/answer.h"

#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace cli {

int run_a_script(const std::vector<std::string> &args) {
    const ScriptArguments named = script_this_line_names(args);
    if (!named.problem.empty()) {
        std::cerr << log_line(LogLevel::Fail, named.problem) << "\n";
        return operators::kRefused;
    }
    host::SessionHost host{false};
    host::NoWindowFront front{host};
    return front.run_script(named);
}

}
}
