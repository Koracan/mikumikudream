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
//   * **拒绝**（参数表校验没过 / 没有这个算子 / 算子不接受这个 flag 组合）抛**带 exit_code** 的
//     专用异常：码就是 CLI 在同一个拒绝上的 rc，文本与 CLI 的 [FAIL] 行逐字节相同；**未捕获**时
//     本进程也以那个码结束（票 06 建机制，票 27 把参数表校验与未知算子纳进来）。见文件里的
//     kRefusalTypes 与 uncaught_refusal_exit_code()。
#include "cli/embedded_python.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ostream>
#include <string>
#include <vector>

#include "core/app_paths.h"
#include "operators/registry.h"
#include "runtime/runtime_home.h"

#ifdef _WIN32
#include <windows.h>
#endif

// CPython 的头文件不是我们的代码，这里不做风格计较。
#include <Python.h>


namespace mmdm {
namespace {

// ---- 三个拒绝类：同一个机制，三种拒绝（票 06 建，票 27 扩到参数表校验与未知算子）----
//
// CLI 在某种状态下给 rc=N，Python 侧就给一个带 exit_code == N 的异常类型；**未捕获**时
// mmdm -b --python 这个进程也以 N 结束（见 uncaught_refusal_exit_code）：
//
//   mmdm.FlagScopeError          (RuntimeError)  rc=2  票 06：算子声明它不接受这个 flag 组合
//   mmdm.InvalidParamsError   (KeyError)      rc=2  票 27：参数表校验没过（validate_params）
//   mmdm.UnknownOperatorError (KeyError)      rc=2  票 27：注册表里没有这个名字
//
// 后两个的基类是 **KeyError**（不是票 06 那样的 RuntimeError）—— 这是**兼容**：改前它们抛的就是
// KeyError，既有脚本的 except KeyError 不许被打破。但**名字才是契约**：用户脚本的 traceback 里
// 出现的是 mmdm.InvalidParamsError / mmdm.UnknownOperatorError（ADR-0007：算子就是 API），
// 名字描述**问题**，不描述 Python 的基类（tech lead 裁决 2026-09：测试不许再拿基类名当契约）。
// 它们**不**同时继承 RuntimeError：那会让"参数写错了"被 except RuntimeError 顺手接住，是改前没有的
// 行为（票 06 的 RuntimeError 基类要解决的是另一件事：算子执行失败与 flag 越界原本同族）。
//
// exit_code 是**类属性**（不是 raise 时挂在实例上的标记）：判"未捕获的拒绝该给几"问的是**异常的
// 种类**，不是某次 raise 的记账。__str__ 只做一件事 —— 返回裸文本：KeyError 的默认 __str__ 是
// repr(args[0])（带引号），而拒绝文本必须与 CLI 的 [FAIL] 行**逐字节相同**（票 27 验收 2）。
// 三个类由 kRefusalTypes（一段 Python 源码）在 PyInit_mmdm() 里建一次。
PyObject* g_flag_scope_error = nullptr;
PyObject* g_invalid_params_error = nullptr;
PyObject* g_unknown_operator_error = nullptr;
PyObject* g_refusal_types = nullptr;   // (上面三个,) —— "这是不是拒绝"只问这一句

const char kModuleDoc[] =
    "mmdm: headless access to MikuMikuDream operators.\n"
    "\n"
    "execute_operator(name, **params) -> dict{'operator', 'ok', 'log'}\n"
    "  Runs an operator with pure parameters (the same code path the CLI uses).\n"
    "  Raises TypeError/KeyError for a bad call, RuntimeError when the operator\n"
    "  reports failure; the RuntimeError carries the result dict in .result.\n"
    "  Three REFUSALS (the table said no, so execute never ran) are subclasses\n"
    "  carrying .exit_code == the CLI's rc for that same refusal, with str(exc)\n"
    "  being the very [FAIL] line the CLI prints and .result the same ok=false\n"
    "  dict; uncaught, they also exit the batch process with that code:\n"
    "    FlagScopeError          (RuntimeError) the operator does NOT accept this\n"
    "                            flag combination (rc=2; core/flag_scope.h)\n"
    "    InvalidParamsError   (KeyError)     validate_params refused the call\n"
    "                            (unknown --param / missing required one; rc=2)\n"
    "    UnknownOperatorError (KeyError)     no operator has that name (rc=2)\n"
    "invoke_operator(name, **params) -> dict\n"
    "  Reserved for interactive contexts (ADR-0007); not available headless.\n";

// 三个拒绝类（票 06 + 票 27）。用 Python 源码的 class 语句定义，而不是从 C 里往 dict 里塞函数：
//   * __str__ 是**槽** —— 找到的可调用要不要带 self 调由描述符规则决定；从 C 塞一个 PyCFunction
//     进 dict，槽会按"无 self"调它（实测：把 len 当 __str__ ⇒ "len() takes exactly one argument
//     (0 given)"），而 KeyError 的默认 __str__ 是 repr(args[0])（带引号），与"文本和 CLI 逐字节
//     相同"直接冲突。__str__ 只做一件事：返回裸文本。
//   * exit_code 是**类属性** —— 判"未捕获的拒绝该给几"问的是异常的种类（见 refusal_exit_code）。
// 名字与基类的理由见上面那段注释：基类 KeyError 是**兼容**，名字（mmdm.*Error）才是**契约**。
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
    "class InvalidParamsError(KeyError):\n"
    "    \"\"\"validate_params refused the call (ticket 27): unknown --param or missing required.\n"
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

// 拒绝在 Python 侧的**等价表达**（"等价"这件事必须说清楚，否则就是一句口号）。三种拒绝共用这一条：
//
//   CLI    : rc = 2，stderr 一行 "[FAIL] <点名>"
//   Python : 上面那三个拒绝类之一（见文件头）
//              * str(exc)        == CLI 那行文本（逐字相同：两侧都取入口放进 result.log 的同一行）
//              * exc.result      == {'operator', 'ok': False, 'log': [那行]}（与 ok=false 的算子同一形状）
//              * exc.exit_code   == 2 == CLI 在这个状态下的 rc（**类属性**，见 kRefusalTypes）
//
// 三层等价（票 06 的 tech lead 裁决 1；票 27 把参数表校验与未知算子也纳进来）：
//   * 异常对象上：exc.exit_code == CLI 的 rc，且 str(exc) 与 CLI 的 stderr 逐字相同（同一个判定、同一段文本）；
//   * **进程**上：未捕获时 mmdm -b --python 的退出码也是那个码（见下面的 uncaught_refusal_exit_code）；
//   * 捕获住之后：进程码由脚本自己决定（逃生口，刻意不干预）。
// 用例：tests/test_flag_scope_sinks_into_operators.py（票 06）、
//       tests/test_27_invalid_params_exit_code.py（票 27：三种拒绝 + 双前端 + 进程码 + 反证）。
void raise_refusal(PyObject* type, const std::string& name, const OperatorResult& result) {
    const std::string line = result.log.empty() ? std::string("refusal") : result.log.front();
    PyObject* dict = make_result_dict(name, result);
    PyObject* exc = PyObject_CallFunction(type, "s", line.c_str());
    if (exc != nullptr && dict != nullptr) {
        if (PyObject_SetAttrString(exc, "result", dict) != 0) PyErr_Clear();
        PyErr_SetObject(type, exc);
    }
    Py_XDECREF(exc);
    Py_XDECREF(dict);
}

// 一个异常对象对应的拒绝退出码（不是拒绝 -> 0）。判据是**异常的种类**：只有上面那三个拒绝类才算
// 拒绝 —— 用户自己造的、恰好带 exit_code 属性的异常不算（否则"脚本自己崩了"又能伪装成拒绝）。
int refusal_exit_code(PyObject* exc) {
    if (exc == nullptr || g_refusal_types == nullptr) return 0;
    const int matches = PyObject_IsInstance(exc, g_refusal_types);
    if (matches <= 0) {
        if (matches < 0) PyErr_Clear();   // 判不出来 => 不是拒绝；别把错误状态留给后面
        return 0;
    }
    PyObject* code = PyObject_GetAttrString(exc, "exit_code");
    if (code == nullptr) {
        PyErr_Clear();
        return 0;
    }
    long value = 0;
    if (PyLong_Check(code)) value = PyLong_AsLong(code);
    if (PyErr_Occurred() != nullptr) PyErr_Clear();
    Py_DECREF(code);
    return value > 0 ? static_cast<int>(value) : 0;
}

// 票 06（tech lead 裁决 1）+ 票 27：**未捕获**的拒绝是"拒绝"，所以 mmdm -b --python script.py 这个进程
// 必须与 CLI 同码结束（rc = 那个拒绝的码，而不是 Python 未捕获异常的通用码 1 —— 那会让"拒绝"与
// "脚本自己崩了"混成一类）。捕获住之后脚本自己决定退出码（rc 由脚本负责），这是刻意的逃生口。
//
// 判据必须是**最后那个未捕获异常的种类**（它的 exit_code 类属性），不能在 raise 时记一个标记就完事：
// 脚本 catch 住拒绝之后再崩在别处（ValueError）时，"标记法"会错报 2 —— 那正好是反向的同一类混淆。
// 两条路都覆盖：异常还挂着 -> 直接问它；CPython 已经打印过（异常已清，PyRun_SimpleFileExFlags 内部调的
// PyErr_Print 把未捕获异常记进 sys.last_exc）-> 问 sys.last_exc 一次。
// 返回 0 = 不是拒绝（调用方按通用码 1 处理）。
int uncaught_refusal_exit_code() {
    if (PyObject* pending = PyErr_Occurred()) return refusal_exit_code(pending);
    PyObject* sys_module = PyImport_ImportModule("sys");
    if (sys_module == nullptr) {
        PyErr_Clear();
        return 0;
    }
    PyObject* last = PyObject_GetAttrString(sys_module, "last_exc");
    Py_DECREF(sys_module);
    if (last == nullptr) {
        PyErr_Clear();
        return 0;
    }
    const int code = refusal_exit_code(last);
    Py_DECREF(last);
    return code;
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
    // 票 27：**三种拒绝**（未捕获、参数表校验、flag 越界）都从这一条路出去 —— 文本取入口放进
    // result.log 的那一行（与 CLI 打印的逐字节相同），码取拒绝类的 exit_code（与 CLI 的 rc 相同）。
    OperatorResult result;
    std::string problem;
    switch (const RunStatus status = run_operator(name, params, result, &problem); status) {
        case RunStatus::UnknownOperator:
            // 票 27：改前这里是 PyExc_KeyError（未捕获 ⇒ 进程 rc=1）；现在与 CLI 同码（2）同文本。
            raise_refusal(g_unknown_operator_error, name, result);
            return nullptr;
        case RunStatus::InvalidParams:
            // 票 27：文本与改前逐字相同（入口放进 result.log 的就是 problem 那一行），
            // 但异常换成带 exit_code 的类型 —— 未捕获时进程码不再是通用的 1。
            raise_refusal(g_invalid_params_error, name, result);
            return nullptr;
        case RunStatus::FlagScopeRefused:
            raise_refusal(g_flag_scope_error, name, result);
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
    // 票 06/27：三个拒绝类由 kRefusalTypes 的 class 语句定义在**模块自己的 dict** 里 —— 于是
    // mmdm.FlagScopeError（等等）由模块持有，下面的全局只是各拿一份自己的引用（进程活多久它活多久）。
    PyObject* module_dict = PyModule_GetDict(module);   // 借用引用（module 自己拥有它）
    PyObject* defined = PyRun_String(kRefusalTypes, Py_file_input, module_dict, module_dict);
    if (defined == nullptr) {
        Py_DECREF(module);
        return nullptr;
    }
    Py_DECREF(defined);
    g_flag_scope_error = PyObject_GetAttrString(module, "FlagScopeError");
    g_invalid_params_error = PyObject_GetAttrString(module, "InvalidParamsError");
    g_unknown_operator_error = PyObject_GetAttrString(module, "UnknownOperatorError");
    if (g_flag_scope_error != nullptr && g_invalid_params_error != nullptr &&
        g_unknown_operator_error != nullptr) {
        g_refusal_types = PyTuple_Pack(3, g_flag_scope_error, g_invalid_params_error, g_unknown_operator_error);
    }
    if (g_refusal_types == nullptr) {
        Py_XDECREF(g_flag_scope_error);
        Py_XDECREF(g_invalid_params_error);
        Py_XDECREF(g_unknown_operator_error);
        g_flag_scope_error = nullptr;
        g_invalid_params_error = nullptr;
        g_unknown_operator_error = nullptr;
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

bool pth_line(const std::string& raw, const std::string& base, std::vector<std::string>& entries,
              std::string& error) {
    std::string text = raw;
    while (!text.empty() && (text.back() == ' ' || text.back() == '\t')) text.pop_back();
    std::size_t first = 0;
    while (first < text.size() && (text[first] == ' ' || text[first] == '\t')) ++first;
    text = text.substr(first);
    if (text.empty() || text[0] == '#') return true;
    if (text.compare(0, 7, "import ") == 0) {
        error = "python3XX._pth 里有本实现不支持的 import 行（官方 embeddable 包不带这种行）：" + text;
        return false;
    }
    const bool absolute = (text.size() >= 2 && text[1] == ':') || text[0] == '/' || text[0] == '\\';
    entries.push_back(absolute ? text : base + "/" + text);
    return true;
}


// 读官方 embeddable 的 ._pth。语义照 CPython 的 getpath.py（只取它支持的那几种行）：
//   * 空行与 # 开头的注释跳过；
//   * 相对路径按 ._pth 文件自己所在目录解析（这就是为什么 "." 表示 home 自己）；
//   * 正反斜杠都当分隔符（判是不是绝对路径用的是同一个判据）。
// 不认识的形状**不改写**："import ..." 那类行 CPython 会当成 importlib 的 import 处理，
// 本仓库不带，于是这里点名拒绝 —— 静默跳过就是"标准库悄悄少了东西"。
bool read_pth(const std::string& path, std::vector<std::string>& entries, std::string& error) {
    std::FILE* fp = open_script(path);
    if (fp == nullptr) {
        error = "读不了 python3XX._pth：" + path;
        return false;
    }
    const std::string base = path.substr(0, path.find_last_of('/'));
    std::string line;
    int c = 0;
    while ((c = std::fgetc(fp)) != EOF) {
        if (c == '\n') {
            if (!pth_line(line, base, entries, error)) { std::fclose(fp); return false; }
            line.clear();
            continue;
        }
        if (c != '\r') line.push_back(static_cast<char>(c));
    }
    if (!line.empty() && !pth_line(line, base, entries, error)) { std::fclose(fp); return false; }
    std::fclose(fp);
    return true;
}

std::string u8(const std::vector<std::string>& lines) {
    std::string out;
    for (const std::string& line : lines) {
        out += line;
        out += "\n";
    }
    return out;
}

// 票 01：把 ABI 映射成文件名的那一处实现（python3XX._pth / python3XX.dll 共用同一个形状）。
// 票 01："3.14" -> "python314._pth" —— ABI 字符串到文件名的**唯一**一处映射。
// 官方包的命名规则是 python<major><minor>（主版本与次版本直接相连，中间那个点去掉）。
// 这个 "3" 少写过一次：文件名会变成 python14._pth ⇒ ._pth 找不到 ⇒ sys.path 为空 ⇒
// 初始化死在 Failed to import encodings —— 与一份"运行时不存在"长得一模一样。
std::string pth_file_for(const std::string& home, const std::string& abi) {
    if (home.empty()) return std::string();
    const std::size_t dot = abi.find('.');
    if (dot == std::string::npos || dot + 1 >= abi.size()) return std::string();
    std::string out = home;
    out += static_cast<char>(47);   // "/" 写成字符码，避开字面量里意外的转义
    out += "python";
    out += abi.substr(0, dot);
    out += abi.substr(dot + 1);
    out += "._pth";
    return out;
}

}  // namespace

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args) {
    // 票 01：home **不再**是编译期那一条。先按 exe 自己的位置找运行时（跑便携包必须走这条），
    // 找不到才回退到编译期写死的 MMDM_PYTHON_HOME（那一条只在装了那份 Python 的机器上成立）。
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        std::fprintf(stderr, "%s\n", runtime.error.c_str());
        return 2;
    }
    // python3XX.dll 住在 <exe 旁>/python/ 里，而加载器不会去那里找它：
    // 第一次用到 CPython **之前**必须先把那个目录登记给加载器（exe 链接了 /DELAYLOAD 就是为了这一刻）。
    register_python_runtime_dll_dir(runtime);
    // 回退是**可见**的：静默沿用构建机路径正是票 01 要消灭的失败模式。
    if (!runtime.fallback_note.empty()) {
        std::fprintf(stderr, "[WARN] %s\n", runtime.fallback_note.c_str());
    }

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
    // 票 01：home 与标准库搜索路径都出自运行期解析（见 prepare_python_config 的长注释）。
    if (const std::string problem = prepare_python_config(&config, runtime); !problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
        std::fclose(fp);
        PyConfig_Clear(&config);
        return 2;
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

    std::printf("[INFO] embedded CPython %s (home=%s)\n", Py_GetVersion(), runtime.home.c_str());
    std::fflush(stdout);

    int rc = PyRun_SimpleFileExFlags(fp, script_path.c_str(), 0, nullptr);
    std::fclose(fp);
    if (rc == -1) {
        // 脚本异常：traceback 已经打到 stderr。默认 rc=1，但"未捕获的**拒绝**"（三种，见文件头）
        // 是拒绝：与 CLI 同一个码（见 uncaught_refusal_exit_code 的注释）。
        const int refusal = uncaught_refusal_exit_code();
        if (PyErr_Occurred() != nullptr) PyErr_Print();   // 与 PyRun_SimpleFileExFlags 同一处理
        rc = refusal > 0 ? refusal : 1;
    }
    if (rc != 0) std::fprintf(stderr, "[FAIL] python script failed: %s (exit %d)\n", script_path.c_str(), rc);

    if (Py_FinalizeEx() < 0 && rc == 0) rc = 1;
    return rc;
}

// 票 01 的判据出口：把「这一次会拿哪一份运行时、为什么」原样打出来。
// 走的是与 run_python_script **同一个** resolve_python_runtime()，所以这里说的就是那里做的；
// 关键是它**不加载 CPython**（可以在"连不上运行时"的机器上跑，判据才有得判）。
// 票 01：把 `runtime` 那一份运行时该怎么被找到告诉 CPython。
//
// ★ 为什么不是一行 config.home 了事（**实测**，不是推理）★
// 官方 embeddable 包是 python3XX._pth 布局：标准库在 python3XX.zip 里，sys.path 由
// <home>/python3XX._pth 那几行给。实测在 embeddable 前缀上设 config.home 会**绕过** ._pth
// （CPython 转而去找 <home>/Lib、<home>/../Lib 那套 stock 布局）=> sys.path 是空的，
// 初始化直接死在 Failed to import encodings module。
//
// 实测可行、并且与 CPython 自己的 Py_Main 同序的做法是：
//   ① 先设 config.home（于是 sys.prefix 指向我们那一份运行时）；
//   ② 调一次 PyConfig_Read()（Py_Main 也这么做；它把内部状态准备好）；
//   ③ 再按官方语义读 <home>/python3XX._pth，把里面的路径**追加**到 module_search_paths；
//   ④ 最后才 Py_InitializeFromConfig()。
// 三条实测证据（同一份 embeddable 包、同一个 exe，2026-09-30）：
//   * 只设 home               => sys.path = []，Failed to import encodings module；
//   * 只追加 paths（不 Read）=> error reading frozen getpath.py；
//   * home + Read + 追加      => sys.path = [<home>/python314.zip, <home>]，JSON 可用，rc=0。
//
// 为什么自己读 ._pth 而不 shell 出去问 python.exe：包里那个 python.exe 是**可选**的
// （票 02 的清单里没有它），而判据只依赖盘上的文件；自己读也让用了哪几行可点名。
std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime) {
    if (config == nullptr) return "prepare_python_config: config 是空指针";
    if (runtime.home.empty()) return "prepare_python_config: 没有选中的运行时 home";

    if (PyStatus status = PyConfig_SetBytesString(config, &config->home, runtime.home.c_str());
        PyStatus_Exception(status)) {
        return std::string("config.home 设不上：") + (status.err_msg ? status.err_msg : "(no message)");
    }

    // ② Py_Main 也先 Read 一次。**顺序不能换**：Read 之前往 module_search_paths 里塞东西，
    // CPython 走的是另一条初始化分支（实测报 error reading frozen getpath.py）。
    PyStatus read_status = PyConfig_Read(config);
    if (PyStatus_Exception(read_status)) {
        return std::string("PyConfig_Read 失败：") +
               (read_status.err_msg ? read_status.err_msg : "(no message)");
    }

    // ③ 官方 embeddable 布局才读 ._pth；stock（本机安装的 CPython）布局的 sys.path 由 ① 的 home 自己算出来。
    // 判据是**按 ABI 算出来的那个文件名在不在**，而不是「随便有个 ._pth 就算」：
    // embeddable 包里它就叫 python3XX._pth，而「XX 与 exe 编出来的 ABI 不一致」正是失败模式之一。
    const std::string pth = pth_file_for(runtime.home, runtime.version);
    if (pth.empty()) {
        return "选中的运行时 ABI 读不出来，算不出 ._pth 的名字：" + runtime.home;
    }
    if (!file_exists(pth)) return std::string();   // stock 布局本来就没有它
    std::vector<std::string> entries;
    std::string error;
    if (!read_pth(pth, entries, error)) return error;
    if (entries.empty()) {
        return "python3XX._pth 里一条路径都没有：" + pth +
               "（标准库不会被找到；这是坏掉的运行时，不是回退能修的）";
    }
    for (const std::string& entry : entries) {
        wchar_t* wide = Py_DecodeLocale(entry.c_str(), nullptr);
        if (wide == nullptr) return "Py_DecodeLocale 解不出这条路径：" + entry;
        if (PyStatus status = PyWideStringList_Append(&config->module_search_paths, wide);
            PyStatus_Exception(status)) {
            PyMem_RawFree(wide);
            return std::string("module_search_paths 追加失败：") + entry + "：" +
                   (status.err_msg ? status.err_msg : "(no message)");
        }
    }
    config->module_search_paths_set = 1;
    return std::string();
}
int print_python_info(std::ostream& out, std::ostream& err) {
    const PythonRuntime runtime = resolve_python_runtime();
    for (const std::string& line : render_python_runtime(runtime)) out << line << "\n";
    if (!runtime.error.empty()) {
        err << runtime.error << "\n";
        return 2;
    }
    return 0;
}

}  // namespace mmdm
