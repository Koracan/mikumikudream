#pragma once

#include "operators_next/answer.h"

#include <string>
#include <vector>

namespace mmdm {

//   The module a script's interpreter embeds: one entry per name a script may reach, and one row per refusal it may
//   raise. The table is this host layer's because a script rides on a host, and the door it calls is the one its scope
//   opened on that host.
struct PythonEntryDecl {
    std::string name;
    bool needs_context;
    std::string summary;
};
const std::vector<PythonEntryDecl> &python_module_entries();

struct PythonRefusalDecl {
    std::string exception_name;
    std::string base_class;
    operators::CallStatus status;
};
const std::vector<PythonRefusalDecl> &python_module_refusals();

}
