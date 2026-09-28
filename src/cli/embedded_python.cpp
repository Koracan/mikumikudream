// 嵌入 CPython 并暴露最小 mmdm 模块（plan §6）。
//
//   mmdm -b --python script.py [-- args...]
//
// 设计要点：
//   * 运行期环境是空的（%TEMP% 等不可靠），解释器 home 在编译期写死为 Python3_ROOT_DIR，
//     允许用环境变量 MMDM_PYTHON_HOME 覆盖。
//   * Python 侧只有两个入口：execute_operator 与 invoke_operator。CLI 走 execute；
//     invoke 需要交互上下文（ADR-0007），无头模式下直接抛 NotImplementedError。
//   * 算子返回 ok=false 时抛 RuntimeError，异常对象上挂 result 属性（含 ok/log），
//     这样脚本既能 fail fast，也拿得到日志。
#include "cli/embedded_python.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "operators/registry.h"

#ifdef _WIN32
#include <windows.h>
#endif

// CPython 的头文件不是我们的代码，这里不做风格计较。
#include <Python.h>

#ifndef MMDM_PYTHON_HOME
#define MMDM_PYTHON_HOME ""
#endif

namespace mmdm {
namespace {

// 票 06：flag 适用域被拒绝的专用异常类型（mmdm.FlagScopeError，RuntimeError 的子类）。
// PyInit_mmdm() 里建一次；在那之前（或建失败时）退化成 RuntimeError。
PyObject* g_flag_scope_error = nullptr;

const char kModuleDoc[] =
    "mmdm: headless access to MikuMikuDream operators.\n"
    "\n"
    "execute_operator(name, **params) -> dict{'operator', 'ok', 'log'}\n"
    "  Runs an operator with pure parameters (the same code path the CLI uses).\n"
    "  Raises TypeError/KeyError for a bad call, RuntimeError when the operator\n"
    "  reports failure; the RuntimeError carries the result dict in .result.\n"
    "  Raises FlagScopeError (a RuntimeError subclass) when the operator does NOT\n"
    "  accept this flag combination: str(exc) is the very [FAIL] line the CLI\n"
    "  prints, exc.result is the same ok=false dict, and exc.exit_code is 2 (the\n"
    "  CLI's rc for that same refusal). See core/flag_scope.h for the discipline.\n"
    "invoke_operator(name, **params) -> dict\n"
    "  Reserved for interactive contexts (ADR-0007); not available headless.\n";

// 参数值统一按字符串传（算子自己解析），和命令行一致。
bool params_from_kwargs(PyObject* kwargs, Params& out) {
    if (kwargs == nullptr) return true;
    PyObject* key = nullptr;
    PyObject* value = nullptr;
    Py_ssize_t pos = 0;
    while (PyDict_Next(kwargs, &pos, &key, &value)) {
        if (!PyUnicode_Check(key)) {
            PyErr_SetString(PyExc_TypeError, "parameter names must be str");
            return false;
        }
        PyObject* text = PyObject_Str(value);
        if (text == nullptr) return false;
        const char* name = PyUnicode_AsUTF8(key);
        const char* body = PyUnicode_AsUTF8(text);
        if (name == nullptr || body == nullptr) {
            Py_DECREF(text);
            return false;
        }
        out[name] = body;
        Py_DECREF(text);
    }
    return true;
}

PyObject* make_result_dict(const std::string& name, const OperatorResult& result) {
    PyObject* dict = PyDict_New();
    if (dict == nullptr) return nullptr;
    PyObject* log = PyList_New(0);
    if (log == nullptr) {
        Py_DECREF(dict);
        return nullptr;
    }
    for (const auto& line : result.log) {
        PyObject* item = PyUnicode_FromString(line.c_str());
        if (item == nullptr || PyList_Append(log, item) != 0) {
            Py_XDECREF(item);
            Py_DECREF(log);
            Py_DECREF(dict);
            return nullptr;
        }
        Py_DECREF(item);
    }
    PyObject* py_name = PyUnicode_FromString(name.c_str());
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
    return dict;
}

// 失败时抛 RuntimeError，并把结果 dict 挂到异常的 result 属性上。
void raise_operator_failure(const std::string& name, const OperatorResult& result) {
    std::string message = "operator '" + name + "' failed (" + std::to_string(result.log.size()) + " log lines)";
    PyObject* dict = make_result_dict(name, result);
    PyObject* exc = PyObject_CallFunction(PyExc_RuntimeError, "s", message.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0) PyErr_Clear();
        PyErr_SetObject(PyExc_RuntimeError, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

// 票 06：flag 适用域被拒绝在 Python 侧的**等价表达**（"等价"这件事必须说清楚，否则就是一句口号）：
//
//   CLI    : rc = 2，stderr 一行 "[FAIL] <点名那个 flag 与它需要什么>"
//   Python : FlagScopeError（RuntimeError 的**子类** —— `except RuntimeError` 照旧接得住，
//            算子失败与"算子不接受这个 flag"的既有写法都不受影响）
//              * str(exc)        == CLI 那行文本（逐字相同：两侧都取入口放进 result.log 的同一行）
//              * exc.result      == {'operator', 'ok': False, 'log': [那行]}（与 ok=false 的算子同一形状）
//              * exc.exit_code   == 2 == CLI 在这个状态下的 rc
//
// 三层等价（tech lead 裁决 1 之后）：
//   * 异常对象上：exc.exit_code == 2，且 str(exc) 与 CLI 的 stderr 逐字相同（同一个判定、同一段文本）；
//   * **进程**上：未捕获时 mmdm -b --python 的退出码也是 2（与 CLI 同码，见下面的
//     last_uncaught_exception_is_flag_scope_refusal）；
//   * 捕获住之后：进程码由脚本自己决定（逃生口，刻意不干预）。
// 用例：tests/test_flag_scope_sinks_into_operators.py（UncaughtRefusalExitCodeTest 等）。
PyObject* flag_scope_error_type() {
    return g_flag_scope_error != nullptr ? g_flag_scope_error : PyExc_RuntimeError;
}

// 票 06（tech lead 裁决 1）：**未捕获**的 FlagScopeError 是"拒绝"，所以 mmdm -b --python script.py
// 这个进程必须与 CLI 同码结束：rc=2（而不是 Python 未捕获异常的通用码 1 —— 那会让"拒绝"与"脚本自己
// 崩了"混成一类）。捕获住之后脚本自己决定退出码（rc 由脚本负责），这是刻意的逃生口。
//
// 判据必须是**最后那个未捕获异常的种类**，不能在 raise 时记一个标记就完事：脚本 catch 住拒绝之后再崩在
// 别处（ValueError）时，"标记法"会错报 2 —— 那正好是反向的同一类混淆。
// PyErr_Print()（PyRun_SimpleFileExFlags 内部调的就是它）把未捕获异常记进 sys.last_exc，于是问它一次即可。
bool last_uncaught_exception_is_flag_scope_refusal() {
    if (g_flag_scope_error == nullptr) return false;
    PyObject* sys_module = PyImport_ImportModule("sys");
    if (sys_module == nullptr) {
        PyErr_Clear();
        return false;
    }
    PyObject* last = PyObject_GetAttrString(sys_module, "last_exc");
    Py_DECREF(sys_module);
    if (last == nullptr) {
        PyErr_Clear();
        return false;
    }
    const int matches = PyObject_IsInstance(last, g_flag_scope_error);
    Py_DECREF(last);
    if (matches < 0) {
        PyErr_Clear();
        return false;
    }
    return matches == 1;
}

void raise_flag_scope_refusal(const std::string& name, const OperatorResult& result) {
    const std::string line = result.log.empty() ? std::string("flag scope refusal") : result.log.front();
    PyObject* dict = make_result_dict(name, result);
    PyObject* exc = PyObject_CallFunction(flag_scope_error_type(), "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        PyObject* code = PyLong_FromLong(2);
        if (code != nullptr) {
            if (PyObject_SetAttrString(exc, "exit_code", code) != 0) PyErr_Clear();
            Py_DECREF(code);
        }
        if (PyObject_SetAttrString(exc, "result", dict) != 0) PyErr_Clear();
        PyErr_SetObject(flag_scope_error_type(), exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

PyObject* run_operator_from_python(PyObject* args, PyObject* kwargs) {
    if (PyTuple_Size(args) != 1 || !PyUnicode_Check(PyTuple_GetItem(args, 0))) {
        PyErr_SetString(PyExc_TypeError, "execute_operator(name, **params): name must be the only positional str");
        return nullptr;
    }
    const char* name = PyUnicode_AsUTF8(PyTuple_GetItem(args, 0));
    if (name == nullptr) return nullptr;

    Params params;
    if (!params_from_kwargs(kwargs, params)) return nullptr;

    // 票 06：与 CLI 走**同一个入口**（ADR-0007：GUI 与 Python 是同一个算子的两个前端）。
    // 参数表校验与 flag 适用域都在 mmdm::run_operator() 里判 —— 所以"这个算子不接受这个 flag"
    // 不可能只在命令行上被拦下（改之前 dump_bones/physics_probe 从这里调用是**静默成功**的）。
    OperatorResult result;
    std::string problem;
    switch (const RunStatus status = run_operator(name, params, result, &problem); status) {
        case RunStatus::UnknownOperator:
            PyErr_Format(PyExc_KeyError, "unknown operator: %s", name);
            return nullptr;
        case RunStatus::InvalidParams:
            // 文本与改前逐字相同（problem 是入口里那行的裸文本）。
            PyErr_SetString(PyExc_KeyError, problem.c_str());
            return nullptr;
        case RunStatus::FlagScopeRefused:
            raise_flag_scope_refusal(name, result);
            return nullptr;
        case RunStatus::NoExecute:
            PyErr_Format(PyExc_RuntimeError, "operator '%s' has no headless execute()", name);
            return nullptr;
        case RunStatus::Ok:
            break;
    }
    if (!result.ok) {
        raise_operator_failure(name, result);
        return nullptr;
    }
    return make_result_dict(name, result);
}

PyObject* py_execute_operator(PyObject* /*self*/, PyObject* args, PyObject* kwargs) {
    return run_operator_from_python(args, kwargs);
}

PyObject* py_invoke_operator(PyObject* /*self*/, PyObject* /*args*/, PyObject* /*kwargs*/) {
    PyErr_SetString(PyExc_NotImplementedError,
                    "invoke_operator needs an interactive context (ADR-0007); "
                    "headless -b mode only provides execute_operator");
    return nullptr;
}

PyMethodDef kMethods[] = {
    {"execute_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_execute_operator)),
     METH_VARARGS | METH_KEYWORDS, "execute_operator(name, **params) -> dict"},
    {"invoke_operator", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(py_invoke_operator)),
     METH_VARARGS | METH_KEYWORDS, "invoke_operator(name, **params) -> dict (interactive only)"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef kModuleDef = {
    PyModuleDef_HEAD_INIT,
    "mmdm",
    kModuleDoc,
    -1,
    kMethods,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
};

PyObject* PyInit_mmdm() {
    PyObject* module = PyModule_Create(&kModuleDef);
    if (module == nullptr) return nullptr;
    // 票 06：flag 适用域拒绝的专用异常，基类是 RuntimeError（既有脚本的 `except RuntimeError` 照旧成立）。
    g_flag_scope_error = PyErr_NewException("mmdm.FlagScopeError", PyExc_RuntimeError, nullptr);
    if (g_flag_scope_error == nullptr) {
        Py_DECREF(module);
        return nullptr;
    }
    Py_INCREF(g_flag_scope_error);   // PyModule_AddObject 会偷走一个引用
    if (PyModule_AddObject(module, "FlagScopeError", g_flag_scope_error) != 0) {
        Py_DECREF(g_flag_scope_error);
        Py_DECREF(module);
        return nullptr;
    }
    return module;
}

// UTF-8 路径 -> 宽字符，供 _wfopen 用（仓库路径可能含非 ASCII）。
std::FILE* open_script(const std::string& path) {
#ifdef _WIN32
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, nullptr, 0);
    if (wide_len > 0) {
        std::vector<wchar_t> wide(static_cast<std::size_t>(wide_len));
        MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, wide.data(), wide_len);
        std::FILE* fp = _wfopen(wide.data(), L"rb");
        if (fp != nullptr) return fp;
    }
#endif
    return std::fopen(path.c_str(), "rb");
}

std::string python_home() {
    if (const char* env = std::getenv("MMDM_PYTHON_HOME"); env != nullptr && *env != '\0') return env;
    return MMDM_PYTHON_HOME;
}

}  // namespace

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args) {
    std::FILE* fp = open_script(script_path);
    if (fp == nullptr) {
        std::fprintf(stderr, "[FAIL] cannot open python script: %s\n", script_path.c_str());
        return 2;
    }

    std::vector<std::string> argv_strings;
    argv_strings.push_back(script_path);
    argv_strings.insert(argv_strings.end(), script_args.begin(), script_args.end());
    std::vector<char*> argv;
    argv.reserve(argv_strings.size());
    for (auto& s : argv_strings) argv.push_back(const_cast<char*>(s.c_str()));

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;  // sys.argv 自己给，别让 CPython 去解析命令行
    const std::string home = python_home();
    if (!home.empty()) {
        PyStatus status = PyConfig_SetBytesString(&config, &config.home, home.c_str());
        if (PyStatus_Exception(status)) {
            std::fclose(fp);
            PyConfig_Clear(&config);
            Py_ExitStatusException(status);
        }
    }
    PyStatus status = PyConfig_SetBytesArgv(&config, static_cast<int>(argv.size()), argv.data());
    if (PyStatus_Exception(status)) {
        std::fclose(fp);
        PyConfig_Clear(&config);
        Py_ExitStatusException(status);
    }

    if (PyImport_AppendInittab("mmdm", PyInit_mmdm) != 0) {
        std::fprintf(stderr, "[FAIL] cannot register the embedded 'mmdm' module\n");
        std::fclose(fp);
        PyConfig_Clear(&config);
        return 2;
    }

    status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        std::fclose(fp);
        Py_ExitStatusException(status);  // 打印原因并以非 0 结束
    }

    std::printf("[INFO] embedded CPython %s (home=%s)\n", Py_GetVersion(), home.c_str());
    std::fflush(stdout);

    int rc = PyRun_SimpleFileExFlags(fp, script_path.c_str(), 0, nullptr);
    std::fclose(fp);
    if (rc == -1) {
        // 脚本异常：traceback 已经打到 stderr。默认 rc=1，但"未捕获的 FlagScopeError"是**拒绝**，
        // 与 CLI 同一个码：rc=2（见 last_uncaught_exception_is_flag_scope_refusal 的注释）。
        // 两条路都覆盖：CPython 已打印过（异常已清）-> 看 sys.last_exc；异常还挂着 -> 直接问它。
        const bool refusal = (PyErr_Occurred() != nullptr)
                                 ? (g_flag_scope_error != nullptr &&
                                    PyErr_ExceptionMatches(g_flag_scope_error) != 0)
                                 : last_uncaught_exception_is_flag_scope_refusal();
        if (PyErr_Occurred() != nullptr) PyErr_Print();   // 与 PyRun_SimpleFileExFlags 同一处理
        rc = refusal ? 2 : 1;
    }
    if (rc != 0) std::fprintf(stderr, "[FAIL] python script failed: %s (exit %d)\n", script_path.c_str(), rc);

    if (Py_FinalizeEx() < 0 && rc == 0) rc = 1;
    return rc;
}

}  // namespace mmdm
