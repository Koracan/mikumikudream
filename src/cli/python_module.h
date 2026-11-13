#pragma once

#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {

//   The module this front end's interpreter embeds: one entry per name a script may reach, and one row per refusal it
//   may raise. The table is the front end's, because the front end is the one whose door the module calls.
struct PythonEntryDecl {
    std::string name;
    bool needs_context;
    std::string summary;
};
const std::vector<PythonEntryDecl> &python_module_entries();

struct PythonRefusalDecl {
    std::string exception_name;
    std::string base_class;
    CallStatus status;
};
const std::vector<PythonRefusalDecl> &python_module_refusals();
const PythonRefusalDecl &python_module_refusal(CallStatus status);

}
