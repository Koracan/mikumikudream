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

//  The script trees and the plugin roots of this run (the data root's, then the program's own), in that order: a script
//  under the data root or from the control port reads the library and the groups beside it like the scripts that live
//  there, and the loader imports a plugin by the name of its directory. One interpreter gets the entries once.
void program_directories_on_path();

//  Where those directories are, in search order: the one list the library's own home is read off as well.
std::vector<std::string> program_script_directories();

//  The library's home: one mmdm/ beside every python_scripts directory of the list above, so import mmdm.i18n and
//  from mmdm import dialogs resolve the way every other module of this program does.
void give_mmdm_its_path(PyObject *module);

}

#endif
