#ifndef MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H
#define MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H

#include "cli/embedded_python.h"

namespace mmdm {

extern SessionAccess *g_session_access;

extern PyObject *g_refusal_types;

PyObject *PyInit_mmdm();

}

#endif
