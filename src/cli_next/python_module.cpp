#include "cli_next/python_module.h"

#include "host_next/python_script.h"
#include "host_next/python_script_internal.h"

#include <string>
#include <vector>

#include "core/switch.h"
#include "operators_next/door.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"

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
                          "invoke_operator(name, **params) -> dict{'operator', 'ok', 'log'}\n"
                          "  Runs one operator on the session this front end holds (a script run by\n"
                          "  'mmdm python' gets a session of its own). A parameter's value is taken as the\n"
                          "  type its declaration names (--api-json reports it per parameter: text /\n"
                          "  integer / number / switch / integers / numbers). A str is the canonical\n"
                          "  spelling of that type, and a native value of a kind that type takes is written\n"
                          "  out for it (a bool for a switch is on/off, a list of numbers for a comma\n"
                          "  separated one); a value of any other kind is REFUSED by name\n"
                          "  (InvalidParamsError, rc=2) instead of being str()ed into the parameter. Raises\n"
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
                          "    ContextRefusedError  (RuntimeError) the operator's own rule refused this\n"
                          "                            call before anything ran (rc=2), or the run itself\n"
                          "                            refused: it ran and its answer says nothing was done\n";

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

operators::NativeValueKind kind_of(PyObject *value) {
    if (value == Py_None)
        return operators::NativeValueKind::ReservedNone;
    if (PyBool_Check(value))
        return operators::NativeValueKind::Switch;
    if (PyUnicode_Check(value))
        return operators::NativeValueKind::Text;
    if (PyLong_Check(value))
        return operators::NativeValueKind::WholeNumber;
    if (PyFloat_Check(value))
        return operators::NativeValueKind::Number;
    if (PyList_Check(value) || PyTuple_Check(value))
        return operators::NativeValueKind::NumberList;
    return operators::NativeValueKind::Other;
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

//   One value, spelled the way the parameter's type spells values: the kinds a type takes have their canonical text
//   here, and a kind it does not take is the sentence the operator layer answers with.
bool the_canonical_text_of(const std::string &operator_name, const operators::OperatorParam &spec, PyObject *value,
                           std::string *out, std::string *problem) {
    const operators::NativeValueKind kind = kind_of(value);
    const std::string what = kind == operators::NativeValueKind::NumberList && PySequence_Size(value) == 0
                                 ? "an empty " + kind_name(value)
                                 : kind_name(value);
    *problem = operators::native_kind_problem(operator_name, spec.name, spec.type, kind, what);
    if (!problem->empty())
        return false;
    switch (kind) {
    case operators::NativeValueKind::ReservedNone:
        *out = "None";
        return true;
    case operators::NativeValueKind::Text: {
        const char *body = PyUnicode_AsUTF8(value);
        if (body == nullptr)
            return false;
        *out = body;
        return true;
    }
    case operators::NativeValueKind::Switch:
        *out = switch_canonical_text(PyObject_IsTrue(value) == 1 ? Switch::On : Switch::Off);
        return true;
    case operators::NativeValueKind::WholeNumber:
    case operators::NativeValueKind::Number:
        return number_text(value, out);
    case operators::NativeValueKind::NumberList: {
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
                *problem = operators::native_kind_problem(operator_name, spec.name, spec.type,
                                                          operators::NativeValueKind::Other,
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
    case operators::NativeValueKind::Other:
        break;
    }
    *out = std::string();
    return false;
}

bool params_from_kwargs(const std::string &operator_name, PyObject *kwargs, operators::Params &out) {
    if (kwargs == nullptr)
        return true;
    const operators::Operator *op = operators::Registry::instance().find(operator_name);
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
        const operators::OperatorParam *spec = nullptr;
        if (op != nullptr) {
            for (const operators::OperatorParam &param : op->params) {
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
        if (!the_canonical_text_of(operator_name, *spec, value, &body, &problem)) {
            operators::OperatorResult refused;
            refused.refuse(problem);
            raise_refusal(g_invalid_params_error, operator_name, refused);
            return false;
        }
        out[name] = body;
    }
    return true;
}

PyObject *parse_one_json_object(const std::string &name, const std::string &text);

PyObject *make_result_dict(const std::string &name, const operators::OperatorResult &result, bool answer_ran = false) {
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
    if (answer_ran && !result.reading.text.empty() && result.reading.text.front() == '{') {
        //  A reading whose text is one JSON object is handed over as a dict as well; prose answers carry no data cell,
        //  because the sentence is already in the log and inventing a shape for it would be a second spelling of it.
        //  A text that opens an object and does not close it is this front end's own bug, so it is refused.
        PyObject *data = parse_one_json_object(name, result.reading.text);
        if (data == nullptr) {
            Py_DECREF(dict);
            return nullptr;
        }
        PyDict_SetItemString(dict, "data", data);
        Py_DECREF(data);
    }
    return dict;
}

void raise_operator_failure(const std::string &name, const operators::OperatorResult &result) {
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

void raise_refusal(PyObject *type, const std::string &name, const operators::OperatorResult &result) {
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

//   One call, made from inside a script: which session it lands on was named by the scope the script opened, so this
//   side names no session and cannot name a second one.
PyObject *py_invoke_operator(PyObject *, PyObject *args, PyObject *kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "invoke_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char *name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr)
        return nullptr;

    operators::Params params;
    if (!params_from_kwargs(name, kwargs, params))
        return nullptr;

    operators::OperatorResult answer;
    const operators::CallStatus status = operators::OperatorDoor::instance().call_in_the_script(name, params, answer);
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
    if (answer.refused) {
        raise_refusal(g_context_refused_error, name, answer);
        return nullptr;
    }
    if (!answer.ok) {
        raise_operator_failure(name, answer);
        return nullptr;
    }
    return make_result_dict(name, answer, true);
}

PyMethodDef kMethods[] = {
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict"},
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

//  One interpreter interrupt makes json.loads fail: that is "this run was interrupted", not "the text this product
//  produced is not JSON", and it is never cleared away.
bool the_interpreter_was_interrupted() { return PyErr_ExceptionMatches(PyExc_KeyboardInterrupt); }

std::string not_one_json_object(const std::string &what) {
    return what + ": the text it produced is not one JSON object (this front end builds that text itself, so that is a"
                  " bug and not a caller error); it is refused rather than handed back as text";
}

PyObject *parse_one_json_object(const std::string &name, const std::string &text) {
    PyObject *json_module = PyImport_ImportModule("json");
    if (json_module == nullptr) {
        if (the_interpreter_was_interrupted())
            return nullptr;
        PyErr_Clear();
        PyErr_SetString(g_context_refused_error, not_one_json_object(name).c_str());
        return nullptr;
    }
    PyObject *parsed =
        PyObject_CallMethod(json_module, "loads", "s#", text.c_str(), static_cast<Py_ssize_t>(text.size()));
    Py_DECREF(json_module);
    if (parsed == nullptr) {
        if (the_interpreter_was_interrupted())
            return nullptr;
        PyErr_Clear();
        PyErr_SetString(g_context_refused_error, not_one_json_object(name).c_str());
        return nullptr;
    }
    if (!PyDict_Check(parsed)) {
        Py_DECREF(parsed);
        PyErr_SetString(g_context_refused_error, not_one_json_object(name).c_str());
        return nullptr;
    }
    return parsed;
}

//  This version embeds one module: asking the person is done by that module's own calls and not by a second module, so
//  this name is absent in every front end rather than missing in one run.
std::string no_window_module_reason(const std::string &name) {
    return name + ": this version embeds one Python module and no window layer module at all (asking the person is done"
                  " by the ask_choice and ask_path operators of that one module), so this name is not here and nothing"
                  " was done";
}

PyObject *absent_ui_python_module_init() {
    const std::string sentence = no_window_module_reason(ui_python_module_name());
    PyErr_SetString(PyExc_ImportError, sentence.c_str());
    return nullptr;
}

}

}

namespace mmdm {
namespace cli {

const std::vector<PythonEntryDecl> &python_module_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"invoke_operator", true,
         "run one operator on the session this front end holds (a script run by 'mmdm python' gets a session of its"
         " own); which parameters it honours and whether the session is enough are both settled before anything runs"},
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
}

namespace mmdm {

const char *python_module_name() { return "mmdm"; }

const char *ui_python_module_name() { return "mmdm_gui"; }

PythonModuleInit ui_python_module_init() { return absent_ui_python_module_init; }

}
