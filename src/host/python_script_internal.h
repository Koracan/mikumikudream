#ifndef MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H
#define MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H

#include "host/python_script.h"

#include <string>
#include <vector>

namespace mmdm {

std::string register_python_modules();
bool import_python_package();

template <class Run> ScriptReport in_script_scope(CommandFront &front, Run run) {
    const auto scope = front.open_a_scope();
    ScriptReport report = run();
    if (scope && !report.more && !the_run_completed(report))
        scope->it_failed(why_the_run_did_not_complete(report));
    return report;
}

//  The script tree and the plugin root of this run: the loader imports a plugin by the name of its directory, and a
//  script anywhere reads the library and the groups beside it like the scripts that live there. One interpreter gets
//  the entries once.
void program_directories_on_path();

}

#endif
