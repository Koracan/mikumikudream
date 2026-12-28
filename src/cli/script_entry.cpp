import mmdm.gizmo;
import mmdm.host;
import mmdm.operators;
import mmdm.runtime;
import mmdm.session;

import mmdm.text;
#include "cli/script_entry.h"

#include "host/python_script.h"
import mmdm.operator_base;

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

int run_a_script(const std::string &script, const std::vector<std::string> &script_args) {
    const ScriptArguments named{script, script_args};
    host::SessionHost host{false};
    host::NoWindowFront front{host};
    return front.run_script(named);
}

}
}
