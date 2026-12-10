#include "host/python_module.h"

#include "host/data_sink_python.h"

#include "host/python_ops_module.h"
#include "host/python_params.h"
#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <cstdio>
#include <exception>
#include <string>
#include <vector>

#include "core/text_builder.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/scope.h"

#include <Python.h>

namespace mmdm {

namespace {

PyObject *g_flag_scope_error = nullptr;
PyObject *g_invalid_params_error = nullptr;
PyObject *g_unknown_operator_error = nullptr;
PyObject *g_context_refused_error = nullptr;

}

PyObject *g_refusal_types = nullptr;

namespace {

void raise_refusal(PyObject *type, const std::string &name, const operators::OperatorResult &result);

const char kModuleDoc[] = "mmdm: the session-side entry to MikuMikuDream operators.\n"
                          "\n"
                          "invoke_operator(name, **params) -> dict{'ok', 'data', 'error'}\n"
                          "  Runs one operator on the session this front end holds (a script run by\n"
                          "  'mmdm python' gets a session of its own). A parameter takes the real type its\n"
                          "  declaration names (--api-json reports it per parameter: text / integer /\n"
                          "  number / switch / integers / numbers / curves): a str for text, an int for\n"
                          "  integer, an int or a float for number, a bool for switch, a list or a tuple\n"
                          "  of numbers for integers / numbers, and a dict of channel name to four\n"
                          "  numbers for curves. None means the parameter is not given at all,\n"
                          "  and a value of any other kind is REFUSED by name (InvalidParamsError, rc=2)\n"
                          "  instead of being converted or str()ed into the parameter. Raises\n"
                          "  TypeError/KeyError for a bad call, RuntimeError when the operator reports\n"
                          "  failure; the RuntimeError carries the result dict in .result. REFUSALS (nothing\n"
                          "  was done) are subclasses carrying .exit_code == the CLI's rc for that same\n"
                          "  refusal, with str(exc) being the very [FAIL] line the front end writes and\n"
                          "  .result the same ok=false dict; uncaught, they also exit the script with that\n"
                          "  code:\n"
                          "    FlagScopeError          (RuntimeError) the operator does NOT accept this\n"
                          "                            flag combination (rc=2; core/flag_scope.h)\n"
                          "    InvalidParamsError   (KeyError)     validate_params refused the call\n"
                          "                            (unknown --param / missing required one; rc=2)\n"
                          "    UnknownOperatorError (KeyError)     no operator has that name (rc=2)\n"
                          "    ContextRefusedError  (RuntimeError) the call was refused before it ran:\n"
                          "                            the operator's own rule said no, or the layer it sits in\n"
                          "                            has already failed and is going to be rolled back (rc=2);\n"
                          "                            the run itself refusing is a plain RuntimeError (rc=1)\n"
                          "\n"
                          "scope() -> a context manager holding one operator door open\n"
                          "  invoke_operator reaches the session only inside a scope. A script opens one for\n"
                          "  as long as it runs; after it returned there is none, and a function called\n"
                          "  then - a timer's callback - needs one of its own. Scopes nest: one inside\n"
                          "  another joins the door already open and closes nothing of its own.\n"
                          "\n"
                          "callback(function) -> a function that runs in a scope of its own\n"
                          "  The wrapped function reaches operators wherever it is called from, and a\n"
                          "  failure of it is said once by the front end this run has: a refusal in its\n"
                          "  own bare words, any other exception as 'failed: <headline>' with the\n"
                          "  traceback written to stderr. A function that returned, cancelled or not,\n"
                          "  says nothing, and no exception reaches the caller.\n";

const char kRefusalTypes[] = "class FlagScopeError(RuntimeError):\n"
                             "    \"\"\"The operator does NOT accept this flag combination.\"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n"
                             "\n"
                             "\n"
                             "class ContextRefusedError(RuntimeError):\n"
                             "    \"\"\"This call was refused before it ran, and nothing was written.\n"
                             "\n"
                             "    Two sources say no this way: the operator's own rule, and a layer that\n"
                             "    has already failed and is going to be rolled back. Same exit_code (2)\n"
                             "    and the same bare text as the other refusals; a separate name because\n"
                             "    neither is a bad parameter and neither is an unknown name.\n"
                             "\n"
                             "    A call that ran and then answered ok=false is a plain RuntimeError\n"
                             "    with rc=1: nothing was done either way, but this class stays the answer\n"
                             "    to 'the call never happened'.\n"
                             "    \"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n"
                             "\n"
                             "\n"
                             "class InvalidParamsError(KeyError):\n"
                             "    \"\"\"validate_params refused the call: an unknown parameter, a missing\n"
                             "    required one, or a value that is not the kind the parameter declares.\n"
                             "\n"
                             "    The KeyError base is backwards compatibility; the name is the contract.\n"
                             "    \"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n"
                             "\n"
                             "\n"
                             "class UnknownOperatorError(KeyError):\n"
                             "    \"\"\"No operator has that name. KeyError base = compatibility.\"\"\"\n"
                             "\n"
                             "    exit_code = 2\n"
                             "\n"
                             "    def __str__(self):\n"
                             "        return str(self.args[0]) if self.args else ''\n";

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
    "def scope():\n"
    "    \"\"\"The operator door, held open for as long as this context manager is.\n"
    "\n"
    "    The calls made inside it land on the session this front end holds, exactly as a\n"
    "    script's do, so a function called after the script returned - a timer's callback -\n"
    "    reaches that session too. A scope inside a scope joins the door already open and\n"
    "    closes nothing of its own.\n"
    "    \"\"\"\n"
    "    return _Scope()\n"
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

const char kFlagScopeErrorName[] = "FlagScopeError";
const char kInvalidParamsErrorName[] = "InvalidParamsError";
const char kUnknownOperatorErrorName[] = "UnknownOperatorError";
const char kContextRefusedErrorName[] = "ContextRefusedError";

PyObject *make_result_dict(const operators::OperatorResult &result, PyObject *written) {
    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        Py_XDECREF(written);
        return nullptr;
    }
    //   The answer is its three keys and nothing else: whether it judged yes, the object the call wrote while it ran,
    //   and why it is not ok. The object handed over is the one the sink built, so no text was made and no number was
    //   spelled and read back.
    PyObject *data = written != nullptr ? written : PyDict_New();
    const int placed_data = data == nullptr ? -1 : PyDict_SetItemString(dict, "data", data);
    Py_XDECREF(data);
    PyObject *error = PyUnicode_FromString(result.error.c_str());
    const int placed_error = error == nullptr ? -1 : PyDict_SetItemString(dict, "error", error);
    Py_XDECREF(error);
    if (placed_data != 0 || placed_error != 0 ||
        PyDict_SetItemString(dict, "ok", result.ok ? Py_True : Py_False) != 0) {
        Py_DECREF(dict);
        return nullptr;
    }
    return dict;
}

void raise_operator_failure(const std::string &name, const operators::OperatorResult &result) {
    const std::string message =
        TextBuilder().literal("operator '").literal(name).literal("' failed: ").literal(result.error).take();
    PyObject *dict = make_result_dict(result, nullptr);
    PyObject *exc = PyObject_CallFunction(PyExc_RuntimeError, "s", message.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(PyExc_RuntimeError, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

void raise_refusal(PyObject *type, const std::string &, const operators::OperatorResult &result) {
    const std::string line = result.error.empty() ? std::string("refusal") : result.error;
    PyObject *dict = make_result_dict(result, nullptr);
    PyObject *exc = PyObject_CallFunction(type, "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(type, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

//   mmdm.invoke_operator's way of refusing a parameter: the class and the .result that surface has always carried.
void refuse_from_this_surface(const std::string &problem) {
    operators::OperatorResult refused;
    refused.refuse(problem);
    raise_refusal(g_invalid_params_error, std::string(), refused);
}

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

//   One call, made from inside a script: which session it lands on is the one the open scope stands on, so this side
//   names no session and cannot name a second one.
PyObject *py_invoke_operator(PyObject *, PyObject *args, PyObject *kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "invoke_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char *name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr)
        return nullptr;

    operators::Params params;
    if (!host::params_from_kwargs(name, kwargs, params, refuse_from_this_surface))
        return nullptr;

    operators::OperatorResult answer;
    host::PythonSink written;
    operators::CallStatus status = operators::CallStatus::Ran;
    try {
        status = operators::OperatorDoor::instance().call_in_script(name, params, answer, &written);
    } catch (const std::exception &thrown) {
        raise_a_throw(thrown.what(), PyExc_RuntimeError);
        return nullptr;
    } catch (...) {
        raise_a_throw("", PyExc_RuntimeError);
        return nullptr;
    }
    switch (status) {
    case operators::CallStatus::UnknownOperator:
        raise_refusal(g_unknown_operator_error, name, answer);
        return nullptr;
    case operators::CallStatus::InvalidParams:
        raise_refusal(g_invalid_params_error, name, answer);
        return nullptr;
    case operators::CallStatus::FlagScopeRefused:
        raise_refusal(g_flag_scope_error, name, answer);
        return nullptr;
    case operators::CallStatus::ContextRefused:
        raise_refusal(g_context_refused_error, name, answer);
        return nullptr;
    case operators::CallStatus::Ran:
        break;
    }
    if (!answer.ok) {
        raise_operator_failure(name, answer);
        return nullptr;
    }
    PyObject *data = written.wrote() ? written.take() : nullptr;
    if (written.wrote() && data == nullptr)
        return nullptr;
    return make_result_dict(answer, data);
}

const char kACommandScope[] = "mmdm.command_scope";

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
                        "mmdm.scope(): this run has no front end, so nothing names the session a command's door would"
                        " open on; nothing was done");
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
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict"},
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
    const char *const sources[] = {kRefusalTypes, kCommandApi};
    for (const char *source : sources) {
        PyObject *defined = PyRun_String(source, Py_file_input, module_dict, module_dict);
        if (defined == nullptr) {
            Py_DECREF(module);
            return nullptr;
        }
        Py_DECREF(defined);
    }
    g_flag_scope_error = PyObject_GetAttrString(module, "FlagScopeError");
    g_invalid_params_error = PyObject_GetAttrString(module, "InvalidParamsError");
    g_unknown_operator_error = PyObject_GetAttrString(module, "UnknownOperatorError");
    g_context_refused_error = PyObject_GetAttrString(module, "ContextRefusedError");
    if (g_flag_scope_error != nullptr && g_invalid_params_error != nullptr && g_unknown_operator_error != nullptr &&
        g_context_refused_error != nullptr) {
        g_refusal_types = PyTuple_Pack(4, g_flag_scope_error, g_invalid_params_error, g_unknown_operator_error,
                                       g_context_refused_error);
    }
    if (g_refusal_types == nullptr) {
        Py_XDECREF(g_flag_scope_error);
        Py_XDECREF(g_invalid_params_error);
        Py_XDECREF(g_unknown_operator_error);
        Py_XDECREF(g_context_refused_error);
        g_flag_scope_error = nullptr;
        g_invalid_params_error = nullptr;
        g_unknown_operator_error = nullptr;
        g_context_refused_error = nullptr;
        Py_DECREF(module);
        return nullptr;
    }
    if (!install_ops_module(module)) {
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}

namespace {

//  This version embeds one module: asking the person is done by that module's own calls and not by a second module, so
//  this name is absent in every front end rather than missing in one run.
}

}

namespace mmdm {

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"invoke_operator", true,
         "run one operator on the session this front end holds; a script run by 'mmdm python' gets a session of its"
         " own"},
        {"scope", true,
         "hold one operator door open for as long as a block runs, so a function called after the script returned"
         " can still call an operator"},
        {"undo_group", true,
         "hold one undo step open for as long as a block runs, so the writes inside it go back together on one undo"},
        {"callback", true, "run one function in a scope of its own and report its failure once"},
    };
    return table;
}

const std::vector<PythonRefusalDecl> &python_module_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        {"UnknownOperatorError", "KeyError", operators::CallStatus::UnknownOperator},
        {"InvalidParamsError", "KeyError", operators::CallStatus::InvalidParams},
        {"FlagScopeError", "RuntimeError", operators::CallStatus::FlagScopeRefused},
        {"ContextRefusedError", "RuntimeError", operators::CallStatus::ContextRefused},
    };
    return table;
}

}

namespace mmdm {

const char *python_module_name() { return "mmdm"; }

}
