//   嵌入式解释器的那一半：运行时怎么找、<home>/python3XX._pth 那几行给出来的 sys.path、
//   起停那一份引用计数（PythonHost），以及命令行那条**一次性**的脚本入口（run_python_script）
//   与它把一次未捕获的拒绝变成进程码的那一处。一次执行的执行器在 embedded_python.cpp，
//   两个 Python 出口那一面在 embedded_python_module.cpp。
#include "cli/embedded_python.h"
#include "cli/embedded_python_internal.h"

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

#include <Python.h>


namespace mmdm {

namespace {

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

// 必须与 CLI 同码结束（rc = 那个拒绝的码，而不是 Python 未捕获异常的通用码 1 —— 那会让"拒绝"与
// "脚本自己崩了"混成一类）。捕获住之后脚本自己决定退出码（rc 由脚本负责），这是刻意的逃生口。
// 判据必须是**最后那个未捕获异常的种类**（它的 exit_code 类属性），不能在 raise 时记一个标记就完事：
// 脚本 catch 住拒绝之后再崩在别处（ValueError）时，"标记法"会错报 2 —— 那正好是反向的同一类混淆。
// PyErr_Print 把未捕获异常记进 sys.last_exc）-> 问 sys.last_exc 一次。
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
        error = "the python3XX._pth holds an import line this implementation does not support (the official "
                "embeddable package ships none): " + text;
        return false;
    }
    const bool absolute = (text.size() >= 2 && text[1] == ':') || text[0] == '/' || text[0] == '\\';
    entries.push_back(absolute ? text : base + "/" + text);
    return true;
}


//   * 相对路径按 ._pth 文件自己所在目录解析（这就是为什么 "." 表示 home 自己）；
// 不认识的形状**不改写**："import ..." 那类行 CPython 会当成 importlib 的 import 处理，
// 本仓库不带，于是这里点名拒绝 —— 静默跳过就是"标准库悄悄少了东西"。
bool read_pth(const std::string& path, std::vector<std::string>& entries, std::string& error) {
    std::FILE* fp = open_script(path);
    if (fp == nullptr) {
        error = "cannot read python3XX._pth: " + path;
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

// ============================================================================
// 缺什么就报什么：这几句话是**那个**前端要交出去的具名拒绝
// ============================================================================

//   一个会话蕴含一个窗口（窗口持有会话）。所以「缺窗口」「缺会话」这两句拒绝都问注册表那
//   **唯一**的一份实现（operators/registry.cpp 的 missing_context_reason）⇒ 同一件拒绝在
//   命令行、在控制台、在端口上是**逐字相同**的那一句，而不是每个前端各写一遍（前端一写就漂）。
std::string no_session_refusal_impl(const std::string& what)
{
    return missing_context_reason(kNeedsSession, what);
}

std::string no_window_refusal_impl(const std::string& what)
{
    return missing_context_reason(kNeedsWindow, what);
}

}  // namespace

std::string no_session_refusal(const std::string& what) { return no_session_refusal_impl(what); }

std::string no_window_refusal(const std::string& what) { return no_window_refusal_impl(what); }

namespace {

//   两个出口都登记进 inittab：算子层那一个永远在；界面层那一个在**这个前端有它的时候**是真的，
//   否则是那一次具名拒绝（import 当场失败，说的不是"这个名字不存在"）。两处起停（脚本入口那条路
//   与窗口那个长活解释器）共用这一份 ⇒ "这个前端有没有第二层"只有一个答案。
std::string register_python_modules()
{
    if (PyImport_AppendInittab(python_module_name(), PyInit_mmdm) != 0) {
        return "cannot register the embedded '" + std::string(python_module_name()) + "' module";
    }
    if (PyImport_AppendInittab(ui_python_module_name(), ui_python_module_init()) != 0) {
        return "cannot register the embedded '" + std::string(ui_python_module_name()) + "' module";
    }
    return std::string();
}

}  // namespace

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args) {
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        std::fprintf(stderr, "%s\n", runtime.error.c_str());
        return exit_code_refused();   // 拒绝 = 2，问那一份定义（不再写字面量）
    }
    // python3XX.dll 住在 <exe 旁>/python/ 里，而加载器不会去那里找它：
    // 第一次用到 CPython **之前**必须先把那个目录登记给加载器（exe 链接了 /DELAYLOAD 就是为了这一刻）。
    register_python_runtime_dll_dir(runtime);
    // 回退是**可见**的：静默沿用构建机路径正是要消灭的失败模式。
    if (!runtime.fallback_note.empty()) {
        std::fprintf(stderr, "[WARN] %s\n", runtime.fallback_note.c_str());
    }

    std::FILE* fp = open_script(script_path);
    if (fp == nullptr) {
        std::fprintf(stderr, "[FAIL] cannot open python script: %s\n", script_path.c_str());
        return exit_code_refused();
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
    if (const std::string problem = prepare_python_config(&config, runtime); !problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
        std::fclose(fp);
        PyConfig_Clear(&config);
        return exit_code_refused();
    }
    PyStatus status = PyConfig_SetBytesArgv(&config, static_cast<int>(argv.size()), argv.data());
    if (PyStatus_Exception(status)) {
        std::fclose(fp);
        PyConfig_Clear(&config);
        Py_ExitStatusException(status);
    }

    if (const std::string register_problem = register_python_modules(); !register_problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", register_problem.c_str());
        std::fclose(fp);
        PyConfig_Clear(&config);
        return exit_code_refused();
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
        const int refusal = uncaught_refusal_exit_code();
        if (PyErr_Occurred() != nullptr) PyErr_Print();   // 与 PyRun_SimpleFileExFlags 同一处理
        rc = refusal > 0 ? refusal : 1;
    }
    if (rc != 0) std::fprintf(stderr, "[FAIL] python script failed: %s (exit %d)\n", script_path.c_str(), rc);

    if (Py_FinalizeEx() < 0 && rc == 0) rc = 1;
    return rc;
}

namespace {

//   解释器是**进程里一份**：控制台要一个长活的命名空间，命令行脚本入口要一次性的。
//   起停都走这一个引用计数，于是「起一次」只有一份实现（同一份 sys.path 口径），而嵌套
//   持有（脚本入口那一层与执行器那一层各持一个）不会互相 Finalize。
int g_python_users = 0;
PyObject* g_main_module = nullptr;

}  // namespace

PythonHost::PythonHost()
{
    if (g_python_users > 0) {   // 已经在跑：只加一次引用
        ++g_python_users;
        main_module_ = g_main_module;
        return;
    }
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        std::fprintf(stderr, "%s\n", runtime.error.c_str());
        problem_ = runtime.error;
        return;
    }
    // python3XX.dll 住在 <exe 旁>/python/ 里，而加载器不会去那里找它：
    // 第一次用到 CPython **之前**必须先把那个目录登记给加载器。
    register_python_runtime_dll_dir(runtime);
    // 回退是**可见**的：静默沿用构建机路径正是要消灭的失败模式。
    if (!runtime.fallback_note.empty()) {
        std::fprintf(stderr, "[WARN] %s\n", runtime.fallback_note.c_str());
    }

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;   // sys.argv 自己给，别让 CPython 去解析命令行
    const std::string config_problem = prepare_python_config(&config, runtime);
    if (!config_problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", config_problem.c_str());
        PyConfig_Clear(&config);
        problem_ = config_problem;
        return;
    }
    if (const std::string why = register_python_modules(); !why.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", why.c_str());
        PyConfig_Clear(&config);
        problem_ = why;
        return;
    }
    const PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        Py_ExitStatusException(status);   // 打印原因并以非 0 结束
        problem_ = status.err_msg != nullptr ? std::string(status.err_msg)
                                             : std::string("cannot initialize the embedded interpreter");
        return;
    }
    std::printf("[INFO] embedded CPython %s (home=%s)\n", Py_GetVersion(), runtime.home.c_str());
    std::fflush(stdout);
    g_main_module = PyImport_AddModule("__main__");   // 借用引用
    main_module_ = g_main_module;
    ++g_python_users;
}

PythonHost::~PythonHost()
{
    if (!problem_.empty() || g_python_users == 0) return;   // 没起来就没什么可停的
    --g_python_users;
    if (g_python_users > 0) return;
    g_main_module = nullptr;
    if (Py_FinalizeEx() < 0) {
        std::fprintf(stderr, "[WARN] the embedded interpreter did not finalize cleanly\n");
    }
}

PyObject* PythonHost::fresh_globals() const
{
    if (main_module_ == nullptr) return nullptr;
    PyObject* dict = PyDict_New();
    if (dict == nullptr) return nullptr;
    //   __builtins__ 必须真的塞进去：这份命名空间不是 __main__.__dict__，不会自动有它。
    PyObject* builtins = PyEval_GetBuiltins();
    if (builtins != nullptr && PyDict_SetItemString(dict, "__builtins__", builtins) != 0) {
        Py_DECREF(dict);
        return nullptr;
    }
    return dict;
}

// 关键是它**不加载 CPython**（可以在"连不上运行时"的机器上跑，判据才有得判）。
// <home>/python3XX._pth 那几行给。实测在 embeddable 前缀上设 config.home 会**绕过** ._pth
// （CPython 转而去找 <home>/Lib、<home>/../Lib 那套 stock 布局）=> sys.path 是空的，
// 初始化直接死在 Failed to import encodings module。
//   ① 先设 config.home（于是 sys.prefix 指向我们那一份运行时）；
//   ② 调一次 PyConfig_Read()（Py_Main 也这么做；它把内部状态准备好）；
//   ③ 再按官方语义读 <home>/python3XX._pth，把里面的路径**追加**到 module_search_paths；
//   ④ 最后才 Py_InitializeFromConfig()。
//   * 只设 home               => sys.path = []，Failed to import encodings module；
//   * home + Read + 追加      => sys.path = [<home>/python314.zip, <home>]，JSON 可用，rc=0。
// 为什么自己读 ._pth 而不 shell 出去问 python.exe：包里那个 python.exe 是**可选**的
// 而判据只依赖盘上的文件；自己读也让用了哪几行可点名。
std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime) {
    if (config == nullptr) return "prepare_python_config: config is a null pointer";
    if (runtime.home.empty()) return "prepare_python_config: no runtime home was selected";

    if (PyStatus status = PyConfig_SetBytesString(config, &config->home, runtime.home.c_str());
        PyStatus_Exception(status)) {
        return std::string("cannot set config.home: ") + (status.err_msg ? status.err_msg : "(no message)");
    }

    // CPython 走的是另一条初始化分支（实测报 error reading frozen getpath.py）。
    PyStatus read_status = PyConfig_Read(config);
    if (PyStatus_Exception(read_status)) {
        return std::string("PyConfig_Read failed: ") +
               (read_status.err_msg ? read_status.err_msg : "(no message)");
    }

    // 判据是**按 ABI 算出来的那个文件名在不在**，而不是「随便有个 ._pth 就算」：
    // embeddable 包里它就叫 python3XX._pth，而「XX 与 exe 编出来的 ABI 不一致」正是失败模式之一。
    const std::string pth = pth_file_for(runtime.home, runtime.version);
    if (pth.empty()) {
        return "the selected runtime's ABI cannot be read, so the ._pth name cannot be computed: " + runtime.home;
    }
    if (!file_exists(pth)) return std::string();   // stock 布局本来就没有它
    std::vector<std::string> entries;
    std::string error;
    if (!read_pth(pth, entries, error)) return error;
    if (entries.empty()) {
        return "python3XX._pth holds no path at all: " + pth +
               " (the standard library will not be found; that is a broken runtime, not something a fallback can repair)";
    }
    for (const std::string& entry : entries) {
        wchar_t* wide = Py_DecodeLocale(entry.c_str(), nullptr);
        if (wide == nullptr) return "Py_DecodeLocale cannot decode this path: " + entry;
        if (PyStatus status = PyWideStringList_Append(&config->module_search_paths, wide);
            PyStatus_Exception(status)) {
            PyMem_RawFree(wide);
            return std::string("cannot append to module_search_paths: ") + entry + ": " +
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
        return exit_code_refused();   // 「跑不起来这份运行时」是拒绝：什么都没做（不是字面量 2）
    }
    return exit_code_judged(true);
}

}  // namespace mmdm
