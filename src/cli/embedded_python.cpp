#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

#include <atomic>
#include <cmath>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <Python.h>

namespace mmdm {

SessionAccess *g_session_access = nullptr;

void set_session_access(SessionAccess *access) { g_session_access = access; }
void clear_session_access() { g_session_access = nullptr; }

SessionAccess *bound_session_access() { return g_session_access; }

namespace {

std::string g_display_output;
std::string g_display_errors;

//  打断是另一条线程提的（端口那一条），这一条执行只读它：谁提的、提在谁身上由提的人说，
//  这里只记「这一条跑着的时候有人提过」。
std::atomic<bool> g_interrupt_requested{false};

}

// sys.stdout 必须写穿到真的 stdout：脚本入口的判据钉着 READ/SCRUB/SELECT/KEYPOSE/UNDO 那几行出现在进程 stdout 上。

namespace {

PyObject *g_script_stdout_sink = nullptr;
PyObject *g_script_stdout_capture = nullptr;
bool g_script_stdout_installed = false;
bool g_script_stdout_forwarded = false;

PyObject *g_script_stderr_original = nullptr;
PyObject *g_script_stderr_capture = nullptr;
bool g_script_stderr_installed = false;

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

//  写进来的那一件东西变成文字只有这一处：两个流收的是同一件事，例外也一样（bytes 原样，别的 str()）。

bool text_of_one_write(PyObject *value, std::string *out) {
    PyObject *holder = append_value_as_utf8(value, out);
    if (holder != nullptr) {
        Py_DECREF(holder);
        return true;
    }
    PyErr_Clear();
    if (!PyBytes_Check(value))
        return false;
    char *bytes = nullptr;
    Py_ssize_t size = 0;
    if (PyBytes_AsStringAndSize(value, &bytes, &size) != 0 || bytes == nullptr) {
        PyErr_Clear();
        return false;
    }
    out->assign(bytes, static_cast<std::size_t>(size));
    return true;
}

PyObject *script_stdout_write(PyObject *, PyObject *args) {
    PyObject *value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value))
        return nullptr;
    std::string piece;
    const bool counted = text_of_one_write(value, &piece);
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

//  stderr 这一侧不收写穿：它写下的文字就是这一次的答案，真的 stderr 由交答案的那一方决定要不要再说一遍。

PyObject *script_stderr_write(PyObject *, PyObject *args) {
    PyObject *value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value))
        return nullptr;
    std::string piece;
    const bool counted = text_of_one_write(value, &piece);
    if (counted)
        g_display_errors += piece;
    return PyLong_FromSsize_t(static_cast<Py_ssize_t>(counted ? piece.size() : 0));
}

PyObject *script_stderr_flush(PyObject *, PyObject *) { Py_RETURN_NONE; }

PyObject *make_script_stderr_capture() {
    static PyMethodDef methods[] = {
        {"write", script_stderr_write, METH_VARARGS, "write(text) -> int: the text goes into this execution's stderr"},
        {"flush", script_stderr_flush, METH_NOARGS, "flush() -> None: this capture keeps nothing back"},
        {nullptr, nullptr, 0, nullptr},
    };
    PyType_Slot slots[] = {
        {Py_tp_doc, const_cast<char *>("what this execution's sys.stderr writes to: the same text the verdict hands "
                                       "back as stderr")},
        {Py_tp_methods, methods},
        {0, nullptr},
    };
    static PyType_Spec spec = {
        "_ScriptStderr", sizeof(PyObject), 0, Py_TPFLAGS_DEFAULT, slots,
    };
    static PyObject *type = nullptr;
    if (type == nullptr) {
        type = PyType_FromSpec(&spec);
        if (type == nullptr)
            return nullptr;
    }
    return PyObject_CallNoArgs(type);
}

bool install_script_stderr_capture() {
    if (g_script_stderr_installed)
        return false;
    PyObject *original = PySys_GetObject("stderr");
    PyObject *real = (original == nullptr || original == Py_None) ? Py_None : original;
    PyObject *capture = make_script_stderr_capture();
    if (capture == nullptr) {
        PyErr_Clear();
        return false;
    }
    if (PySys_SetObject("stderr", capture) != 0) {
        PyErr_Clear();
        Py_DECREF(capture);
        return false;
    }
    Py_INCREF(capture);
    Py_INCREF(real);
    g_script_stderr_original = real;
    g_script_stderr_capture = capture;
    g_script_stderr_installed = true;
    return true;
}

void restore_script_stderr_capture() {
    if (!g_script_stderr_installed)
        return;
    PyObject *original = g_script_stderr_original == nullptr ? Py_None : g_script_stderr_original;
    if (PySys_SetObject("stderr", original) != 0)
        PyErr_Clear();
    Py_XDECREF(g_script_stderr_original);
    Py_XDECREF(g_script_stderr_capture);
    g_script_stderr_original = nullptr;
    g_script_stderr_capture = nullptr;
    g_script_stderr_installed = false;
}

class ScriptStderrCapture {
  public:
    ScriptStderrCapture() : installed_(install_script_stderr_capture()) {}
    ~ScriptStderrCapture() { restore_script_stderr_capture(); }
    ScriptStderrCapture(const ScriptStderrCapture &) = delete;
    ScriptStderrCapture &operator=(const ScriptStderrCapture &) = delete;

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

bool preset_result_global(PyObject *globals) {
    if (globals == nullptr || !PyDict_Check(globals))
        return false;
    PyObject *empty = PyDict_New();
    if (empty == nullptr)
        return false;
    const int stored = PyDict_SetItemString(globals, "result", empty);
    Py_DECREF(empty);
    return stored == 0;
}

namespace {

//  result 那一格：命名空间里那个全局变量写成 JSON。写的那一层要知道自己在哪条路径上，报错才点得出是哪个键；
//  同一个深度也是自指容器的闸门，否则一条自指的 list 会把这一次执行（和它占着的那条线程）拖死。

const std::size_t kResultDepthLimit = 128;

std::string the_type_of(PyObject *value) {
    const char *name = value == nullptr ? nullptr : Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("a value of no named type") : std::string(name);
}

std::string a_keyed_path(const std::string &path, const std::string &key) {
    return path + "[" + json::quote(key) + "]";
}

std::string an_indexed_path(const std::string &path, Py_ssize_t index) {
    return path + "[" + std::to_string(static_cast<long long>(index)) + "]";
}

bool write_json(PyObject *value, const std::string &path, std::size_t depth, std::string *out, std::string *problem) {
    if (depth > kResultDepthLimit) {
        *problem = "the value at " + path + " nests deeper than " + std::to_string(kResultDepthLimit) +
                   " levels (or it refers to itself), so it has no JSON text";
        return false;
    }
    if (value == Py_None) {
        *out += "null";
        return true;
    }
    if (PyBool_Check(value)) {
        *out += value == Py_True ? "true" : "false";
        return true;
    }
    if (PyUnicode_Check(value)) {
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr) {
            PyErr_Clear();
            *problem = "the str at " + path + " cannot be read as UTF-8";
            return false;
        }
        *out += json::quote(std::string(body, static_cast<std::size_t>(size)));
        return true;
    }
    if (PyLong_Check(value)) {
        PyObject *text = PyObject_Str(value);
        const char *body = text == nullptr ? nullptr : PyUnicode_AsUTF8(text);
        if (body == nullptr) {
            PyErr_Clear();
            Py_XDECREF(text);
            *problem = "the int at " + path + " cannot be written out";
            return false;
        }
        *out += body;
        Py_DECREF(text);
        return true;
    }
    if (PyFloat_Check(value)) {
        const double number = PyFloat_AsDouble(value);
        if (PyErr_Occurred() != nullptr) {
            PyErr_Clear();
            *problem = "the float at " + path + " cannot be read";
            return false;
        }
        if (!std::isfinite(number)) {
            *problem = "the float at " + path + " is not finite, and JSON carries no NaN or Infinity";
            return false;
        }
        *out += json::number(number);
        return true;
    }
    if (PyList_Check(value) || PyTuple_Check(value)) {
        const Py_ssize_t count = PySequence_Size(value);
        if (count < 0) {
            PyErr_Clear();
            *problem = "the sequence at " + path + " has no readable length";
            return false;
        }
        *out += "[";
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(value, i);
            if (item == nullptr) {
                PyErr_Clear();
                *problem = "the item at " + an_indexed_path(path, i) + " cannot be read";
                return false;
            }
            if (i != 0)
                *out += ",";
            const bool written = write_json(item, an_indexed_path(path, i), depth + 1, out, problem);
            Py_DECREF(item);
            if (!written)
                return false;
        }
        *out += "]";
        return true;
    }
    if (PyDict_Check(value)) {
        *out += "{";
        PyObject *key = nullptr;
        PyObject *item = nullptr;
        Py_ssize_t position = 0;
        bool first = true;
        while (PyDict_Next(value, &position, &key, &item)) {
            if (!PyUnicode_Check(key)) {
                *problem = "an object at " + path + " has a key of type " + the_type_of(key) +
                           ", and JSON object keys are strings";
                return false;
            }
            Py_ssize_t size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(key, &size);
            if (body == nullptr) {
                PyErr_Clear();
                *problem = "the object at " + path + " has a key that cannot be read as UTF-8";
                return false;
            }
            const std::string name(body, static_cast<std::size_t>(size));
            if (!first)
                *out += ",";
            first = false;
            *out += json::quote(name);
            *out += ":";
            if (!write_json(item, a_keyed_path(path, name), depth + 1, out, problem))
                return false;
        }
        *out += "}";
        return true;
    }
    *problem = "the value at " + path + " is of type " + the_type_of(value) + ", which has no JSON text";
    return false;
}

//  跑完（抛了也跑完）照读那一格：脚本抛之前塞进去的东西一起交回，写不成的那一条替换掉整个 result。

void fill_the_result_cells(PyObject *globals, ScriptReport *report) {
    report->result_json = "{}";
    report->result_problem.clear();
    if (globals == nullptr || !PyDict_Check(globals))
        return;
    PyObject *value = PyDict_GetItemString(globals, "result");
    if (value == nullptr) {
        PyErr_Clear();
        return;
    }
    std::string text;
    std::string problem;
    if (!write_json(value, "result", 0, &text, &problem)) {
        report->result_json.clear();
        report->result_problem = std::move(problem);
        if (PyErr_Occurred() != nullptr)
            PyErr_Clear();
        return;
    }
    report->result_json = std::move(text);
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

ScriptReport ScriptInterpreter::run(const std::string &code) { return run_source(code, "<console>", false); }

ScriptReport ScriptInterpreter::run_source(const std::string &code, const std::string &filename, bool program) {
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

    g_interrupt_requested.store(false);
    if (PyErr_CheckSignals() != 0)
        PyErr_Clear();
    g_display_output.clear();
    g_display_errors.clear();
    g_script_stdout_forwarded = false;
    if (!preset_result_global(globals_))
        PyErr_Clear();

    bool crashed = false;
    {
        const ScriptStdoutCapture capture;
        const ScriptStderrCapture errors;
        (void)capture;
        (void)errors;

        PyObject *compiled = program ? nullptr : Py_CompileString(code.c_str(), filename.c_str(), Py_eval_input);
        bool expression = compiled != nullptr;
        if (!expression) {
            if (!program && !PyErr_ExceptionMatches(PyExc_SyntaxError)) {
                report.problem = "the embedded interpreter cannot compile this line";
                report.refused = true;
                report.exit_code = exit_code_refused();
                report.refusal = report.problem;
                report.text = report.problem;
                PyErr_Clear();
                return report;
            }
            PyErr_Clear();
            compiled = Py_CompileString(code.c_str(), filename.c_str(), Py_file_input);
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
            crashed = true;
            const bool watch = g_script_stdout_installed;
            const bool errors_watched = g_script_stderr_installed;
            if (watch)
                restore_script_stdout_capture();
            if (errors_watched)
                restore_script_stderr_capture();
            std::string headline;
            const int refusal_code = classify_pending(&headline, &report.traceback);
            if (watch)
                install_script_stdout_capture();
            if (errors_watched)
                install_script_stderr_capture();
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
    report.stderr_text = g_display_errors;
    if (!report.traceback.empty())
        report.stderr_text += report.traceback;
    report.interrupted = crashed && g_interrupt_requested.exchange(false);
    fill_the_result_cells(globals_, &report);
    ++executions_;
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

ScriptReport ScriptInterpreter::run_fresh(const std::string &code) {
    if (globals_ != nullptr)
        Py_DECREF(globals_);
    globals_ = nullptr;
    return run(code);
}

namespace {

//  目录里允许有不落在菜单上的模块（被别的脚本 import）：那一段脚本自己所在的目录要能在 sys.path 上，
//  否则"放在那里"对它没有用。已经在那里的不插第二次。
void the_script_directory_on_the_path(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    if (slash == std::string::npos || slash == 0)
        return;
    const std::string directory = path.substr(0, slash);
    PyObject *sys = PyImport_ImportModule("sys");
    if (sys == nullptr) {
        PyErr_Clear();
        return;
    }
    PyObject *entries = PyObject_GetAttrString(sys, "path");
    Py_DECREF(sys);
    if (entries == nullptr || !PyList_Check(entries)) {
        Py_XDECREF(entries);
        PyErr_Clear();
        return;
    }
    const Py_ssize_t count = PyList_Size(entries);
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *entry = PyList_GetItem(entries, i);
        const char *body = entry != nullptr && PyUnicode_Check(entry) ? PyUnicode_AsUTF8(entry) : nullptr;
        if (body != nullptr && directory == body) {
            Py_DECREF(entries);
            return;
        }
        PyErr_Clear();
    }
    PyObject *wanted = PyUnicode_FromString(directory.c_str());
    if (wanted == nullptr) {
        PyErr_Clear();
    } else {
        if (PyList_Insert(entries, 0, wanted) != 0)
            PyErr_Clear();
        Py_DECREF(wanted);
    }
    Py_DECREF(entries);
}

}

ScriptReport ScriptInterpreter::run_file(const std::string &path) {
    ScriptReport report;
    std::ifstream in(std::filesystem::u8path(path), std::ios::binary);
    if (!in) {
        report.refused = true;
        report.exit_code = exit_code_refused();
        report.refusal = "cannot read the script file: " + path;
        report.text = report.refusal;
        return report;
    }
    const std::string code((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (globals_ != nullptr)
        Py_DECREF(globals_);
    globals_ = nullptr;
    if (host_ == nullptr)
        host_ = std::make_unique<PythonHost>();
    if (host_->ok())
        the_script_directory_on_the_path(path);
    return run_source(code, path, true);
}

bool script_stdout_was_forwarded() { return g_script_stdout_forwarded; }

//  打断由别人提（端口那一条线程），所以这一句先把事实记下再置 CPython 那个旗标：只置旗标的执行
//  结束之后，谁也说不清它是被打断的还是自己抛的。

void interrupt_running_script() {
    g_interrupt_requested.store(true);
    PyErr_SetInterrupt();
}

}
