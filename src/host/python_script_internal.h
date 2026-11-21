#ifndef MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H
#define MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H

#include "host/python_script.h"

namespace mmdm {

extern PyObject *g_refusal_types;

PyObject *PyInit_mmdm();

//  The cell the namespace starts with: result is a fresh empty object for every request, so it is a new dict each time
//  and never one shared one.
bool preset_result_global(PyObject *globals);

//  The app's own script modules (mmdm_i18n, mmdm_dialogs) beside the executable: a script under the data root or from
//  the control port reads them like the scripts that live there, and one interpreter gets the entry once.
void program_script_directory_on_path();

}

#endif
