#ifndef MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H
#define MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H

#include "host/python_script.h"

#include <string>
#include <vector>

namespace mmdm {

std::string register_python_modules();
bool import_python_package();

//  The cell the namespace starts with: result is a fresh empty object for every request, so it is a new dict each time
//  and never one shared one.
bool preset_result_global(PyObject *globals);

//  The script tree and the plugin root of this run: the loader imports a plugin by the name of its directory, and a
//  script anywhere reads the library and the groups beside it like the scripts that live there. One interpreter gets
//  the entries once.
void program_directories_on_path();

}

#endif
