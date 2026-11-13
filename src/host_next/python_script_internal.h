#ifndef MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H
#define MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H

#include "host_next/python_script.h"

namespace mmdm {

extern PyObject *g_refusal_types;

PyObject *PyInit_mmdm();

//  The cell the namespace starts with: result is a fresh empty object for every request, so it is a new dict each time
//  and never one shared one.
bool preset_result_global(PyObject *globals);

}

#endif
