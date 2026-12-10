#include "host/python_ops_module.h"

#include "host/data_sink_python.h"
#include "host/python_module.h"
#include "host/python_params.h"

#include "core/text_builder.h"
#include "operators/door.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <exception>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include <Python.h>

namespace mmdm {
namespace {

const char kAnOperatorCapsule[] = "mmdm.an_operator";
const char kOpsModuleName[] = "mmdm.ops";
const char kThePackageName[] = "mmdm";

PyObject *g_operator_error = nullptr;
PyObject *g_ops_module_name = nullptr;

const char kOperatorErrorDoc[] = "An operator ran and said no: nothing was done.";

const char kOpsModuleDoc[] =
    "mmdm.ops: one function per operator this build registers.\n"
    "\n"
    "The name of the function is the name of the operator, and its parameters are the ones the\n"
    "operator declares. A call that answered hands back what its data carries (an empty dict\n"
    "when it wrote nothing); a call the operator judged no raises mmdm.OperatorError; a call\n"
    "whose parameters do not fit the declaration raises TypeError.\n";

//   The module's one object per operator: the definition the interpreter reads (name and docstring point into this
//   object, which is why it is never copied after it is made), the format string one call is parsed with and the
//   declaration's parameters in the order that string names them.
struct AnOperator {
    PyMethodDef definition{};
    std::string registry_name;
    std::string name;
    std::string doc;
    std::string format;
    std::vector<const char *> keywords;
    std::vector<const operators::OperatorParam *> params;
    PyObject *function = nullptr;
    bool visible = false;
};

std::vector<std::unique_ptr<AnOperator>> &the_table() {
    static std::vector<std::unique_ptr<AnOperator>> table;
    return table;
}

//   What one call writes, in the one sentence its docstring ends on: the three cells a call may write are read off the
//   declaration, so a reader is told what this call touches without a second table saying it.
std::string writes_sentence(const operators::Writes &writes) {
    TextBuilder out;
    bool said = false;
    if (writes.document) {
        out.literal("Edits the document");
        said = true;
    }
    if (writes.view) {
        out.literal(writes.document ? " and moves the view" : "Moves the view");
        said = true;
    }
    if (writes.history)
        out.literal(said ? "; it writes the undo history" : "Writes the undo history");
    else if (!said)
        return "Reads.";
    out.literal(".");
    return out.take();
}

//   The name mmdm.ops carries an operator under: a visible one is its own name, and an internal one is underscored,
//   which is how a reader tells the promise from everything else.
std::string exposed_name(const operators::Operator &op) {
    if ((!op.name.empty() && op.name.front() == '_') ||
        op.declaration.visibility == operators::OperatorVisibility::Visible)
        return op.name;
    return TextBuilder().literal("_").literal(op.name).take();
}

std::string doc_of(const operators::Operator &op) {
    TextBuilder out;
    out.literal(op.summary);
    for (const operators::OperatorParam &param : op.params)
        out.literal("\n\n").literal(param.name).literal(": ").literal(param.help);
    out.literal("\n\n").literal(writes_sentence(op.declaration.writes));
    return out.take();
}

PyObject *call_one_operator(PyObject *self, PyObject *args, PyObject *kwargs);

//   The call's shape, taken from the declaration: one format unit and one keyword per parameter, the required ones
//   first because that is the order the interpreter reads them in, so a name the operator does not declare and a
//   required one left out are both the interpreter's own TypeError.
void fill_signature(AnOperator &one, const operators::Operator &op) {
    one.name = exposed_name(op);
    one.registry_name = op.name;
    one.doc = doc_of(op);
    one.visible = op.declaration.visibility == operators::OperatorVisibility::Visible;
    for (const operators::OperatorParam &param : op.params) {
        if (!param.required)
            continue;
        one.format.push_back('O');
        one.keywords.push_back(param.name.c_str());
        one.params.push_back(&param);
    }
    bool an_optional_one_is_next = false;
    for (const operators::OperatorParam &param : op.params) {
        if (param.required)
            continue;
        if (!an_optional_one_is_next) {
            one.format.push_back('|');
            an_optional_one_is_next = true;
        }
        one.format.push_back('O');
        one.keywords.push_back(param.name.c_str());
        one.params.push_back(&param);
    }
    one.keywords.push_back(nullptr);
    one.definition.ml_name = one.name.c_str();
    one.definition.ml_meth = reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(call_one_operator));
    one.definition.ml_flags = METH_VARARGS | METH_KEYWORDS;
    one.definition.ml_doc = one.doc.c_str();
}

PyObject *the_data_of(host::PythonSink &written) {
    if (!written.wrote())
        return PyDict_New();
    return written.take();
}

void refuse_as_a_type_error(const std::string &problem) { PyErr_SetString(PyExc_TypeError, problem.c_str()); }

//   The one sentence CPython writes for a name a signature does not carry, written here because a C function whose
//   keyword list has run out answers "function takes at most N keyword arguments" and names nothing.
bool names_the_declaration(const AnOperator &one, PyObject *kwargs) {
    if (kwargs == nullptr)
        return true;
    PyObject *key = nullptr;
    PyObject *value = nullptr;
    Py_ssize_t at = 0;
    while (PyDict_Next(kwargs, &at, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "keywords must be strings");
            return false;
        }
        const char *given = PyUnicode_AsUTF8(key);
        if (given == nullptr)
            return false;
        bool carried = false;
        for (const char *declared : one.keywords) {
            if (declared != nullptr && std::strcmp(declared, given) == 0) {
                carried = true;
                break;
            }
        }
        if (!carried) {
            PyErr_Format(PyExc_TypeError, "%s() got an unexpected keyword argument '%s'", one.name.c_str(), given);
            return false;
        }
    }
    return true;
}

//   The required parameters the call left out, in the sentence this surface writes: the interpreter's own sentence for a
//   C function names the parameter but not the operator, and a reader of the call wants both.
bool names_the_required_ones(const AnOperator &one, PyObject *args, PyObject *kwargs) {
    const Py_ssize_t given = PyTuple_Size(args);
    if (given < 0)
        return false;
    for (std::size_t at = 0; at < one.params.size(); ++at) {
        const operators::OperatorParam &spec = *one.params[at];
        if (!spec.required)
            break;
        if (static_cast<Py_ssize_t>(at) < given)
            continue;
        if (kwargs != nullptr && PyDict_GetItemString(kwargs, spec.name.c_str()) != nullptr)
            continue;
        PyErr_Format(PyExc_TypeError, "%s() missing required keyword argument: '%s'", one.name.c_str(),
                     spec.name.c_str());
        return false;
    }
    return true;
}

//   One call of one operator: which one it is comes from the capsule the function object carries as its self, and the
//   name, the parameters and the docstring all came from that same declaration when the module was made.
PyObject *call_one_operator(PyObject *self, PyObject *args, PyObject *kwargs) {
    const AnOperator *one = static_cast<const AnOperator *>(PyCapsule_GetPointer(self, kAnOperatorCapsule));
    if (one == nullptr)
        return nullptr;
    const operators::Operator *op = operators::Registry::instance().find(one->registry_name);
    if (op == nullptr) {
        PyErr_Format(PyExc_AttributeError, "mmdm.ops has no operator named '%s'", one->name.c_str());
        return nullptr;
    }
    if (!names_the_declaration(*one, kwargs))
        return nullptr;
    if (!names_the_required_ones(*one, args, kwargs))
        return nullptr;
    PyObject *values[operators::kParamsAtMost] = {};
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, one->format.c_str(), const_cast<char **>(one->keywords.data()),
                                     &values[0], &values[1], &values[2], &values[3], &values[4], &values[5], &values[6],
                                     &values[7], &values[8], &values[9], &values[10], &values[11]))
        return nullptr;

    operators::Params params;
    for (std::size_t at = 0; at < one->params.size(); ++at) {
        PyObject *value = values[at];
        if (value == nullptr)
            continue;
        const operators::OperatorParam &spec = *one->params[at];
        if (value == Py_None) {
            if (spec.required) {
                PyErr_Format(PyExc_TypeError, "%s() missing required keyword argument: '%s'", one->name.c_str(),
                             spec.name.c_str());
                return nullptr;
            }
            continue;
        }
        if (!host::put_one_parameter(one->name, *op, spec, value, params, refuse_as_a_type_error))
            return nullptr;
    }

    operators::OperatorResult answer;
    host::PythonSink written;
    operators::CallStatus status = operators::CallStatus::Ran;
    try {
        status = operators::OperatorDoor::instance().call_in_script(one->registry_name, params, answer, &written);
    } catch (const std::exception &thrown) {
        raise_a_throw(thrown.what(), g_operator_error);
        return nullptr;
    } catch (...) {
        raise_a_throw("", g_operator_error);
        return nullptr;
    }
    switch (status) {
    case operators::CallStatus::UnknownOperator:
        PyErr_Format(PyExc_AttributeError, "mmdm.ops has no operator named '%s'", one->name.c_str());
        return nullptr;
    case operators::CallStatus::InvalidParams:
    case operators::CallStatus::FlagScopeRefused:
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
            TextBuilder().literal("operator '").literal(one->name).literal("' failed: ").literal(answer.error).take();
        PyErr_SetString(g_operator_error, failed.c_str());
        return nullptr;
    }
    return the_data_of(written);
}

PyModuleDef kOpsModuleDefinition = {
    PyModuleDef_HEAD_INIT, kOpsModuleName, kOpsModuleDoc, -1, nullptr, nullptr, nullptr, nullptr, nullptr,
};

bool attach_the_functions(PyObject *ops_module) {
    PyObject *all = PyList_New(0);
    if (all == nullptr)
        return false;
    for (std::unique_ptr<AnOperator> &held : the_table()) {
        AnOperator &one = *held;
        PyObject *self = PyCapsule_New(&one, kAnOperatorCapsule, nullptr);
        if (self == nullptr) {
            Py_DECREF(all);
            return false;
        }
        one.function = PyCFunction_NewEx(&one.definition, self, g_ops_module_name);
        Py_DECREF(self);
        if (one.function == nullptr) {
            Py_DECREF(all);
            return false;
        }
        if (PyModule_AddObjectRef(ops_module, one.name.c_str(), one.function) != 0) {
            Py_DECREF(all);
            return false;
        }
        if (one.visible) {
            PyObject *named = PyUnicode_FromString(one.name.c_str());
            if (named == nullptr || PyList_Append(all, named) != 0) {
                Py_XDECREF(named);
                Py_DECREF(all);
                return false;
            }
            Py_DECREF(named);
        }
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
    g_ops_module_name = PyUnicode_FromString(kOpsModuleName);
    if (g_ops_module_name == nullptr)
        return false;

    std::vector<std::unique_ptr<AnOperator>> &table = the_table();
    table.clear();
    for (const std::string &name : operators::Registry::instance().names()) {
        const operators::Operator *op = operators::Registry::instance().find(name);
        if (op == nullptr)
            continue;
        std::unique_ptr<AnOperator> one(new AnOperator());
        fill_signature(*one, *op);
        table.push_back(std::move(one));
    }

    PyObject *ops_module = PyModule_Create(&kOpsModuleDefinition);
    if (ops_module == nullptr)
        return false;
    if (!attach_the_functions(ops_module) ||
        PyModule_AddStringConstant(ops_module, "__package__", kThePackageName) != 0) {
        Py_DECREF(ops_module);
        return false;
    }
    PyObject *modules = PyImport_GetModuleDict();
    if (modules == nullptr || PyDict_SetItemString(modules, kOpsModuleName, ops_module) != 0 ||
        PyObject_SetAttrString(mmdm_module, "ops", ops_module) != 0) {
        Py_DECREF(ops_module);
        return false;
    }
    Py_DECREF(ops_module);
    return true;
}

}
