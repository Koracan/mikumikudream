#include "host/python_ops_module.h"

#include "host/data_sink_python.h"
#include "host/python_module.h"
#include "host/python_ops_source.h"
#include "host/python_params.h"

#include "core/text_builder.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "operators/table.h"

#include <exception>
#include <string>

#include <Python.h>

namespace mmdm {
namespace {

const char kOpsModuleName[] = "mmdm.ops";
const char kThePackageName[] = "mmdm";

PyObject *g_operator_error = nullptr;

const char kOperatorErrorDoc[] = "An operator ran and said no: nothing was done.";

const char kOpsModuleDoc[] =
    "mmdm.ops: one function per operator this build registers.\n"
    "\n"
    "The name of the function is the name of the operator, and its parameters are the ones the\n"
    "operator declares. A call that answered hands back what its data carries (an empty dict\n"
    "when it wrote nothing); a call the operator judged no raises mmdm.OperatorError; a call\n"
    "whose parameters do not fit the declaration raises TypeError.\n";

const char kCallDoc[] =
    "the one call every definition of this module makes: the operator's name and its values, in the order the table "
    "declares them (None is a parameter this call did not give)";

PyObject *the_data_of(host::PythonSink &written) {
    if (!written.wrote())
        return PyDict_New();
    return written.take();
}

PyObject *finish_call(const char *name, operators::CallStatus status, const operators::Verdict &answer,
                      host::PythonSink &written) {
    switch (status) {
    case operators::CallStatus::UnknownOperator:
        PyErr_Format(PyExc_AttributeError, "mmdm.ops has no operator named '%s'", name);
        return nullptr;
    case operators::CallStatus::InvalidParams:
        PyErr_SetString(PyExc_TypeError, answer.error.c_str());
        return nullptr;
    case operators::CallStatus::ContextRefused:
        PyErr_SetString(g_operator_error, answer.error.c_str());
        return nullptr;
    case operators::CallStatus::Ran:
        break;
    }
    if (!answer.ok) {
        const std::string failed =
            TextBuilder().literal("operator '").literal(name).literal("' failed: ").literal(answer.error).take();
        PyErr_SetString(g_operator_error, failed.c_str());
        return nullptr;
    }
    return the_data_of(written);
}

struct PythonArguments {
    const operators::Operator &op;
    PyObject *const *values;
    std::size_t index = 0;
    bool valid = true;

    template <template <class> class Presence, class T> Presence<T> next() {
        if (valid) {
            const auto &spec = op.params[index];
            PyObject *value = values[index++];
            if (value == Py_None) {
                if (spec.required) {
                    PyErr_Format(PyExc_TypeError, "%s() requires '%s' and None means this call did not give it",
                                 op.name.c_str(), spec.name.c_str());
                    valid = false;
                }
            } else {
                typename operators::Input<T>::Stored converted;
                valid = host::read_parameter(op.name, spec, value, converted);
                if (valid)
                    return operators::Input<T>::convert(converted);
            }
        }
        if constexpr (std::same_as<Presence<T>, operators::Required<T>>)
            return T{};
        else
            return {};
    }
};

template <class Args> PyObject *invoke(PyObject *self, PyObject *const *values, Py_ssize_t count) {
    const auto *op = static_cast<const operators::Operator *>(PyCapsule_GetPointer(self, "mmdm.operator"));
    if (!op)
        return nullptr;
    if (count != static_cast<Py_ssize_t>(op->params.size())) {
        PyErr_SetString(PyExc_TypeError, "wrong number of operator arguments");
        return nullptr;
    }
    try {
        PythonArguments source{*op, values};
        auto args = operators::op::decode(std::type_identity<Args>{}, source);
        if (!source.valid)
            return nullptr;
        host::PythonSink written;
        auto result = args.invoke(operators::Target::script(), written);
        return finish_call(op->name.c_str(), result.status, result, written);
    } catch (const std::exception &thrown) {
        raise_a_throw(thrown.what(), g_operator_error);
    } catch (...) {
        raise_a_throw("", g_operator_error);
    }
    return nullptr;
}

template <class Args> bool install_call(PyObject *module) {
    const auto *op = operators::OperatorTable::instance().find(Args::operator_name);
    static const std::string name = TextBuilder().literal("_invoke_").literal(Args::operator_name).take();
    static PyMethodDef method{name.c_str(), reinterpret_cast<PyCFunction>(invoke<Args>), METH_FASTCALL, nullptr};
    auto *binding = PyCapsule_New(const_cast<operators::Operator *>(op), "mmdm.operator", nullptr);
    if (!binding)
        return false;
    auto *function = PyCFunction_New(&method, binding);
    Py_DECREF(binding);
    if (!function)
        return false;
    const int added = PyModule_AddObjectRef(module, name.c_str(), function);
    Py_DECREF(function);
    return added == 0;
}

bool install_calls(PyObject *module) {
#define MMDM_CALL(id, payload, fields)                                                                                 \
    if (!install_call<operators::op::id>(module))                                                                      \
        return false;
#include "operators/catalog.inc"
#undef MMDM_CALL
    return true;
}

//   One call of one operator: the definitions this module was built from pass the values in the order the declaration
//   names them, so the table is what says which value is which parameter.
PyObject *call_one_operator(PyObject *, PyObject *args) {
    const char *name = nullptr;
    PyObject *values = nullptr;
    if (!PyArg_ParseTuple(args, "sO:_call", &name, &values))
        return nullptr;
    if (!PyTuple_Check(values)) {
        PyErr_SetString(PyExc_TypeError, "_call takes an operator's values as a tuple");
        return nullptr;
    }
    const operators::Operator *op = operators::OperatorTable::instance().find(name);
    if (op == nullptr) {
        PyErr_Format(PyExc_AttributeError, "mmdm.ops has no operator named '%s'", name);
        return nullptr;
    }
    operators::Params params;
    const Py_ssize_t given = PyTuple_Size(values);
    const Py_ssize_t declared = static_cast<Py_ssize_t>(op->params.size());
    for (Py_ssize_t at = 0; at < given && at < declared; ++at) {
        PyObject *value = PyTuple_GetItem(values, at);
        if (value == nullptr)
            return nullptr;
        const operators::OperatorParam &spec = op->params[static_cast<std::size_t>(at)];
        if (value == Py_None) {
            if (spec.required) {
                PyErr_Format(PyExc_TypeError, "%s() requires '%s' and None means this call did not give it", name,
                             spec.name.c_str());
                return nullptr;
            }
            continue;
        }
        if (!host::put_one_parameter(name, *op, spec, value, params))
            return nullptr;
    }

    operators::OperatorResult answer;
    host::PythonSink written;
    operators::CallStatus status = operators::CallStatus::Ran;
    try {
        status = operators::OperatorDoor::instance().call_in_script(name, params, answer, &written);
    } catch (const std::exception &thrown) {
        raise_a_throw(thrown.what(), g_operator_error);
        return nullptr;
    } catch (...) {
        raise_a_throw("", g_operator_error);
        return nullptr;
    }

    return finish_call(name, status, answer, written);
}

PyMethodDef kCallDefinitions[] = {
    {"_call", call_one_operator, METH_VARARGS, kCallDoc},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kOpsModuleDefinition = {
    PyModuleDef_HEAD_INIT, kOpsModuleName, kOpsModuleDoc, -1, kCallDefinitions, nullptr, nullptr, nullptr, nullptr,
};

bool run_the_source(PyObject *ops_module) {
    PyObject *globals = PyModule_GetDict(ops_module);
    if (globals == nullptr)
        return false;
    const std::string source = python_ops_source(false);
    PyObject *ran = PyRun_String(source.c_str(), Py_file_input, globals, globals);
    if (ran == nullptr)
        return false;
    Py_DECREF(ran);
    return true;
}

bool attach_the_promised_names(PyObject *ops_module) {
    PyObject *all = PyList_New(0);
    if (all == nullptr)
        return false;
    for (const operators::Operator &op : operators::OperatorTable::instance().operators()) {
        if (!operators::is_a_promised_name(op.name))
            continue;
        PyObject *named = PyUnicode_FromString(op.name.c_str());
        if (named == nullptr || PyList_Append(all, named) != 0) {
            Py_XDECREF(named);
            Py_DECREF(all);
            return false;
        }
        Py_DECREF(named);
    }
    const int placed = PyModule_AddObjectRef(ops_module, "__all__", all);
    Py_DECREF(all);
    return placed == 0;
}

}

bool install_ops_module(PyObject *mmdm_module) {
    g_operator_error = PyErr_NewExceptionWithDoc("mmdm.OperatorError", kOperatorErrorDoc, PyExc_RuntimeError, nullptr);
    if (g_operator_error == nullptr || PyModule_AddObjectRef(mmdm_module, "OperatorError", g_operator_error) != 0)
        return false;
    PyObject *ops_module = PyModule_Create(&kOpsModuleDefinition);
    if (ops_module == nullptr)
        return false;
    if (!install_calls(ops_module) || !run_the_source(ops_module) || !attach_the_promised_names(ops_module) ||
        PyModule_AddStringConstant(ops_module, "__package__", kThePackageName) != 0) {
        Py_DECREF(ops_module);
        return false;
    }
    if (PyModule_AddObjectRef(mmdm_module, "ops", ops_module) != 0) {
        Py_DECREF(ops_module);
        return false;
    }
    Py_DECREF(ops_module);
    return true;
}

}
