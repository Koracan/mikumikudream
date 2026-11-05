#include "cli/embedded_python.h"

#include "gui/interface_layer_operators.h"
#include "operators/registry.h"

#include <Python.h>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

PyObject *g_context_refused = nullptr;

const char kModuleDoc[] = "mmdm_gui: the window layer's own entries for the Python this front end is driving.\n"
                          "\n"
                          "ask_choice(question, options) -> str\n"
                          "  Asks one question whose answers are the ones in options, and returns the answer. The\n"
                          "  answer is fed by whatever drives this front end (the answer queue); when there is no\n"
                          "  answer that is a named refusal and nothing was done - nothing is guessed or defaulted.\n"
                          "ask_path(kind) -> str\n"
                          "  Asks for one path the way the window's own file dialog does (kind names one of the\n"
                          "  declared kinds of dialog); the answer comes from the same queue and is checked by the\n"
                          "  same code the window's own dialogs go through.\n"
                          "\n"
                          "This module exists only where the window layer does: in a front end with no window layer\n"
                          "the import itself fails by name (\"this front end has no window layer\").";

const std::vector<PythonEntryDecl> &ui_entries() {
    static const std::vector<PythonEntryDecl> table = {
        {"ask_choice", true, "ask the person one question out of a closed set of answers and wait for the answer"},
        {"ask_path", true, "ask the person for a path, the way the window's own file dialog does"},
    };
    return table;
}

const std::vector<PythonRefusalDecl> &ui_refusals() {
    static const std::vector<PythonRefusalDecl> table = {
        mmdm::python_module_refusal(CallStatus::ContextRefused),
    };
    return table;
}

void write_report(const std::vector<std::string> &lines) {
    if (lines.empty())
        return;
    PyObject *stream = PySys_GetObject("stdout");
    if (stream == nullptr || stream == Py_None)
        return;
    for (const std::string &line : lines) {
        PyObject *written = PyObject_CallMethod(stream, "write", "s", (line + "\n").c_str());
        if (written == nullptr) {
            PyErr_Clear();
            return;
        }
        Py_DECREF(written);
    }
}

PyObject *deliver(const mmdm::UiAskAnswer &answer) {
    write_report(answer.report);
    if (answer.refused) {
        PyErr_SetString(g_context_refused, answer.refusal.c_str());
        return nullptr;
    }
    return PyUnicode_FromString(answer.answer.c_str());
}

PyObject *refuse_without_a_window_layer(const char *entry) {
    PyErr_SetString(g_context_refused, mmdm::no_window_refusal(entry).c_str());
    return nullptr;
}

PyObject *py_ask_choice(PyObject *, PyObject *args) {
    PyObject *question = nullptr;
    PyObject *options = nullptr;
    if (!PyArg_UnpackTuple(args, "ask_choice", 2, 2, &question, &options))
        return nullptr;
    if (!PyUnicode_Check(question)) {
        PyErr_SetString(PyExc_TypeError, "ask_choice(question, options): question must be a str");
        return nullptr;
    }
    const char *asked = PyUnicode_AsUTF8(question);
    if (asked == nullptr)
        return nullptr;
    std::vector<std::string> answers;
    PyObject *iterator = PyObject_GetIter(options);
    if (iterator == nullptr) {
        PyErr_Clear();
        PyErr_SetString(PyExc_TypeError, "ask_choice(question, options): options must be a sequence of str");
        return nullptr;
    }
    while (PyObject *item = PyIter_Next(iterator)) {
        if (!PyUnicode_Check(item)) {
            Py_DECREF(item);
            Py_DECREF(iterator);
            PyErr_SetString(PyExc_TypeError, "ask_choice(question, options): every answer in options must be a str");
            return nullptr;
        }
        const char *body = PyUnicode_AsUTF8(item);
        if (body == nullptr) {
            Py_DECREF(item);
            Py_DECREF(iterator);
            return nullptr;
        }
        answers.push_back(body);
        Py_DECREF(item);
    }
    Py_DECREF(iterator);
    if (PyErr_Occurred() != nullptr)
        return nullptr;
    if (answers.empty()) {
        PyErr_SetString(PyExc_ValueError, "ask_choice(question, options): options is empty, so this question cannot be "
                                          "answered; name the answers it takes");
        return nullptr;
    }
    SessionAccess *binding = bound_session_access();
    if (binding == nullptr)
        return refuse_without_a_window_layer("mmdm_gui.ask_choice");
    return deliver(binding->ask_choice(asked, answers));
}

//  答案那半是算子自己写的那一份数据（与 mmdm.invoke_operator 交给读者的同一份），这一格只取其中的路径。
PyObject *the_path_of_the_answer(const std::string &data_json) {
    PyObject *json_module = PyImport_ImportModule("json");
    if (json_module == nullptr) {
        PyErr_Clear();
        PyErr_SetString(g_context_refused, "mmdm_gui.ask_path: the answer's data cannot be read at all");
        return nullptr;
    }
    PyObject *parsed =
        PyObject_CallMethod(json_module, "loads", "s#", data_json.c_str(), static_cast<Py_ssize_t>(data_json.size()));
    Py_DECREF(json_module);
    if (parsed == nullptr) {
        PyErr_Clear();
        PyErr_SetString(g_context_refused, "mmdm_gui.ask_path: the answer's data is not one JSON object");
        return nullptr;
    }
    PyObject *path = PyDict_Check(parsed) ? PyDict_GetItemString(parsed, "path") : nullptr;
    if (path == nullptr || !PyUnicode_Check(path)) {
        Py_DECREF(parsed);
        PyErr_SetString(g_context_refused, "mmdm_gui.ask_path: the answer carries no path at all");
        return nullptr;
    }
    Py_INCREF(path);
    Py_DECREF(parsed);
    return path;
}

PyObject *py_ask_path(PyObject *, PyObject *args) {
    PyObject *kind = nullptr;
    if (!PyArg_UnpackTuple(args, "ask_path", 1, 1, &kind))
        return nullptr;
    if (!PyUnicode_Check(kind)) {
        PyErr_SetString(PyExc_TypeError, "ask_path(kind): kind must be a str");
        return nullptr;
    }
    const char *named = PyUnicode_AsUTF8(kind);
    if (named == nullptr)
        return nullptr;
    SessionAccess *binding = bound_session_access();
    if (binding == nullptr)
        return refuse_without_a_window_layer("mmdm_gui.ask_path");
    Params params;
    params["kind"] = named;
    OperatorResult result;
    std::string problem;
    const std::string name = mmdm::gui::kAskPathOperatorName;
    const CallStatus status =
        OperatorDoor::instance().call(name, params, result, binding->borrow_interaction_context(name), &problem);
    write_report(result.log);
    if (status != CallStatus::Ran || result.refused) {
        PyErr_SetString(g_context_refused, result.refusal.c_str());
        return nullptr;
    }
    if (!result.ok) {
        PyErr_SetString(PyExc_RuntimeError,
                        result.log.empty() ? "mmdm_gui.ask_path judged it no" : result.log.front().c_str());
        return nullptr;
    }
    return the_path_of_the_answer(result.data_json);
}

PyMethodDef kMethods[] = {
    {"ask_choice", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_ask_choice)), METH_VARARGS,
     "ask_choice(question, options) -> str: ask one question and return the answer"},
    {"ask_path", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_ask_path)), METH_VARARGS,
     "ask_path(kind) -> str: ask for one path of that kind of file dialog"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT, mmdm::ui_python_module_name(), kModuleDoc, -1, kMethods, nullptr, nullptr, nullptr, nullptr,
};

}

PyObject *PyInit_mmdm_gui() {
    PyObject *operators = PyImport_ImportModule(mmdm::python_module_name());
    if (operators == nullptr)
        return nullptr;
    const std::string refused_name = mmdm::python_module_refusal(CallStatus::ContextRefused).exception_name;
    PyObject *refused = PyObject_GetAttrString(operators, refused_name.c_str());
    Py_DECREF(operators);
    if (refused == nullptr)
        return nullptr;
    PyObject *module = PyModule_Create(&kModuleDef);
    if (module == nullptr) {
        Py_DECREF(refused);
        return nullptr;
    }
    g_context_refused = refused;
    if (PyModule_AddObject(module, refused_name.c_str(), refused) != 0) {
        Py_DECREF(refused);
        Py_DECREF(module);
        g_context_refused = nullptr;
        return nullptr;
    }
    return module;
}

namespace {

struct RegisterUiPythonModule {
    RegisterUiPythonModule() { mmdm::register_ui_python_module(&PyInit_mmdm_gui, ui_entries(), ui_refusals()); }
};

RegisterUiPythonModule g_registration;

}

}
}
