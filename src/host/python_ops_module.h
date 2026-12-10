#pragma once

#include <Python.h>

namespace mmdm {

//   mmdm.ops: one function object per operator the registry carries, made when mmdm is initialized, so the table is the
//   only place an operator's name, its parameters and its docstring are written. Answers whether the module was built
//   and attached; on false a Python error is already set.
bool install_ops_module(PyObject *mmdm_module);

}
