#pragma once

#include "operators_next/answer.h"

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

//   The module this front end's interpreter embeds: one entry per name a script may reach, and one row per refusal it
//   may raise. The table is this front end's because this front end is the one whose door the module calls.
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
}
