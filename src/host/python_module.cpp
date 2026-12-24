import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "host/python_module.h"

#include "host/python_ops_module.h"
#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <cstdio>
#include <memory>
#include <string>
#include <vector>

import mmdm.operators;
#include "runtime/process_log.h"

#include <Python.h>

namespace mmdm {

//   A call that threw: no C++ exception may cross a CPython frame, so what it said becomes a Python exception here.
//   The layer it ran in was already doomed at the door, so this translation hands the failure on and decides nothing.
const char kGoingToBeRolledBack[] = "; the layer it ran in is going to be rolled back";

void raise_a_throw(const std::string &said, PyObject *type) {
    TextBuilder what;
    what.literal("this call threw");
    if (!said.empty())
        what.literal(": ").literal(said);
    what.literal(kGoingToBeRolledBack);
    PyErr_SetString(type, what.take().c_str());
}

namespace {

const char kACommandScope[] = "mmdm.a_held_step";

void close_a_command_scope(PyObject *held) {
    void *scope = PyCapsule_GetPointer(held, kACommandScope);
    if (scope == nullptr) {
        PyErr_Clear();
        return;
    }
    delete static_cast<operators::Scope *>(scope);
}

//   One command's scope, held by the object this answers with: the scope closes when that object is let go, so nothing
//   on the Python side has to remember to close it. None is a scope this command joined, and letting go of it closes
//   nothing.
PyObject *a_held_scope(std::unique_ptr<operators::Scope> scope) {
    if (scope == nullptr)
        Py_RETURN_NONE;
    operators::Scope *held = scope.release();
    PyObject *capsule = PyCapsule_New(held, kACommandScope, close_a_command_scope);
    if (capsule == nullptr)
        delete held;
    return capsule;
}

PyObject *py_open_a_scope(PyObject *, PyObject *) {
    CommandFront *front = the_command_front();
    if (front == nullptr) {
        PyErr_SetString(PyExc_RuntimeError,
                        "mmdm.callback(): this run has no front end, so nothing names the session a callback would"
                        " open a step on; nothing was done");
        return nullptr;
    }
    return a_held_scope(front->open_a_scope());
}

//   One command's layer, closed where the command left it: a command that raised is a layer that failed, and the
//   reason is the fact this side has rather than a sentence read back out of the failure. None is a command that joined
//   a layer somebody else opened, and a joiner has no verdict to write: the object it joined stands as it was.
PyObject *py_close_a_scope(PyObject *, PyObject *args) {
    PyObject *held = nullptr;
    int raised = 0;
    if (!PyArg_ParseTuple(args, "Op:_close_a_scope", &held, &raised))
        return nullptr;
    void *scope = held == Py_None ? nullptr : PyCapsule_GetPointer(held, kACommandScope);
    if (scope == nullptr) {
        PyErr_Clear();
        Py_RETURN_NONE;
    }
    if (raised != 0)
        static_cast<operators::Scope *>(scope)->it_failed("a command raised an exception and did not return");
    Py_RETURN_NONE;
}

PyObject *py_report_a_command_failure(PyObject *, PyObject *failure) {
    if (!PyExceptionInstance_Check(failure)) {
        PyErr_SetString(PyExc_TypeError, "_report_a_command_failure(failure): the argument must be an exception");
        return nullptr;
    }
    const CommandFailure said = failure_of_a_command(failure);
    if (!said.traceback.empty()) {
        std::fwrite(said.traceback.data(), 1, said.traceback.size(), stderr);
        std::fflush(stderr);
    }
    ProcessLog::instance().note_script_command_failed(said.line);
    if (CommandFront *front = the_command_front()) {
        front->command_failed(said.line);
    }
    Py_RETURN_NONE;
}

PyMethodDef kMethods[] = {
    {"_open_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_open_a_scope)), METH_NOARGS,
     "_open_a_scope() -> a scope held until the answer is let go"},
    {"_close_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_close_a_scope)), METH_VARARGS,
     "_close_a_scope(held, raised) -> None: one command's layer, failed when the command raised"},
    {"_report_a_command_failure",
     reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_report_a_command_failure)), METH_O,
     "_report_a_command_failure(failure) -> None: one failed command, said where this front end says it"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT, "_mmdm", nullptr, -1, kMethods, nullptr, nullptr, nullptr, nullptr,
};

PyObject *PyInit__mmdm() {
    PyObject *module = PyModule_Create(&kModuleDef);
    if (module == nullptr)
        return nullptr;
    if (!install_ops_module(module)) {
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}

}

std::string register_python_modules() {
    if (PyImport_AppendInittab(kModuleDef.m_name, PyInit__mmdm) != 0)
        return "cannot register the embedded _mmdm module";
    return {};
}

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"ops", true, "one function per operator this build registers"},
        {"callback", true, "wrap one function something else calls later, and report its failure once"},
    };
    return table;
}

const std::vector<PythonRefusalDecl> &python_module_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        {"OperatorError", "RuntimeError", "the operator took the call and judged no: it answered that it did nothing"},
    };
    return table;
}

const char *python_module_name() { return "mmdm"; }

}
