#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cmath>
#include <cstddef>
#include <deque>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/app_paths.h"
#include "core/path_text.h"
#include "core/json_writer.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "runtime/data_dirs.h"

#include <Python.h>

namespace mmdm {

namespace {

//  打断是另一条线程提的（端口那一条），这一条执行只读它：谁提的、提在谁身上由提的人说，
//  这里只记「这一条跑着的时候有人提过」。
std::atomic<bool> g_interrupt_requested{false};

//   PySide lets go of the interpreter's lock while a script stands inside a C++ method, so a run that hands control
//   back to the interpreter takes it again: the window's own event loop already holds it, and taking it twice costs
//   nothing.
class HoldTheInterpreter {
  public:
    HoldTheInterpreter() : state_(PyGILState_Ensure()) {}
    ~HoldTheInterpreter() { PyGILState_Release(state_); }
    HoldTheInterpreter(const HoldTheInterpreter &) = delete;
    HoldTheInterpreter &operator=(const HoldTheInterpreter &) = delete;

  private:
    PyGILState_STATE state_;
};

}

// sys.stdout 必须写穿到真的 stdout：脚本入口的判据钉着 READ/SCRUB/SELECT/KEYPOSE/UNDO 那几行出现在进程 stdout 上。

namespace {

PyObject *g_script_stdout_sink = nullptr;
PyObject *g_script_stdout_capture = nullptr;
bool g_script_stdout_installed = false;

PyObject *g_script_stderr_original = nullptr;
PyObject *g_script_stderr_capture = nullptr;
bool g_script_stderr_installed = false;

//  一次执行的文字只住它自己那一帧：脚本里再跑一段脚本（菜单行落回一条脚本、控制台里再叫一条算子）时，
//  内层压一帧、收尾弹掉，外层那一份原样还在 —— 于是这里是一叠帧，不是一个共用的格子。
struct ScriptStreamFrame {
    std::string text;
    std::string errors;
};

std::deque<ScriptStreamFrame> g_frames;
int g_stream_pause = 0;

ScriptStreamFrame *frame() { return g_frames.empty() ? nullptr : &g_frames.back(); }

std::string text() { return frame() == nullptr ? std::string() : frame()->text; }

std::string errors() { return frame() == nullptr ? std::string() : frame()->errors; }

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
    ScriptStreamFrame *stream = g_stream_pause == 0 ? frame() : nullptr;
    if (counted && stream != nullptr)
        stream->text += piece;
    if (g_script_stdout_sink != nullptr && g_script_stdout_sink != Py_None) {
        PyObject *forwarded = PyObject_CallMethod(g_script_stdout_sink, "write", "O", value);
        if (forwarded == nullptr) {
            PyErr_Clear();
        } else {
            Py_DECREF(forwarded);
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
    if (g_script_stdout_installed) {
        //  上一次执行可能把 sys.stdout 换成了别的东西（None、或者它放在一旁的那一份）：这一次照样从捕获开始，
        //  记帐不看它 —— 判据钉着"sys.stdout 是 None 时那一行 print 也要记下来"。
        if (PySys_GetObject("stdout") != g_script_stdout_capture &&
            PySys_SetObject("stdout", g_script_stdout_capture) != 0)
            PyErr_Clear();
        return false;
    }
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

//  stderr 这一侧不收写穿：它写下的文字就是这一次的答案，真的 stderr 由交答案的那一方决定要不要再说一遍。

PyObject *script_stderr_write(PyObject *, PyObject *args) {
    PyObject *value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value))
        return nullptr;
    std::string piece;
    const bool counted = text_of_one_write(value, &piece);
    ScriptStreamFrame *stream = g_stream_pause == 0 ? frame() : nullptr;
    if (counted && stream != nullptr)
        stream->errors += piece;
    if (stream == nullptr && g_script_stderr_original != nullptr && g_script_stderr_original != Py_None) {
        PyObject *written = PyObject_CallMethod(g_script_stderr_original, "write", "O", value);
        if (written == nullptr) {
            PyErr_Clear();
        } else {
            Py_DECREF(written);
        }
    }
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
    if (g_script_stderr_installed) {
        if (PySys_GetObject("stderr") != g_script_stderr_capture &&
            PySys_SetObject("stderr", g_script_stderr_capture) != 0)
            PyErr_Clear();
        return false;
    }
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

//  这一次执行的那一帧：开的时候压一帧，收的时候弹掉。捕获对象只有最外层那一次装 —— 内层不装也不卸，
//  它写进的是自己那一帧，于是外层收尾时拿回来的还是它自己那一份。
class ScriptStreams {
  public:
    ScriptStreams() : owns_stdout_(install_script_stdout_capture()), owns_stderr_(install_script_stderr_capture()) {
        g_frames.emplace_back();
    }
    ~ScriptStreams() {
        g_frames.pop_back();
        if (owns_stderr_)
            restore_script_stderr_capture();
        if (owns_stdout_)
            restore_script_stdout_capture();
    }
    ScriptStreams(const ScriptStreams &) = delete;
    ScriptStreams &operator=(const ScriptStreams &) = delete;

  private:
    bool owns_stdout_ = false;
    bool owns_stderr_ = false;
};

//  取错误那一小段（import traceback 自己可能说一句）时暂停记帐：那几句话照旧写穿到真的流上，不进这一帧。
class ScriptStreamPause {
  public:
    ScriptStreamPause() { ++g_stream_pause; }
    ~ScriptStreamPause() { --g_stream_pause; }
    ScriptStreamPause(const ScriptStreamPause &) = delete;
    ScriptStreamPause &operator=(const ScriptStreamPause &) = delete;
};

}

namespace {

void classify_exception(PyObject *type, PyObject *value, PyObject *trace, std::string *headline, std::string *text) {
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
}

// 一次 fetch 取三样并先清错误指示器，否则 import traceback 在已有错的状态下失败，traceback 变空。

void classify_pending(std::string *headline, std::string *text) {
    read_the_pending_failure(headline, text);
    if (PyErr_Occurred() != nullptr)
        PyErr_Clear();
}

}

void read_the_pending_failure(std::string *headline, std::string *traceback) {
    if (PyErr_Occurred() == nullptr)
        return;
    PyObject *type = nullptr;
    PyObject *value = nullptr;
    PyObject *trace = nullptr;
    PyErr_Fetch(&type, &value, &trace);
    PyErr_NormalizeException(&type, &value, &trace);
    classify_exception(type, value, trace, headline, traceback);
    PyErr_Restore(type, value, trace);
}

std::string the_last_line_of(const std::string &text) {
    std::string last;
    std::size_t start = 0;
    while (start < text.size()) {
        const std::size_t end = text.find('\n', start);
        const std::string line = text.substr(start, end == std::string::npos ? std::string::npos : end - start);
        if (line.find_first_not_of(" \t\r") != std::string::npos)
            last = line;
        if (end == std::string::npos)
            break;
        start = end + 1;
    }
    return last;
}

bool the_run_completed(const ScriptReport &report) {
    return report.ran && !report.refused && report.traceback.empty() && !report.interrupted;
}

std::string why_the_run_did_not_complete(const ScriptReport &report) {
    if (!report.refusal.empty())
        return report.refusal;
    const std::string last = the_last_line_of(report.traceback);
    if (!last.empty())
        return last;
    if (report.interrupted)
        return "this run was interrupted before it finished";
    return report.problem.empty() ? std::string("this run never started") : report.problem;
}

std::string text_of_a_report(const ScriptReport &report) {
    if (report.refused)
        return report.refusal.empty() ? std::string("the request was refused") : report.refusal;
    TextBuilder out;
    out.literal(report.text);
    if (!report.traceback.empty()) {
        if (!report.text.empty() && report.text[report.text.size() - 1] != '\n')
            out.literal("\n");
        out.literal(report.traceback);
    }
    return out.value().empty() ? std::string("(no output)") : out.take();
}

CommandFailure failure_of_a_command(PyObject *failure) {
    CommandFailure out;
    if (failure == nullptr || !PyExceptionInstance_Check(failure)) {
        out.line = "failed: a command failed, and the failure it failed with cannot be named";
        return out;
    }
    PyObject *trace = PyException_GetTraceback(failure);
    std::string headline;
    classify_exception(reinterpret_cast<PyObject *>(Py_TYPE(failure)), failure, trace, &headline, &out.traceback);
    Py_XDECREF(trace);
    //  An exception that says nothing is named by its class: a line reading 'failed:' and nothing after it would say
    //  only that something happened.
    const char *kind = Py_TYPE(failure)->tp_name;
    out.line = TextBuilder()
                   .literal("failed: ")
                   .literal(headline.empty() ? std::string(kind == nullptr ? "a failure" : kind) : headline)
                   .take();
    return out;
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

std::string type_of(PyObject *value) {
    const char *name = value == nullptr ? nullptr : Py_TYPE(value)->tp_name;
    return name == nullptr ? std::string("a value of no named type") : std::string(name);
}

std::string a_keyed_path(const std::string &path, const std::string &key) {
    return TextBuilder().literal(path).literal("[").text(key).literal("]").take();
}

std::string an_indexed_path(const std::string &path, Py_ssize_t index) {
    return TextBuilder().literal(path).literal("[").integer(index).literal("]").take();
}

bool write_json(PyObject *value, const std::string &path, std::size_t depth, TextBuilder &out, std::string *problem) {
    if (depth > kResultDepthLimit) {
        *problem = TextBuilder()
                       .literal("the value at ")
                       .literal(path)
                       .literal(" nests deeper than ")
                       .integer(static_cast<long long>(kResultDepthLimit))
                       .literal(" levels (or it refers to itself), so it has no JSON text")
                       .take();
        return false;
    }
    if (value == Py_None) {
        out.literal("null");
        return true;
    }
    if (PyBool_Check(value)) {
        out.literal(value == Py_True ? "true" : "false");
        return true;
    }
    if (PyUnicode_Check(value)) {
        Py_ssize_t size = 0;
        const char *body = PyUnicode_AsUTF8AndSize(value, &size);
        if (body == nullptr) {
            PyErr_Clear();
            *problem = TextBuilder().literal("the str at ").literal(path).literal(" cannot be read as UTF-8").take();
            return false;
        }
        out.text(std::string_view(body, static_cast<std::size_t>(size)));
        return true;
    }
    if (PyLong_Check(value)) {
        PyObject *text = PyObject_Str(value);
        const char *body = text == nullptr ? nullptr : PyUnicode_AsUTF8(text);
        if (body == nullptr) {
            PyErr_Clear();
            Py_XDECREF(text);
            *problem = TextBuilder().literal("the int at ").literal(path).literal(" cannot be written out").take();
            return false;
        }
        out.literal(body);
        Py_DECREF(text);
        return true;
    }
    if (PyFloat_Check(value)) {
        const double number = PyFloat_AsDouble(value);
        if (PyErr_Occurred() != nullptr) {
            PyErr_Clear();
            *problem = TextBuilder().literal("the float at ").literal(path).literal(" cannot be read").take();
            return false;
        }
        if (!std::isfinite(number)) {
            *problem = TextBuilder()
                           .literal("the float at ")
                           .literal(path)
                           .literal(" is not finite, and JSON carries no NaN or Infinity")
                           .take();
            return false;
        }
        out.number(number);
        return true;
    }
    if (PyList_Check(value) || PyTuple_Check(value)) {
        const Py_ssize_t count = PySequence_Size(value);
        if (count < 0) {
            PyErr_Clear();
            *problem =
                TextBuilder().literal("the sequence at ").literal(path).literal(" has no readable length").take();
            return false;
        }
        out.literal("[");
        for (Py_ssize_t i = 0; i < count; ++i) {
            PyObject *item = PySequence_GetItem(value, i);
            if (item == nullptr) {
                PyErr_Clear();
                *problem = TextBuilder()
                               .literal("the item at ")
                               .literal(an_indexed_path(path, i))
                               .literal(" cannot be read")
                               .take();
                return false;
            }
            if (i != 0)
                out.literal(",");
            const bool written = write_json(item, an_indexed_path(path, i), depth + 1, out, problem);
            Py_DECREF(item);
            if (!written)
                return false;
        }
        out.literal("]");
        return true;
    }
    if (PyDict_Check(value)) {
        out.literal("{");
        PyObject *key = nullptr;
        PyObject *item = nullptr;
        Py_ssize_t position = 0;
        bool first = true;
        while (PyDict_Next(value, &position, &key, &item)) {
            if (!PyUnicode_Check(key)) {
                *problem = TextBuilder()
                               .literal("an object at ")
                               .literal(path)
                               .literal(" has a key of type ")
                               .literal(type_of(key))
                               .literal(", and JSON object keys are strings")
                               .take();
                return false;
            }
            Py_ssize_t size = 0;
            const char *body = PyUnicode_AsUTF8AndSize(key, &size);
            if (body == nullptr) {
                PyErr_Clear();
                *problem = TextBuilder()
                               .literal("the object at ")
                               .literal(path)
                               .literal(" has a key that cannot be read as UTF-8")
                               .take();
                return false;
            }
            const std::string name(body, static_cast<std::size_t>(size));
            if (!first)
                out.literal(",");
            first = false;
            out.text(name);
            out.literal(":");
            if (!write_json(item, a_keyed_path(path, name), depth + 1, out, problem))
                return false;
        }
        out.literal("}");
        return true;
    }
    *problem = TextBuilder()
                   .literal("the value at ")
                   .literal(path)
                   .literal(" is of type ")
                   .literal(type_of(value))
                   .literal(", which has no JSON text")
                   .take();
    return false;
}

//  跑完（抛了也跑完）照读那一格：脚本抛之前塞进去的东西一起交回，写不成的那一条替换掉整个 result。

void fill_result_cells(PyObject *globals, ScriptReport *report) {
    report->result_json = "{}";
    report->result_problem.clear();
    if (globals == nullptr || !PyDict_Check(globals))
        return;
    PyObject *value = PyDict_GetItemString(globals, "result");
    if (value == nullptr) {
        PyErr_Clear();
        return;
    }
    TextBuilder text;
    std::string problem;
    if (!write_json(value, "result", 0, text, &problem)) {
        report->result_json.clear();
        report->result_problem = std::move(problem);
        if (PyErr_Occurred() != nullptr)
            PyErr_Clear();
        return;
    }
    report->result_json = text.take();
}

}

namespace {

//  code.InteractiveConsole says what went wrong by writing it - a traceback, a syntax error - and that text is this
//  line's answer rather than something the standard error carries, so the writer it writes through is this one.
std::string g_console_said;

PyObject *console_write(PyObject *, PyObject *args) {
    PyObject *value = nullptr;
    if (!PyArg_ParseTuple(args, "O:write", &value))
        return nullptr;
    std::string piece;
    if (!text_of_one_write(value, &piece)) {
        PyErr_Clear();
        piece.clear();
    }
    g_console_said += piece;
    return PyLong_FromSsize_t(static_cast<Py_ssize_t>(piece.size()));
}

PyMethodDef kConsoleWriteMethod = {
    "write",
    console_write,
    METH_VARARGS,
    "write(text) -> int: what the console says of its own goes into this line's answer",
};

}

ScriptInterpreter::ScriptInterpreter() = default;

ScriptInterpreter::~ScriptInterpreter() {
    drop_the_namespace();
    host_.reset();
}

void ScriptInterpreter::drop_the_namespace() {
    Py_XDECREF(console_);
    console_ = nullptr;
    Py_XDECREF(globals_);
    globals_ = nullptr;
}

bool ScriptInterpreter::ready() const { return host_ != nullptr && host_->ok(); }

const std::string &ScriptInterpreter::problem() const {
    static const std::string kNone;
    if (host_ == nullptr || host_->ok())
        return kNone;
    return host_->problem();
}

bool ScriptInterpreter::the_interpreter_is_up(ScriptReport *report) {
    if (host_ == nullptr)
        host_ = std::make_unique<PythonHost>();
    if (host_->ok())
        return true;
    report->refused = true;
    report->exit_code = operators::kRefused;
    report->refusal = host_->problem();
    report->text = host_->problem();
    return false;
}

bool ScriptInterpreter::the_namespace_is_up(ScriptReport *report) {
    if (globals_ == nullptr)
        globals_ = host_->fresh_globals();
    if (globals_ != nullptr)
        return true;
    report->refused = true;
    report->exit_code = operators::kRefused;
    report->refusal = "this front end cannot get a namespace from the embedded interpreter";
    report->text = report->refusal;
    return false;
}

PyObject *ScriptInterpreter::interactive_console(std::string *problem) {
    if (console_ != nullptr)
        return console_;
    PyObject *module = PyImport_ImportModule("code");
    PyObject *kind = module == nullptr ? nullptr : PyObject_GetAttrString(module, "InteractiveConsole");
    Py_XDECREF(module);
    if (kind == nullptr) {
        PyErr_Clear();
        *problem = "the embedded interpreter carries no code.InteractiveConsole, so this line was not run";
        return nullptr;
    }
    //  The namespace is the one the last line left: the console is the thing that keeps it between lines.
    PyObject *made = PyObject_CallFunction(kind, "O", globals_);
    Py_DECREF(kind);
    PyObject *writer = PyCFunction_NewEx(&kConsoleWriteMethod, nullptr, nullptr);
    if (made == nullptr || writer == nullptr) {
        PyErr_Clear();
        Py_XDECREF(made);
        Py_XDECREF(writer);
        *problem = "this run cannot make the console that reads a line at a time, so this line was not run";
        return nullptr;
    }
    if (PyObject_SetAttrString(made, "write", writer) != 0) {
        PyErr_Clear();
        Py_DECREF(writer);
        Py_DECREF(made);
        *problem = "the console will not take the writer its own text goes to, so this line was not run";
        return nullptr;
    }
    Py_DECREF(writer);
    console_ = made;
    return console_;
}

ScriptReport ScriptInterpreter::push(const std::string &line) {
    ScriptReport report;
    if (!the_interpreter_is_up(&report))
        return report;
    const HoldTheInterpreter hold;
    program_directories_on_path();
    if (!the_namespace_is_up(&report))
        return report;
    std::string problem;
    PyObject *console = interactive_console(&problem);
    if (console == nullptr) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = problem;
        report.text = problem;
        return report;
    }
    report.ready = true;
    // 起步前清掉上一次残留的中断旗标：没人按过的打断不许落在这一条执行上。
    g_interrupt_requested.store(false);
    if (PyErr_CheckSignals() != 0)
        PyErr_Clear();
    if (!preset_result_global(globals_))
        PyErr_Clear();
    g_console_said.clear();
    {
        const ScriptStreams streams;
        //  A line that is nothing but indentation is the blank line that closes a block: the indentation an editor put
        //  there is not part of the block, so it is not what the console is given.
        const bool blank = line.find_first_not_of(" \t\r") == std::string::npos;
        PyObject *more = PyObject_CallMethod(console, "push", "s", blank ? "" : line.c_str());
        if (more == nullptr) {
            //  SystemExit is the one exception the console lets out of a line: it is that line's failure and not this
            //  window's, so it is read and cleared like the failure of any other run.
            const ScriptStreamPause pause;
            classify_pending(nullptr, &report.traceback);
        } else {
            report.more = PyObject_IsTrue(more) == 1;
            Py_DECREF(more);
            if (PyErr_Occurred() != nullptr)
                PyErr_Clear();
            if (!report.more)
                report.traceback = g_console_said;
        }
        report.text = text();
        report.stderr_text = errors();
    }
    report.ran = !report.more;
    report.interrupted = !report.traceback.empty() && g_interrupt_requested.exchange(false);
    report.exit_code = report.traceback.empty() && !report.interrupted ? operators::kJudgedYes : operators::kJudgedNo;
    fill_result_cells(globals_, &report);
    return report;
}

namespace {

//  One line's indentation, and the four spaces a line that opens a block hands the line under it. Nothing is decided
//  about dedenting a word like 'else': the line under an opened block starts one level in, and a person who wants out
//  of it takes those spaces back.
std::string indentation_of(const std::string &line) {
    const std::size_t body = line.find_first_not_of(" \t");
    if (body == std::string::npos)
        return std::string();
    std::string indent = line.substr(0, body);
    std::size_t last = line.find_last_not_of(" \t\r");
    if (last != std::string::npos && line[last] == ':')
        indent.append("    ");
    return indent;
}

}

std::string ScriptInterpreter::pending_indent() {
    if (console_ == nullptr)
        return std::string();
    const HoldTheInterpreter hold;
    PyObject *buffer = PyObject_GetAttrString(console_, "buffer");
    if (buffer == nullptr) {
        PyErr_Clear();
        return std::string();
    }
    std::string indent;
    const Py_ssize_t count = PyList_Check(buffer) ? PyList_Size(buffer) : 0;
    for (Py_ssize_t i = count - 1; i >= 0; --i) {
        PyObject *item = PyList_GetItem(buffer, i);
        const char *body = item != nullptr && PyUnicode_Check(item) ? PyUnicode_AsUTF8(item) : nullptr;
        if (body == nullptr) {
            PyErr_Clear();
            continue;
        }
        const std::string line(body);
        if (line.find_first_not_of(" \t\r") == std::string::npos)
            continue;
        indent = indentation_of(line);
        break;
    }
    Py_DECREF(buffer);
    return indent;
}

ScriptReport ScriptInterpreter::run_source(const std::string &code, const std::string &filename, bool program) {
    ScriptReport report;
    if (!the_interpreter_is_up(&report))
        return report;
    const HoldTheInterpreter hold;
    program_directories_on_path();
    if (!the_namespace_is_up(&report))
        return report;
    report.ready = true;
    // 起步前清掉上一次残留的中断旗标：没人按过的打断不许落在这一条执行上。

    g_interrupt_requested.store(false);
    if (PyErr_CheckSignals() != 0)
        PyErr_Clear();
    if (!preset_result_global(globals_))
        PyErr_Clear();

    bool crashed = false;
    {
        const ScriptStreams streams;

        PyObject *compiled = program ? nullptr : Py_CompileString(code.c_str(), filename.c_str(), Py_eval_input);
        bool expression = compiled != nullptr;
        if (!expression) {
            if (!program && !PyErr_ExceptionMatches(PyExc_SyntaxError)) {
                report.problem = "the embedded interpreter cannot compile this line";
                report.refused = true;
                report.exit_code = operators::kRefused;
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
                if (body != nullptr) {
                    if (ScriptStreamFrame *stream = frame()) {
                        stream->text.append(body);
                        stream->text.push_back('\n');
                    }
                }
                Py_DECREF(shown);
            } else {
                PyErr_Clear();
            }
        }
        if (object == nullptr) {
            crashed = true;
            const ScriptStreamPause pause;
            classify_pending(nullptr, &report.traceback);
            report.ran = true;
            report.text = text();
            report.exit_code = operators::kJudgedNo;
        } else {
            Py_DECREF(object);
            report.ran = true;
            report.exit_code = operators::kJudgedYes;
            report.text = text();
        }
        report.stderr_text = errors();
    }
    if (!report.traceback.empty())
        report.stderr_text += report.traceback;
    report.interrupted = crashed && g_interrupt_requested.exchange(false);
    fill_result_cells(globals_, &report);
    return report;
}

namespace {

//   One line of text, for a record whose reader has one line per record: every run of whitespace becomes one space and
//   the ends are trimmed.
std::string one_line(const std::string &text) {
    std::string out;
    bool pending_space = false;
    for (const char c : text) {
        if (c == '\n' || c == '\r' || c == '\t' || c == ' ') {
            pending_space = !out.empty();
            continue;
        }
        if (pending_space) {
            out.push_back(' ');
            pending_space = false;
        }
        out.push_back(c);
    }
    return out;
}

}

//   The one reading of 'python <script.py> [-- args...]': the first word is the file, the words after a '--' are that
//   file's own, and anything else is refused by name. Two front ends run scripts, so this sentence is written once.
ScriptArguments script_this_line_names(const std::vector<std::string> &args) {
    ScriptArguments named;
    if (args.empty()) {
        named.problem =
            "python needs a script path: python <script.py|-> [-- args...] ('-' reads the script from stdin)";
        return named;
    }
    named.script = args.front();
    std::size_t from = 1;
    if (from < args.size()) {
        if (args[from] != "--") {
            named.problem = TextBuilder()
                                .literal("python: '")
                                .literal(args[from])
                                .literal("' is not an argument of this gesture; a script's own arguments go after "
                                         "'--'")
                                .take();
            return named;
        }
        ++from;
    }
    named.script_args.assign(args.begin() + static_cast<std::vector<std::string>::difference_type>(from), args.end());
    return named;
}

ScriptReport ScriptInterpreter::run_fresh(const std::string &code) {
    drop_the_namespace();
    return run_source(code, "<console>", false);
}

namespace {

//  目录里允许有不落在菜单上的模块（被别的脚本 import）：那一段脚本自己所在的目录、以及 exe 旁那棵 python_scripts
//  与 plugins 都要能在 sys.path 上，否则"放在那里"对它们没有用。已经在那里的不插第二次。
//  插在最前面还是追加在最后是两件事：脚本树要压过别处，插件的名字不许压过标准库。
void a_directory_on_path(const std::string &directory, bool last = false) {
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
        const int failed = last ? PyList_Append(entries, wanted) : PyList_Insert(entries, 0, wanted);
        if (failed != 0)
            PyErr_Clear();
        Py_DECREF(wanted);
    }
    Py_DECREF(entries);
}

void script_directory_on_path(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    if (slash == std::string::npos || slash == 0)
        return;
    a_directory_on_path(path.substr(0, slash));
}

}

//  脚本树只有一处：exe 旁那份 python_scripts，随包分发。数据根装的是这个人的配置与项目，脚本不在那里。
std::vector<std::string> program_script_directories() {
    const std::string exe_dir = executable_dir();
    if (exe_dir.empty())
        return std::vector<std::string>();
    std::vector<std::string> directories;
    directories.push_back(TextBuilder().literal(exe_dir).literal("/python_scripts").take());
    return directories;
}

//  插件只有一处：程序自己旁边那个 plugins/。它底下的每个目录就是那个插件的包名。
std::string program_plugin_directory() {
    const std::string exe_dir = executable_dir();
    if (exe_dir.empty())
        return std::string();
    return TextBuilder().literal(exe_dir).literal("/plugins").take();
}

//  库与脚本同住一棵树：脚本树旁边那份 mmdm 是这个模块的一格。
void give_mmdm_its_path(PyObject *module) {
    if (module == nullptr)
        return;
    PyObject *path = PyList_New(0);
    if (path == nullptr) {
        PyErr_Clear();
        return;
    }
    for (const std::string &directory : program_script_directories()) {
        const std::string one = TextBuilder().literal(directory).literal("/mmdm").take();
        PyObject *entry = PyUnicode_DecodeFSDefault(one.c_str());
        if (entry == nullptr || PyList_Append(path, entry) != 0) {
            PyErr_Clear();
            Py_XDECREF(entry);
            continue;
        }
        Py_DECREF(entry);
    }
    if (PyObject_SetAttrString(module, "__path__", path) != 0)
        PyErr_Clear();
    Py_DECREF(path);
}

std::string program_module_file(const std::string &module) {
    std::string relative = module;
    for (char &character : relative) {
        if (character == '.')
            character = '/';
    }
    relative = TextBuilder().literal(relative).literal(".py").take();
    const std::vector<std::string> directories = program_script_directories();
    for (const std::string &directory : directories) {
        const std::string candidate = TextBuilder().literal(directory).literal("/").literal(relative).take();
        if (file_exists(candidate))
            return candidate;
    }
    if (directories.empty())
        return std::string();
    return TextBuilder().literal(directories.front()).literal("/").literal(relative).take();
}

void program_directories_on_path() {
    //  脚本树插在最前面，插件根追加在最后，插件的名字因此永远压不过标准库与装好的包。
    for (const std::string &directory : program_script_directories())
        a_directory_on_path(directory);
    const std::string plugins = program_plugin_directory();
    if (!plugins.empty())
        a_directory_on_path(plugins, true);
    //  用户自己装的那一格排在最后面：它叫什么名字都压不过标准库、程序自己的脚本树与插件。
    const std::string packages = packages_dir(resolve_data_dirs());
    if (!packages.empty() && directory_exists(packages))
        a_directory_on_path(packages, true);
}

ScriptReport ScriptInterpreter::run_file(const std::string &path) {
    ScriptReport report;
    std::ifstream in(from_utf8(path), std::ios::binary);
    if (!in) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = TextBuilder().literal("cannot read the script file: ").literal(path).take();
        report.text = report.refusal;
        return report;
    }
    const std::string code((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    drop_the_namespace();
    if (host_ == nullptr)
        host_ = std::make_unique<PythonHost>();
    if (host_->ok())
        script_directory_on_path(path);
    return run_source(code, path, true);
}

ScriptReport ScriptInterpreter::run_module(const std::string &module) {
    //  The module name is the whole request: runpy resolves it on the search path the program just published, and a
    //  module that is not there is an ordinary exception on this run.
    const std::string source = TextBuilder()
                                   .literal("import runpy\n\nrunpy.run_module(")
                                   .literal(json::quote(module))
                                   .literal(", run_name='__main__')\n")
                                   .take();
    return run_source(source, TextBuilder().literal("<module ").literal(module).literal(">").take(), true);
}

//  打断由别人提（端口那一条线程），所以这一句先把事实记下再置 CPython 那个旗标：只置旗标的执行
//  结束之后，谁也说不清它是被打断的还是自己抛的。

void interrupt_running_script() {
    g_interrupt_requested.store(true);
    PyErr_SetInterrupt();
}

namespace {

CommandFront *g_command_front = nullptr;

}

CommandFront::CommandFront() { g_command_front = this; }

CommandFront::~CommandFront() {
    if (g_command_front == this)
        g_command_front = nullptr;
}

CommandFront *the_command_front() { return g_command_front; }

}
