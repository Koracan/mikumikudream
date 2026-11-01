#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

#include <string>
#include <vector>

#include "core/switch.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <Python.h>

namespace mmdm {

namespace {

PyObject *g_flag_scope_error = nullptr;
PyObject *g_invalid_params_error = nullptr;
PyObject *g_unknown_operator_error = nullptr;
PyObject *g_context_refused_error = nullptr;

//  一次调用一层撤销：借出会话的一方决定这一层怎么开，这里只保证算子抛异常时也收得掉。

class TheEditGesture {
  public:
    TheEditGesture(SessionAccess *access, const std::string &operator_name) : access_(access) {
        if (access_ != nullptr)
            access_->begin_an_edit_gesture(operator_name);
    }
    ~TheEditGesture() {
        if (access_ != nullptr)
            access_->end_an_edit_gesture();
    }
    TheEditGesture(const TheEditGesture &) = delete;
    TheEditGesture &operator=(const TheEditGesture &) = delete;

  private:
    SessionAccess *access_ = nullptr;
};

}

PyObject *g_refusal_types = nullptr;

namespace {

void raise_refusal(PyObject *type, const std::string &name, const OperatorResult &result);

PythonModuleInit g_ui_module_init = nullptr;
const std::vector<PythonEntryDecl> *g_ui_module_entries = nullptr;
const std::vector<PythonRefusalDecl> *g_ui_module_refusals = nullptr;

const char kModuleDoc[] = "mmdm: headless access to MikuMikuDream operators.\n"
                          "\n"
                          "execute_operator(name, **params) -> dict{'operator', 'ok', 'log'}\n"
                          "  Runs an operator with pure parameters (the same code path the CLI uses).\n"
                          "  A parameter's value is taken as the type its declaration names (the same\n"
                          "  declaration the CLI reads; --api-json reports it per parameter: text /\n"
                          "  integer / number / switch / integers / numbers). A str is the canonical\n"
                          "  spelling of that type, and a native value of a kind that type takes is\n"
                          "  written out for it (a bool for a switch is on/off, a list of numbers for a\n"
                          "  comma separated one); a value of any other kind is REFUSED by name\n"
                          "  (InvalidParamsError, rc=2) instead of being str()ed into the parameter.\n"
                          "  Raises TypeError/KeyError for a bad call, RuntimeError when the operator\n"
                          "  reports failure; the RuntimeError carries the result dict in .result.\n"
                          "  REFUSALS (nothing was done) are subclasses carrying .exit_code == the\n"
                          "  CLI's rc for that same refusal, with str(exc) being the very [FAIL] line\n"
                          "  the CLI prints and .result the same ok=false dict; uncaught, they also\n"
                          "  exit the batch process with that code:\n"
                          "    FlagScopeError          (RuntimeError) the operator does NOT accept this\n"
                          "                            flag combination (rc=2; core/flag_scope.h)\n"
                          "    InvalidParamsError   (KeyError)     validate_params refused the call\n"
                          "                            (unknown --param / missing required one; rc=2)\n"
                          "    UnknownOperatorError (KeyError)     no operator has that name (rc=2)\n"
                          "    ContextRefusedError  (RuntimeError) the operator's own rule refused this\n"
                          "                            call before anything ran (rc=2), or the run itself\n"
                          "                            refused: it ran and its answer says nothing was done\n"
                          "invoke_operator(name, **params) -> dict\n"
                          "  Runs the INTERACTIVE entry of an operator on this front end's context:\n"
                          "  the execution path is a parameter of the call (invoke here, execute\n"
                          "  otherwise) and the operator's own rule is asked BEFORE anything runs. A\n"
                          "  rule that says no comes back as ContextRefusedError (rc=2) with the\n"
                          "  operator's one named reason, and nothing is executed. The same class and\n"
                          "  the same code come back when the run itself refused: it ran, its own answer\n"
                          "  says nothing was done, and str(exc) is that answer's one named line.\n";

const char kRefusalTypes[] =
    "class FlagScopeError(RuntimeError):\n"
    "    \"\"\"The operator does NOT accept this flag combination (ticket 06).\"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n"
    "\n"
    "\n"
    "class ContextRefusedError(RuntimeError):\n"
    "    \"\"\"The operator's own rule refused this call before it ran.\n"
    "\n"
    "    Same exit_code (2) and the same bare text as the other refusals; a\n"
    "    separate name because it is the operator's own judgement, not a bad\n"
    "    parameter and not an unknown name.\n"
    "\n"
    "    The same class and the same code also carry the other way a call is\n"
    "    refused: it ran, and its own answer says nothing was done (the refusal\n"
    "    that answer carries is what str(exc) returns). One refusal, one code, one\n"
    "    name - where it was decided is not the caller's business.\n"
    "    \"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n"
    "\n"
    "\n"
    "class InvalidParamsError(KeyError):\n"
    "    \"\"\"validate_params refused the call (ticket 27): unknown --param, missing required,\n"
    "    or a value that is not the type the parameter declares.\n"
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
    "    \"\"\"No operator has that name (ticket 27). KeyError base = compatibility.\"\"\"\n"
    "\n"
    "    exit_code = 2\n"
    "\n"
    "    def __str__(self):\n"
    "        return str(self.args[0]) if self.args else ''\n";

// 模块 docstring 与 Python 面那份逐字节相同（判据按字节比，防两边漂）。

const char kFlagScopeErrorName[] = "FlagScopeError";
const char kInvalidParamsErrorName[] = "InvalidParamsError";
const char kUnknownOperatorErrorName[] = "UnknownOperatorError";
const char kContextRefusedErrorName[] = "ContextRefusedError";

std::string kind_name(PyObject *value) {
    if (value == Py_None)
        return "None";
    if (PyBool_Check(value))
        return "a bool";
    if (PyUnicode_Check(value))
        return "a str";
    if (PyLong_Check(value))
        return "an int";
    if (PyFloat_Check(value))
        return "a float";
    if (PyList_Check(value))
        return "a list";
    if (PyTuple_Check(value))
        return "a tuple";
    if (PyDict_Check(value))
        return "a dict";
    const char *name = Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("an object") : std::string("an object of type ") + name;
}

NativeValueKind kind_of(PyObject *value) {
    if (value == Py_None)
        return NativeValueKind::ReservedNone;
    if (PyBool_Check(value))
        return NativeValueKind::Switch;
    if (PyUnicode_Check(value))
        return NativeValueKind::Text;
    if (PyLong_Check(value))
        return NativeValueKind::WholeNumber;
    if (PyFloat_Check(value))
        return NativeValueKind::Number;
    if (PyList_Check(value) || PyTuple_Check(value))
        return NativeValueKind::NumberList;
    return NativeValueKind::Other;
}

bool number_text(PyObject *value, std::string *out) {
    PyObject *text = PyFloat_Check(value) ? PyObject_Repr(value) : PyObject_Str(value);
    if (text == nullptr)
        return false;
    const char *body = PyUnicode_AsUTF8(text);
    Py_DECREF(text);
    if (body == nullptr)
        return false;
    *out = body;
    return true;
}

bool is_a_number_value(PyObject *item) {
    if (PyBool_Check(item))
        return false;
    return PyLong_Check(item) || PyFloat_Check(item);
}

bool python_param_text(const std::string &operator_name, const OperatorParam &spec, PyObject *value, std::string *out,
                       std::string *problem) {
    const NativeValueKind kind = kind_of(value);
    if (kind == NativeValueKind::NumberList && PySequence_Size(value) == 0) {
        *problem = param_native_problem(operator_name, spec.name, spec.type, NativeValueKind::Other,
                                        "an empty " + kind_name(value));
        return false;
    }
    *problem = param_native_problem(operator_name, spec.name, spec.type, kind, kind_name(value));
    if (!problem->empty())
        return false;
    switch (kind) {
    case NativeValueKind::ReservedNone:
        *out = "None";
        return true;
    case NativeValueKind::Text: {
        const char *body = PyUnicode_AsUTF8(value);
        if (body == nullptr)
            return false;
        *out = body;
        return true;
    }
    case NativeValueKind::Switch:
        *out = switch_canonical_text(PyObject_IsTrue(value) == 1 ? Switch::On : Switch::Off);
        return true;
    case NativeValueKind::WholeNumber:
    case NativeValueKind::Number:
        return number_text(value, out);
    case NativeValueKind::NumberList: {
        const Py_ssize_t count = PySequence_Size(value);
        std::string joined;
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(value, i);
            if (item == nullptr)
                return false;
            const bool usable = is_a_number_value(item);
            std::string text;
            const bool rendered = usable && number_text(item, &text);
            Py_DECREF(item);
            if (!rendered) {
                *problem = param_native_problem(operator_name, spec.name, spec.type, NativeValueKind::Other,
                                                "a " + kind_name(value) + " that is not all numbers");
                return false;
            }
            if (i != 0)
                joined += ",";
            joined += text;
        }
        *out = joined;
        return true;
    }
    case NativeValueKind::Other:
        break;
    }
    *out = std::string();
    return false;
}

bool params_from_kwargs(const std::string &operator_name, PyObject *kwargs, Params &out) {
    if (kwargs == nullptr)
        return true;
    const Operator *op = Registry::instance().find(operator_name);
    PyObject *key = nullptr;
    PyObject *value = nullptr;
    Py_ssize_t pos = 0;
    while (PyDict_Next(kwargs, &pos, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "parameter names must be str");
            return false;
        }
        const char *name = PyUnicode_AsUTF8(key);
        if (name == nullptr)
            return false;
        const OperatorParam *spec = nullptr;
        if (op != nullptr) {
            for (const OperatorParam &param : op->params) {
                if (param.name == name) {
                    spec = &param;
                    break;
                }
            }
        }
        if (spec == nullptr) {
            PyObject *text = PyObject_Str(value);
            if (text == nullptr)
                return false;
            const char *body = PyUnicode_AsUTF8(text);
            if (body == nullptr) {
                Py_DECREF(text);
                return false;
            }
            out[name] = body;
            Py_DECREF(text);
            continue;
        }
        std::string body;
        std::string problem;
        if (!python_param_text(operator_name, *spec, value, &body, &problem)) {
            OperatorResult refused;
            refused.refuse(problem);
            raise_refusal(g_invalid_params_error, operator_name, refused);
            return false;
        }
        out[name] = body;
    }
    return true;
}

PyObject *parse_one_json_object(const std::string &name, const std::string &text);

PyObject *make_result_dict(const std::string &name, const OperatorResult &result, bool answer_ran = false) {
    PyObject *dict = PyDict_New();
    if (dict == nullptr)
        return nullptr;
    PyObject *log = PyList_New(0);
    if (log == nullptr) {
        Py_DECREF(dict);
        return nullptr;
    }
    for (const auto &line : result.log) {
        PyObject *item = PyUnicode_FromString(line.c_str());
        if (item == nullptr || PyList_Append(log, item) != 0) {
            Py_XDECREF(item);
            Py_DECREF(log);
            Py_DECREF(dict);
            return nullptr;
        }
        Py_DECREF(item);
    }
    PyObject *py_name = PyUnicode_FromString(name.c_str());
    if (py_name == nullptr) {
        Py_DECREF(log);
        Py_DECREF(dict);
        return nullptr;
    }
    PyDict_SetItemString(dict, "operator", py_name);
    PyDict_SetItemString(dict, "ok", result.ok ? Py_True : Py_False);
    PyDict_SetItemString(dict, "log", log);
    Py_DECREF(py_name);
    Py_DECREF(log);
    if (answer_ran) {
        const Operator *the_operator = Registry::instance().find(name);
        if (the_operator != nullptr && the_operator->declaration.answer_carries_data) {
            PyObject *data = parse_one_json_object(name, result.data_json);
            if (data == nullptr) {
                Py_DECREF(dict);
                return nullptr;
            }
            PyDict_SetItemString(dict, "data", data);
            Py_DECREF(data);
        }
    }
    return dict;
}

void raise_operator_failure(const std::string &name, const OperatorResult &result) {
    std::string message = "operator '" + name + "' failed (" + std::to_string(result.log.size()) + " log lines)";
    PyObject *dict = make_result_dict(name, result);
    PyObject *exc = PyObject_CallFunction(PyExc_RuntimeError, "s", message.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(PyExc_RuntimeError, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

void raise_refusal(PyObject *type, const std::string &name, const OperatorResult &result) {
    const std::string line = result.log.empty() ? std::string("refusal") : result.log.front();
    PyObject *dict = make_result_dict(name, result);
    PyObject *exc = PyObject_CallFunction(type, "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0)
            PyErr_Clear();
        PyErr_SetObject(type, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

PyObject *run_operator_from_python(PyObject *args, PyObject *kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "execute_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char *name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr)
        return nullptr;

    Params params;
    if (!params_from_kwargs(name, kwargs, params))
        return nullptr;

    OperatorResult result;
    std::string problem;
    switch (const CallStatus status = call_the_headless_operator(name, params, result, &problem); status) {
    case CallStatus::UnknownOperator:
        raise_refusal(g_unknown_operator_error, name, result);
        return nullptr;
    case CallStatus::InvalidParams:
        raise_refusal(g_invalid_params_error, name, result);
        return nullptr;
    case CallStatus::FlagScopeRefused:
        raise_refusal(g_flag_scope_error, name, result);
        return nullptr;
    case CallStatus::ContextRefused:
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    case CallStatus::NoExecute:
        PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
        return nullptr;
    case CallStatus::NoInvoke:
        PyErr_Format(PyExc_RuntimeError,
                     "operator '%s' has no interactive entry: this front end offers execute only for it", name);
        return nullptr;
    case CallStatus::Ran:
        break;
    }
    if (result.refused) {
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    }
    if (!result.ok) {
        raise_operator_failure(name, result);
        return nullptr;
    }
    return make_result_dict(name, result, true);
}

PyObject *py_execute_operator(PyObject *, PyObject *args, PyObject *kwargs) {
    return run_operator_from_python(args, kwargs);
}

PyObject *py_invoke_operator(PyObject *, PyObject *args, PyObject *kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "invoke_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char *name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr)
        return nullptr;

    Params params;
    if (!params_from_kwargs(name, kwargs, params))
        return nullptr;

    OperatorResult result;
    std::string problem;
    const Operator *the_operator = Registry::instance().find(name);
    //  一次调用改不改会话，由这一条算子的那一半说：不是只读的那一条，这一次调用要开一层撤销手势。
    const bool writes_edits = the_operator != nullptr && !the_operator->readonly();
    CallStatus status = CallStatus::Ran;
    if (g_session_access == nullptr) {
        if (the_operator == nullptr) {
            result.refuse("unknown operator: " + std::string(name));
            raise_refusal(g_unknown_operator_error, name, result);
            return nullptr;
        }
        PyErr_Format(g_context_refused_error,
                     "operator '%s': refusing: this front end holds no session at all, and an operator is a"
                     " session's operation; nothing was done",
                     name);
        return nullptr;
    }
    {
        const TheEditGesture gesture(writes_edits ? g_session_access : nullptr, name);
        status = g_session_access->run_the_operator(name, params, result, &problem);
    }
    switch (status) {
    case CallStatus::UnknownOperator:
        raise_refusal(g_unknown_operator_error, name, result);
        return nullptr;
    case CallStatus::InvalidParams:
        raise_refusal(g_invalid_params_error, name, result);
        return nullptr;
    case CallStatus::FlagScopeRefused:
        raise_refusal(g_flag_scope_error, name, result);
        return nullptr;
    case CallStatus::ContextRefused:
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    case CallStatus::NoInvoke:
        PyErr_Format(PyExc_RuntimeError,
                     "operator '%s' has no interactive entry: this front end offers execute only for it", name);
        return nullptr;
    case CallStatus::NoExecute:
        PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
        return nullptr;
    case CallStatus::Ran:
        break;
    }
    if (writes_edits && result.changed_edit_data)
        note_a_script_wrote_edits();
    if (result.refused) {
        raise_refusal(g_context_refused_error, name, result);
        return nullptr;
    }
    if (!result.ok) {
        raise_operator_failure(name, result);
        return nullptr;
    }
    return make_result_dict(name, result, true);
}

PyMethodDef kMethods[] = {
    {"execute_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_execute_operator)),
     METH_VARARGS | METH_KEYWORDS, "execute_operator(name, **params) -> dict"},
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict (interactive only)"},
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
    PyObject *module_dict = PyModule_GetDict(module);
    PyObject *defined = PyRun_String(kRefusalTypes, Py_file_input, module_dict, module_dict);
    if (defined == nullptr) {
        Py_DECREF(module);
        return nullptr;
    }
    Py_DECREF(defined);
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
    return module;
}

namespace {

PyObject *parse_one_json_object(const std::string &name, const std::string &text) {
    PyObject *json_module = PyImport_ImportModule("json");
    if (json_module == nullptr) {
        PyErr_Clear();
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    PyObject *parsed =
        PyObject_CallMethod(json_module, "loads", "s#", text.c_str(), static_cast<Py_ssize_t>(text.size()));
    Py_DECREF(json_module);
    if (parsed == nullptr) {
        PyErr_Clear();
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    if (!PyDict_Check(parsed)) {
        Py_DECREF(parsed);
        PyErr_SetString(g_context_refused_error, not_one_json_object_refusal(name).c_str());
        return nullptr;
    }
    return parsed;
}

}

const char *python_module_name() { return "mmdm"; }

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"execute_operator", false, "run one operator with pure parameters (the same entry the command line uses)"},
        {"invoke_operator", true,
         "run one operator's interactive entry on the host's session; which parameters this way honours"
         " and whether the context is enough are both settled before anything runs"},
    };
    return table;
}

const std::vector<PythonRefusalDecl> &python_module_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        {kUnknownOperatorErrorName, "KeyError", CallStatus::UnknownOperator},
        {kInvalidParamsErrorName, "KeyError", CallStatus::InvalidParams},
        {kFlagScopeErrorName, "RuntimeError", CallStatus::FlagScopeRefused},
        {kContextRefusedErrorName, "RuntimeError", CallStatus::ContextRefused},
    };
    return table;
}

const PythonRefusalDecl &python_module_refusal(CallStatus status) {
    for (const PythonRefusalDecl &row : python_module_refusals()) {
        if (row.status == status)
            return row;
    }
    static const PythonRefusalDecl kNone{"", "", CallStatus::Ran};
    return kNone;
}

namespace {

PyObject *absent_ui_python_module_init() {
    const std::string sentence = missing_interface_layer_reason(ui_python_module_name());
    PyErr_SetString(PyExc_ImportError, sentence.c_str());
    return nullptr;
}

}

const char *ui_python_module_name() { return "mmdm_gui"; }

void register_ui_python_module(PythonModuleInit init, const std::vector<PythonEntryDecl> &entries,
                               const std::vector<PythonRefusalDecl> &refusals) {
    g_ui_module_init = init;
    g_ui_module_entries = &entries;
    g_ui_module_refusals = &refusals;
}

bool ui_python_module_present() { return g_ui_module_init != nullptr; }

PythonModuleInit ui_python_module_init() {
    return g_ui_module_init != nullptr ? g_ui_module_init : absent_ui_python_module_init;
}

const std::vector<PythonEntryDecl> &ui_python_module_entries() {
    static const std::vector<PythonEntryDecl> kNone;
    return g_ui_module_entries != nullptr ? *g_ui_module_entries : kNone;
}

const std::vector<PythonRefusalDecl> &ui_python_module_refusals() {
    static const std::vector<PythonRefusalDecl> kNone;
    return g_ui_module_refusals != nullptr ? *g_ui_module_refusals : kNone;
}

}
