#include "host/python_module.h"

#include "host/python_ops_module.h"
#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <cstdio>
#include <memory>
#include <string>
#include <vector>

#include "core/text_builder.h"
#include "operators/scope.h"

#include <Python.h>

namespace mmdm {

namespace {

const char kModuleDoc[] =
    "mmdm: the session-side entry to MikuMikuDream operators.\n"
    "\n"
    "mmdm.ops.<name>(**params) -> dict\n"
    "  One function per operator this build registers: the function is named as the operator is,\n"
    "  and takes the parameters the declaration names (a str for text, a bool for switch, a\n"
    "  number or a list of them where it says so). A call that answered hands back what its data\n"
    "  carries, an empty dict when it wrote nothing. A call the operator judged no raises\n"
    "  mmdm.OperatorError with the sentence it said; parameters that do not fit the declaration\n"
    "  raise TypeError, and a name mmdm.ops does not carry raises AttributeError.\n"
    "\n"
    "undo_group() -> a context manager holding one undo step open\n"
    "  The writes made inside it go back together on the first undo. A step opened inside a step is\n"
    "  refused rather than joined.\n"
    "\n"
    "@mmdm.callback\n"
    "  Wraps one function so that it reaches operators wherever it is called: it joins the step\n"
    "  already open, or opens one when there is none, and its failure is said once by the front end\n"
    "  this run has - no exception reaches the caller. This is the wrapper a menu row, a plugin row\n"
    "  and a timer after the script returned each use, and the reason it joins instead of refusing.\n"
    "\n"
    "mmdm.window: the window this run has\n"
    "  toast, toasts, press_key, pointer, console, refresh_widgets, export_popup, viewport_canvas,\n"
    "  port_text and window, plus the questions open_path, save_path, integer and choice. A run\n"
    "  with no window says so on stderr and goes on.\n";

const char kCommandApi[] =
    "import functools as _functools\n"
    "\n"
    "\n"
    "class _Scope:\n"
    "    \"\"\"One callback's door: opened where it is entered, closed where it is left.\"\"\"\n"
    "\n"
    "    __slots__ = (\"_held\",)\n"
    "\n"
    "    def __enter__(self):\n"
    "        self._held = _open_a_scope()\n"
    "\n"
    "    def __exit__(self, kind, value, trace):\n"
    "        held = self._held\n"
    "        self._held = None\n"
    "        _close_a_scope(held, kind is not None)\n"
    "        return False\n"
    "\n"
    "\n"
    "class _UndoGroup:\n"
    "    \"\"\"One undo step: opened where it is entered, closed where it is left.\"\"\"\n"
    "\n"
    "    __slots__ = (\"_held\",)\n"
    "\n"
    "    def __enter__(self):\n"
    "        held = _open_a_new_scope()\n"
    "        if held is None:\n"
    "            raise OperatorError(\n"
    "                \"mmdm.undo_group(): one undo step is already open, so this one opened nothing\"\n"
    "            )\n"
    "        self._held = held\n"
    "\n"
    "    def __exit__(self, kind, value, trace):\n"
    "        held = self._held\n"
    "        self._held = None\n"
    "        _close_a_scope(held, kind is not None)\n"
    "        return False\n"
    "\n"
    "\n"
    "def undo_group():\n"
    "    \"\"\"One undo step, held open for as long as this context manager is.\n"
    "\n"
    "    The calls made inside it land on the session this front end holds, exactly as a\n"
    "    script's do, and the writes inside one step go back together on the first undo.\n"
    "\n"
    "    A step opened inside a step is refused rather than joined, and that is on purpose: the\n"
    "    @mmdm.callback wrapper around one function - the one menu rows and plugin rows use -\n"
    "    joins the step already open, because a menu row, a plugin row and a script's own tail\n"
    "    each stand in one already and it has no choice. A script that writes undo_group() by\n"
    "    hand has one.\n"
    "    \"\"\"\n"
    "    return _UndoGroup()\n"
    "\n"
    "\n"
    "def callback(function):\n"
    "    \"\"\"Run one function in a scope of its own, and say so once if it fails.\n"
    "\n"
    "    The failure is the front end's to show: a refusal in its own bare words, any other\n"
    "    exception as 'failed: ' and its headline with the traceback on stderr. Nothing is\n"
    "    said about a function that returned, and its caller never sees an exception.\n"
    "    \"\"\"\n"
    "    @_functools.wraps(function)\n"
    "    def run(*args, **kwargs):\n"
    "        try:\n"
    "            with _Scope():\n"
    "                return function(*args, **kwargs)\n"
    "        except Exception as failure:\n"
    "            _report_a_command_failure(failure)\n"
    "            return None\n"
    "    return run\n";

}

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

//   A layer nothing joins: None is a layer somebody else has open, and the step this call asked for was not opened.
PyObject *py_open_a_new_scope(PyObject *, PyObject *) {
    CommandFront *front = the_command_front();
    if (front == nullptr) {
        PyErr_SetString(PyExc_RuntimeError,
                        "mmdm.undo_group(): this run has no front end, so nothing names the session a step would be"
                        " opened on; nothing was done");
        return nullptr;
    }
    return a_held_scope(front->open_a_new_scope());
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
    if (CommandFront *front = the_command_front()) {
        front->command_failed(said.line);
    } else {
        std::fprintf(stderr, "%s\n", said.line.c_str());
        std::fflush(stderr);
    }
    Py_RETURN_NONE;
}

PyMethodDef kMethods[] = {
    {"_open_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_open_a_scope)), METH_NOARGS,
     "_open_a_scope() -> a scope held until the answer is let go"},
    {"_open_a_new_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_open_a_new_scope)), METH_NOARGS,
     "_open_a_new_scope() -> a scope nothing joined, or None when one is already open"},
    {"_close_a_scope", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_close_a_scope)), METH_VARARGS,
     "_close_a_scope(held, raised) -> None: one command's layer, failed when the command raised"},
    {"_report_a_command_failure",
     reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_report_a_command_failure)), METH_O,
     "_report_a_command_failure(failure) -> None: one failed command, said where this front end says it"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT, "mmdm", kModuleDoc, -1, kMethods, nullptr, nullptr, nullptr, nullptr,
};

}

PyObject *PyInit_mmdm() {
    PyObject *module = PyModule_Create(&kModuleDef);
    if (module == nullptr)
        return nullptr;
    //  This module is the program's library as well as its one entry: the same name carries the modules under
    //  python_scripts/mmdm, so it is a package from the moment it exists.
    give_mmdm_its_path(module);
    PyObject *module_dict = PyModule_GetDict(module);
    PyObject *defined = PyRun_String(kCommandApi, Py_file_input, module_dict, module_dict);
    if (defined == nullptr) {
        Py_DECREF(module);
        return nullptr;
    }
    Py_DECREF(defined);
    if (!install_ops_module(module)) {
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}

}

namespace mmdm {

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"ops", true, "one function per operator this build registers"},
        {"undo_group", true,
         "hold one undo step open for as long as a block runs, so the writes inside it go back together on one undo"},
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

}

namespace mmdm {

const char *python_module_name() { return "mmdm"; }

}
