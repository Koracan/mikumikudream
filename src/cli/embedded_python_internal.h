#ifndef MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H
#define MMDM_CLI_EMBEDDED_PYTHON_INTERNAL_H

#include "cli/embedded_python.h"

namespace mmdm {

extern SessionAccess *g_session_access;

extern PyObject *g_refusal_types;

PyObject *PyInit_mmdm();

//  命名空间预置的那一格：result 是每一条请求自己的空对象，所以每次都要一个新 dict，不是一份共用的。
bool preset_result_global(PyObject *globals);

}

#endif
