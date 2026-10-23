#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

#include <string>
#include <vector>

#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <Python.h>

namespace mmdm {

SessionAccess *g_session_access = nullptr;

mmdm::CallStatus run_the_operator_here(SessionAccess *access, const std::string &operator_name,
                                       const mmdm::Params &params, mmdm::OperatorResult &out, std::string *problem) {
    InteractionContext context;
    InteractionContext *borrowed = access == nullptr ? nullptr : &context;
    if (access != nullptr)
        access->borrow_interaction_context(operator_name, &context);
    return call_operator(operator_name, params, out, Way::Invoke, borrowed, problem);
}

mmdm::CallStatus SessionAccess::run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                                 mmdm::OperatorResult &out, std::string *problem) {
    return run_the_operator_here(this, operator_name, params, out, problem);
}

void set_session_access(SessionAccess *access) { g_session_access = access; }
void clear_session_access() { g_session_access = nullptr; }
SessionAccess *bound_session_access() { return g_session_access; }

namespace {

std::string g_display_output;

}

// sys.stdout 必须写穿到真的 stdout：脚本入口的判据钉着 READ/SCRUB/SELECT/KEYPOSE/UNDO 那几行出现在进程 stdout 上。

namespace {

PyObject *g_script_stdout_sink = nullptr;
PyObject *g_script_stdout_capture = nullptr;
bool g_script_stdout_installed = false;
bool g_script_stdout_forwarded = false;

PyObject *append_value_as_utf8(PyObject *value, std::string *out) {
    PyObject *unicode = PyUnicode_Check(value) ? Py_NewRef(value) : PyObject_Str(value);
    if (unicode == nullptr)
        return nullptr;
    Py_ssize_t size = 0;
    const char *body = PyUnicode_AsUTF8AndSize(unicode, &size);
    if (body == nullptr) {
        Py_DECREF(unicode);
        return nullptr;
    }
    out->append(body, static_cast<std::size_t>(size));
    return unicode;
}

PyObject *script_stdout_write(PyObject *, PyObject *args) {
    PyObject *value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value))
        return nullptr;
    std::string piece;
    bool counted = true;
    PyObject *holder = append_value_as_utf8(value, &piece);
    if (holder == nullptr) {
        PyErr_Clear();
        if (PyBytes_Check(value)) {
            char *bytes = nullptr;
            Py_ssize_t size = 0;
            if (PyBytes_AsStringAndSize(value, &bytes, &size) == 0 && bytes != nullptr) {
                piece.assign(bytes, static_cast<std::size_t>(size));
            } else {
                PyErr_Clear();
                counted = false;
            }
        } else {
            counted = false;
        }
    } else {
        Py_DECREF(holder);
    }
    if (counted)
        g_display_output += piece;
    if (g_script_stdout_sink != nullptr && g_script_stdout_sink != Py_None) {
        PyObject *forwarded = PyObject_CallMethod(g_script_stdout_sink, "write", "O", value);
        if (forwarded == nullptr) {
            PyErr_Clear();
        } else {
            Py_DECREF(forwarded);
            g_script_stdout_forwarded = true;
            PyObject *flushed = PyObject_CallMethod(g_script_stdout_sink, "flush", nullptr);
            if (flushed == nullptr) {
                PyErr_Clear();
            } else {
                Py_DECREF(flushed);
            }
        }
    }
    return PyLong_FromSsize_t(static_cast<Py_ssize_t>(counted ? piece.size() : 0));
}

PyObject *script_stdout_flush(PyObject *, PyObject *) {
    if (g_script_stdout_sink != nullptr && g_script_stdout_sink != Py_None) {
        PyObject *flushed = PyObject_CallMethod(g_script_stdout_sink, "flush", nullptr);
        if (flushed == nullptr) {
            PyErr_Clear();
        } else {
            Py_DECREF(flushed);
        }
    }
    Py_RETURN_NONE;
}

PyObject *make_script_stdout_capture() {
    static PyMethodDef methods[] = {
        {"write", script_stdout_write, METH_VARARGS,
         "write(text) -> int: the text goes into the verdict and on to the real standard output"},
        {"flush", script_stdout_flush, METH_NOARGS,
         "flush() -> None: flush the real standard output this one writes through to"},
        {nullptr, nullptr, 0, nullptr},
    };
    PyType_Slot slots[] = {
        {Py_tp_doc, const_cast<char *>("what this execution's print() goes to: the same bytes reach the real "
                                       "standard output and the verdict text")},
        {Py_tp_methods, methods},
        {0, nullptr},
    };
    static PyType_Spec spec = {
        "_ScriptStdout", sizeof(PyObject), 0, Py_TPFLAGS_DEFAULT, slots,
    };
    static PyObject *type = nullptr;
    if (type == nullptr) {
        type = PyType_FromSpec(&spec);
        if (type == nullptr)
            return nullptr;
    }
    return PyObject_CallNoArgs(type);
}

bool install_script_stdout_capture() {
    if (g_script_stdout_installed)
        return false;
    PyObject *original = PySys_GetObject("stdout");
    PyObject *real = (original == nullptr || original == Py_None) ? Py_None : original;
    PyObject *capture = make_script_stdout_capture();
    if (capture == nullptr) {
        PyErr_Clear();
        return false;
    }
    if (PySys_SetObject("stdout", capture) != 0) {
        PyErr_Clear();
        Py_DECREF(capture);
        return false;
    }
    Py_INCREF(capture);
    Py_INCREF(real);
    g_script_stdout_sink = real;
    g_script_stdout_capture = capture;
    g_script_stdout_installed = true;
    return true;
}

void restore_script_stdout_capture() {
    if (!g_script_stdout_installed)
        return;
    PyObject *original = g_script_stdout_sink == nullptr ? Py_None : g_script_stdout_sink;
    if (PySys_SetObject("stdout", original) != 0)
        PyErr_Clear();
    Py_XDECREF(g_script_stdout_sink);
    Py_XDECREF(g_script_stdout_capture);
    g_script_stdout_sink = nullptr;
    g_script_stdout_capture = nullptr;
    g_script_stdout_installed = false;
}

class ScriptStdoutCapture {
  public:
    ScriptStdoutCapture() : installed_(install_script_stdout_capture()) {}
    ~ScriptStdoutCapture() { restore_script_stdout_capture(); }
    ScriptStdoutCapture(const ScriptStdoutCapture &) = delete;
    ScriptStdoutCapture &operator=(const ScriptStdoutCapture &) = delete;

    bool installed() const { return installed_; }

  private:
    bool installed_ = false;
};

}

namespace {

// 一次 fetch 取三样并先清错误指示器，否则 import traceback 在已有错的状态下失败，traceback 变空。

int classify_pending(std::string *headline, std::string *text) {
    if (PyErr_Occurred() == nullptr)
        return 0;
    PyObject *type = nullptr;
    PyObject *value = nullptr;
    PyObject *trace = nullptr;
    PyErr_Fetch(&type, &value, &trace);
    PyErr_NormalizeException(&type, &value, &trace);
    if (headline != nullptr) {
        headline->clear();
        if (value != nullptr) {
            PyObject *shown = PyObject_Str(value);
            if (shown != nullptr) {
                const char *body = PyUnicode_AsUTF8(shown);
                if (body != nullptr)
                    *headline = body;
                Py_DECREF(shown);
            } else {
                PyErr_Clear();
            }
        }
    }
    int code = 0;
    if (value != nullptr && g_refusal_types != nullptr) {
        const int matches = PyObject_IsInstance(value, g_refusal_types);
        if (matches > 0) {
            PyObject *attr = PyObject_GetAttrString(value, "exit_code");
            if (attr != nullptr && PyLong_Check(attr)) {
                const long number = PyLong_AsLong(attr);
                if (number > 0 && PyErr_Occurred() == nullptr)
                    code = static_cast<int>(number);
            }
            Py_XDECREF(attr);
            PyErr_Clear();
        } else {
            PyErr_Clear();
        }
    }
    PyObject *module = PyImport_ImportModule("traceback");
    if (module == nullptr) {
        PyErr_Clear();
    } else {
        PyObject *formatter = PyObject_GetAttrString(module, "format_exception");
        Py_DECREF(module);
        if (formatter == nullptr) {
            PyErr_Clear();
        } else {
            PyObject *lines = PyObject_CallFunctionObjArgs(formatter, type == nullptr ? Py_None : type,
                                                           value == nullptr ? Py_None : value,
                                                           trace == nullptr ? Py_None : trace, nullptr);
            Py_DECREF(formatter);
            if (lines == nullptr) {
                PyErr_Clear();
            } else {
                const Py_ssize_t count = PySequence_Size(lines);
                for (Py_ssize_t i = 0; i < count; ++i) {
                    PyObject *item = PySequence_GetItem(lines, i);
                    if (item == nullptr) {
                        PyErr_Clear();
                        continue;
                    }
                    const char *body = PyUnicode_AsUTF8(item);
                    if (body != nullptr && text != nullptr)
                        text->append(body);
                    Py_DECREF(item);
                }
                Py_DECREF(lines);
            }
        }
    }
    Py_XDECREF(type);
    Py_XDECREF(value);
    Py_XDECREF(trace);
    PyErr_Clear();
    return code;
}

}

ScriptInterpreter::ScriptInterpreter() = default;

ScriptInterpreter::~ScriptInterpreter() {
    clear_session_access();
    if (globals_ != nullptr)
        Py_DECREF(globals_);
    globals_ = nullptr;
    host_.reset();
}

bool ScriptInterpreter::ready() const { return host_ != nullptr && host_->ok(); }

const std::string &ScriptInterpreter::problem() const {
    static const std::string kNone;
    if (host_ == nullptr || host_->ok())
        return kNone;
    return host_->problem();
}

ScriptReport ScriptInterpreter::run(const std::string &code) {
    ScriptReport report;
    if (host_ == nullptr)
        host_ = std::make_unique<PythonHost>();
    if (!host_->ok()) {
        report.refused = true;
        report.exit_code = exit_code_refused();
        report.refusal = host_->problem();
        report.text = host_->problem();
        return report;
    }
    if (globals_ == nullptr) {
        globals_ = host_->fresh_globals();
        if (globals_ == nullptr) {
            report.refused = true;
            report.exit_code = exit_code_refused();
            report.refusal = "this front end cannot get a namespace from the embedded interpreter";
            report.text = report.refusal;
            return report;
        }
    }
    report.ready = true;
    // 起步前清掉上一次残留的中断旗标：没人按过的打断不许落在这一条执行上。

    if (PyErr_CheckSignals() != 0)
        PyErr_Clear();
    SessionAccess *access = g_session_access;
    std::vector<std::string> before;
    if (access != nullptr)
        before = access->session_account();
    g_display_output.clear();
    g_script_stdout_forwarded = false;

    {
        const ScriptStdoutCapture capture;
        (void)capture;

        PyObject *compiled = Py_CompileString(code.c_str(), "<console>", Py_eval_input);
        bool expression = compiled != nullptr;
        if (!expression) {
            if (!PyErr_ExceptionMatches(PyExc_SyntaxError)) {
                report.problem = "the embedded interpreter cannot compile this line";
                report.refused = true;
                report.exit_code = exit_code_refused();
                report.refusal = report.problem;
                report.text = report.problem;
                PyErr_Clear();
                return report;
            }
            PyErr_Clear();
            compiled = Py_CompileString(code.c_str(), "<console>", Py_file_input);
        }
        PyObject *object = compiled == nullptr ? nullptr : PyEval_EvalCode(compiled, globals_, globals_);
        Py_XDECREF(compiled);
        if (object != nullptr && expression && object != Py_None) {
            PyObject *shown = PyObject_Repr(object);
            if (shown != nullptr) {
                const char *body = PyUnicode_AsUTF8(shown);
                if (body != nullptr)
                    g_display_output += std::string(body) + "\n";
                Py_DECREF(shown);
            } else {
                PyErr_Clear();
            }
        }
        if (object == nullptr) {
            const bool watch = g_script_stdout_installed;
            if (watch)
                restore_script_stdout_capture();
            std::string headline;
            const int refusal_code = classify_pending(&headline, &report.traceback);
            if (watch)
                install_script_stdout_capture();
            report.ran = true;
            report.text = g_display_output;
            if (refusal_code > 0) {
                report.refused = true;
                report.exit_code = refusal_code;
                report.refusal = headline;
            } else {
                report.exit_code = exit_code_judged(false);
            }
        } else {
            Py_DECREF(object);
            report.ran = true;
            report.exit_code = exit_code_judged(true);
            report.text = g_display_output;
        }
    }
    ++executions_;

    if (access != nullptr) {
        const std::vector<std::string> after = access->session_account();
        report.account_before = before.size();
        report.account_after = after.size();
        for (std::size_t i = before.size(); i < after.size(); ++i)
            report.account_lines.push_back(after[i]);
    }
    return report;
}

mmdm::ScriptRecordLine script_record_line(const std::string &code, const ScriptReport &report) {
    ScriptRecordLine line;
    line.code = mmdm::one_line(code);
    std::string verdict;
    if (report.refused) {
        verdict = report.refusal;
    } else {
        verdict = report.text;
        if (!report.traceback.empty()) {
            if (!verdict.empty() && verdict[verdict.size() - 1] != '\n')
                verdict += "\n";
            verdict += report.traceback;
        }
    }
    if (verdict.empty())
        verdict = "(no output)";
    line.verdict = mmdm::one_line(verdict);
    line.judged_yes = report.ran && report.exit_code == exit_code_judged(true);
    return line;
}

bool script_stdout_was_forwarded() { return g_script_stdout_forwarded; }

void interrupt_running_script() { PyErr_SetInterrupt(); }

}
