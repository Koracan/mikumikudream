#include "host/python_module.h"

#include "host/data_sink_python.h"
#include "host/py_json.h"

#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <string>
#include <vector>

#include "operators/door.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <Python.h>

namespace mmdm {

namespace {

PyObject *g_flag_scope_error = nullptr;
PyObject *g_invalid_params_error = nullptr;
PyObject *g_unknown_operator_error = nullptr;
namespace {
std::string not_one_json_object(const std::string &what) {
    return what + ": the text it produced is not one JSON object (this front end builds that text itself, so that is a"
                  " bug and not a caller error); it is refused rather than handed back as text";
}
}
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
                          "  number / switch / integers / numbers): a str for text, an int for integer,\n"
                          "  an int or a float for number, a bool for switch, and a list or a tuple of\n"
                          "  numbers for integers / numbers. None means the parameter is not given at all,\n"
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
                          "    ContextRefusedError  (RuntimeError) the operator's own rule refused this\n"
                          "                            call before anything ran (rc=2); the run itself\n"
                          "                            refusing is a plain RuntimeError (rc=1)\n";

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

bool is_a_number_value(PyObject *item) {
    if (PyBool_Check(item))
        return false;
    return PyLong_Check(item) || PyFloat_Check(item);
}

void refuse_the_call(PyObject *type, const std::string &operator_name, const std::string &problem) {
    operators::OperatorResult refused;
    refused.refuse(problem);
    raise_refusal(type, operator_name, refused);
}

double a_number(PyObject *item) {
    const double number = PyFloat_Check(item) ? PyFloat_AsDouble(item) : static_cast<double>(PyLong_AsLongLong(item));
    return number;
}

//   One value, converted into the alternative its declaration names, once: no value is spelled into text here and no
//   text is parsed back, so a kind the declaration does not take is refused by name rather than converted.
bool a_parameter_of_the_call(const std::string &operator_name, const operators::Operator &op,
                             const operators::OperatorParam &spec, PyObject *value, operators::Params &out) {
    const operators::NativeValueKind kind = kind_of(value);
    const std::string what = kind == operators::NativeValueKind::NumberList && PySequence_Size(value) == 0
                                 ? "an empty " + kind_name(value)
                                 : kind_name(value);
    if (const std::string problem = operators::native_kind_problem(operator_name, spec.name, spec.type, kind, what);
        !problem.empty()) {
        refuse_the_call(g_invalid_params_error, operator_name, problem);
        return false;
    }
    switch (spec.type) {
    case operators::ParamType::Text: {
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr)
            return false;
        operators::put_param(out, op, spec.name, std::string_view(body, static_cast<std::size_t>(size)));
        return true;
    }
    case operators::ParamType::Integer: {
        const long long whole = PyLong_AsLongLong(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, whole);
        return true;
    }
    case operators::ParamType::Number: {
        const double number = a_number(value);
        if (PyErr_Occurred() != nullptr)
            return false;
        operators::put_param(out, op, spec.name, number);
        return true;
    }
    case operators::ParamType::Switch:
        operators::put_param(out, op, spec.name, value == Py_True);
        return true;
    case operators::ParamType::Integers:
    case operators::ParamType::Numbers: {
        const Py_ssize_t count = PySequence_Size(value);
        if ((spec.count != 0 && count != spec.count) || count > 4) {
            refuse_the_call(g_invalid_params_error, operator_name,
                            operators::numbers_problem(operator_name, spec.name, spec.count == 0 ? 4 : spec.count,
                                                       static_cast<std::uint8_t>(count)));
            return false;
        }
        operators::Numbers numbers;
        for (Py_ssize_t at = 0; at < count; ++at) {
            PyObject *item = PySequence_GetItem(value, at);
            if (item == nullptr)
                return false;
            const bool usable = is_a_number_value(item);
            const double number = usable ? a_number(item) : 0.0;
            Py_DECREF(item);
            if (!usable || PyErr_Occurred() != nullptr) {
                refuse_the_call(g_invalid_params_error, operator_name,
                                operators::native_kind_problem(operator_name, spec.name, spec.type,
                                                               operators::NativeValueKind::Other,
                                                               "a " + kind_name(value) + " that is not all numbers"));
                return false;
            }
            numbers.value[static_cast<std::size_t>(at)] = number;
            numbers.count = static_cast<std::uint8_t>(at + 1);
        }
        operators::put_param(out, op, spec.name, numbers);
        return true;
    }
    }
    return true;
}

bool params_from_kwargs(const std::string &operator_name, PyObject *kwargs, operators::Params &out) {
    if (kwargs == nullptr)
        return true;
    const operators::Operator *op = operators::Registry::instance().find(operator_name);
    if (op == nullptr)
        return true;
    PyObject *key = nullptr;
    PyObject *value = nullptr;
    Py_ssize_t pos = 0;
    while (PyDict_Next(kwargs, &pos, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "parameter names must be str");
            return false;
        }
        Py_ssize_t name_size = 0;
        const char *name = PyUnicode_AsUTF8AndSize(key, &name_size);
        if (name == nullptr)
            return false;
        const std::string_view given(name, static_cast<std::size_t>(name_size));
        const operators::OperatorParam *spec = nullptr;
        for (const operators::OperatorParam &param : op->params) {
            if (param.name == given) {
                spec = &param;
                break;
            }
        }
        if (spec == nullptr) {
            refuse_the_call(g_invalid_params_error, operator_name,
                            "operator '" + operator_name + "' has no parameter --" + std::string(given));
            return false;
        }
        //   None is this call not naming the parameter at all: an optional one stays as it is, and a required one is
        //   refused by the door it always was.
        if (value == Py_None)
            continue;
        if (!a_parameter_of_the_call(operator_name, *op, *spec, value, out))
            return false;
    }
    return true;
}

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
    const std::string message = "operator '" + name + "' failed: " + result.error;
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
    host::PythonSink written;
    const operators::CallStatus status =
        operators::OperatorDoor::instance().call_in_the_script(name, params, answer, &written);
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
bool interpreter_was_interrupted() { return PyErr_ExceptionMatches(PyExc_KeyboardInterrupt); }

//  This version embeds one module: asking the person is done by that module's own calls and not by a second module, so
//  this name is absent in every front end rather than missing in one run.
}

}

namespace mmdm {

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

namespace mmdm {

const char *python_module_name() { return "mmdm"; }

}
