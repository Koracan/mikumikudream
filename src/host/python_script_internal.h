#ifndef MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H
#define MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H

#include "host/python_script.h"

#include <string>
#include <vector>

namespace mmdm {

extern PyObject *g_refusal_types;

PyObject *PyInit_mmdm();

//  The cell the namespace starts with: result is a fresh empty object for every request, so it is a new dict each time
//  and never one shared one.
bool preset_result_global(PyObject *globals);

//  The script tree and the plugin root of this run: the loader imports a plugin by the name of its directory, and a
//  script anywhere reads the library and the groups beside it like the scripts that live there. One interpreter gets
//  the entries once.
void program_directories_on_path();

//  The one script tree this run reads: python_scripts/ beside the executable, which travels with the package.
std::vector<std::string> program_script_directories();

//  The library's home: one mmdm/ beside that python_scripts directory, so import mmdm.i18n and from mmdm import
//  dialogs resolve the way every other module of this program does.
void give_mmdm_its_path(PyObject *module);

}

#endif
