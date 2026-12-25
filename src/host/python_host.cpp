import mmdm.gizmo;
import mmdm.operators;
import mmdm.runtime;
import mmdm.session;

import mmdm.text;
#include "host/python_script.h"
#include "host/python_script_internal.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ostream>
#include <string>
#include <vector>

#include "core/app_paths.h"
#include "core/path_text.h"
import mmdm.operator_base;

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#include <windows.h>
#endif

#include <Python.h>

namespace mmdm {

namespace {

std::FILE *open_script(const std::string &path) {
    std::FILE *fp = nullptr;
#ifdef _WIN32
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, nullptr, 0);
    if (wide_len > 0) {
        std::wstring wide;
        wide.resize_and_overwrite(
            static_cast<std::size_t>(wide_len), [&path](wchar_t *data, std::size_t size) -> std::size_t {
                const int written = MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, data, static_cast<int>(size));
                return written > 0 ? static_cast<std::size_t>(written - 1) : 0;
            });
        if (_wfopen_s(&fp, wide.c_str(), L"rb") == 0 && fp != nullptr)
            return fp;
    }
    fopen_s(&fp, path.c_str(), "rb");
#else
    fp = std::fopen(path.c_str(), "rb");
#endif
    return fp;
}

//   '-' is the whole script on the standard input: a tool that hands a script over does not have to leave a file
//   behind. The bytes are read before CPython starts, because after that the standard input belongs to it; the name a
//   failure and a traceback carry is '<stdin>', which is where the bytes came from.
const char kTheStandardInputName[] = "-";
const char kTheStandardInputTracebackName[] = "<stdin>";

bool script_comes_from_stdin(const std::string &script_path) { return script_path == kTheStandardInputName; }

//   A run that never got as far as executing anything is refused, and its report says so in the very words its stderr
//   line carries: what a caller that owns the layer reads is one fact, not a second spelling of it.
void refuse_the_run(ScriptReport *report, const std::string &why) { *report = refused_script(why); }

void note_embedded_python(const PythonRuntime &runtime) {
    ProcessLog::instance().note_python_started(Py_GetVersion(), runtime.home);
}

bool read_standard_input(std::string *out) {
    if (out == nullptr)
        return false;
#ifdef _WIN32
    //   Text mode would turn Ctrl-Z into the end of the script and CRLF into LF: a script is bytes, so they are read as
    //   bytes and handed to the compiler unchanged.
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    char buffer[65536];
    std::size_t got = 0;
    while ((got = std::fread(buffer, 1, sizeof buffer, stdin)) > 0)
        out->append(buffer, got);
    return std::ferror(stdin) == 0;
}

void pth_line(const std::string &raw, const std::string &base, std::vector<std::string> &entries) {
    std::string text = raw;
    while (!text.empty() && (text.back() == ' ' || text.back() == '\t'))
        text.pop_back();
    std::size_t first = 0;
    while (first < text.size() && (text[first] == ' ' || text[first] == '\t'))
        ++first;
    text = text.substr(first);
    if (text.empty() || text[0] == '#')
        return;
    //   ._pth 里的 import 行是给库自己的指令，不是一条路径：读这里的这一侧照默认值已经 import 了 site。
    if (text.compare(0, 7, "import ") == 0)
        return;
    const bool absolute = (text.size() >= 2 && text[1] == ':') || text[0] == '/' || text[0] == '\\';
    entries.push_back(absolute ? text : TextBuilder().literal(base).literal("/").literal(text).take());
}

bool read_pth(const std::string &path, std::vector<std::string> &entries, std::string &error) {
    std::FILE *fp = open_script(path);
    if (fp == nullptr) {
        error = TextBuilder().literal("cannot read python3XX._pth: ").literal(path).take();
        return false;
    }
    const std::string base = path.substr(0, path.find_last_of('/'));
    std::string line;
    int c = 0;
    while ((c = std::fgetc(fp)) != EOF) {
        if (c == '\n') {
            pth_line(line, base, entries);
            line.clear();
            continue;
        }
        if (c != '\r')
            line.push_back(static_cast<char>(c));
    }
    if (!line.empty())
        pth_line(line, base, entries);
    std::fclose(fp);
    return true;
}

std::string u8(const std::vector<std::string> &lines) {
    TextBuilder out;
    for (const std::string &line : lines)
        out.literal(line).literal("\n");
    return out.take();
}

// 官方包命名 python 主版本次版本直接相连，中间点去掉。

std::string pth_file_for(const std::string &home, const std::string &abi) {
    if (home.empty())
        return std::string();
    const std::size_t dot = abi.find('.');
    if (dot == std::string::npos || dot + 1 >= abi.size())
        return std::string();
    TextBuilder out;
    out.literal(home)
        .push(static_cast<char>(47))
        .literal("python")
        .literal(abi.substr(0, dot))
        .literal(abi.substr(dot + 1))
        .literal("._pth");
    return out.take();
}

}

namespace {

//  One interpreter serves every script of a run, whichever front end started it: the first one to arrive initializes
//  it, the last one to leave finalizes it, and the ones between reuse the same __main__.
int g_python_users = 0;
PyObject *g_main_module = nullptr;

void join_the_interpreter() {
    if (g_python_users == 0)
        g_main_module = PyImport_AddModule("__main__");
    ++g_python_users;
}

std::string bundled_pip_directory() {
    const std::string exe = executable_dir();
    if (exe.empty())
        return {};
    const auto vendor = from_utf8(exe) / "python_vendor";
    return file_exists(to_utf8(vendor / "pip" / "__main__.py")) ? to_utf8(vendor) : std::string();
}

bool configure_packages(const std::string &prefix, const std::string &vendor, bool for_pip) {
    PyObject *globals = Py_BuildValue("{s:s,s:s,s:O}", "prefix", prefix.c_str(), "vendor", vendor.c_str(), "for_pip",
                                      for_pip ? Py_True : Py_False);
    if (globals == nullptr)
        return false;
    PyObject *result = PyRun_String(R"PY(
import os, site, sys

if vendor:
    sys.path.insert(0, vendor)
if prefix and (for_pip or os.path.isdir(prefix)):
    prefix = os.path.abspath(prefix)
    if for_pip:
        # Pip uses the active prefix for installs and leaves distributions outside it alone on uninstall.
        sys.prefix = sys.exec_prefix = prefix
        os.environ.setdefault("PIP_ONLY_BINARY", ":all:")
        # Pip reads the environment value directly into warn_script_location.
        os.environ.setdefault("PIP_NO_WARN_SCRIPT_LOCATION", "0")
    import sysconfig
    paths = sysconfig.get_paths("venv", vars={"base": prefix, "platbase": prefix})
    if for_pip:
        defaults = sysconfig.get_paths()
        if any(defaults[key] != paths[key] for key in ("purelib", "platlib", "scripts", "data")):
            raise RuntimeError("The default Python installation scheme is not rooted in the private packages directory")
        os.makedirs(prefix, exist_ok=True)
        try:
            with open(os.path.join(prefix, "pyvenv.cfg"), "x", encoding="utf-8") as cfg:
                print("include-system-site-packages = false", file=cfg)
        except FileExistsError:
            pass
    for path in dict.fromkeys((paths["purelib"], paths["platlib"])):
        if for_pip:
            sys.path.append(path)
        elif os.path.isdir(path):
            site.addsitedir(path)
)PY",
                                    Py_file_input, globals, globals);
    Py_DECREF(globals);
    if (result == nullptr)
        return false;
    Py_DECREF(result);
    return true;
}

std::string load_python_package(const PythonRuntime &runtime) {
    if (!import_python_package()) {
        PyErr_Print();
        Py_FinalizeEx();
        return "cannot import the mmdm package from python_scripts";
    }
    if (runtime.is_portable() &&
        !configure_packages(packages_dir(resolve_data_dirs()), bundled_pip_directory(), false)) {
        PyErr_Print();
        Py_FinalizeEx();
        return "cannot configure the Python package paths";
    }
    return {};
}

bool leave_the_interpreter() {
    if (g_python_users == 0)
        return false;
    --g_python_users;
    if (g_python_users > 0)
        return false;
    g_main_module = nullptr;
    return true;
}

}

namespace {

//   The run's interpreter may already be up: a window imports its scripts before this script is run, so that
//   holder is still there when the script arrives. Such a script joins that interpreter instead of initializing a
//   second one - one run, one interpreter, one __main__ - and puts its own words in sys.argv, which the config below
//   sets only on the path that initializes.
bool an_interpreter_is_already_up() { return g_python_users > 0; }

void set_script_arguments(const std::vector<std::string> &words) {
    PyObject *sys = PyImport_ImportModule("sys");
    if (sys == nullptr) {
        PyErr_Clear();
        return;
    }
    PyObject *argv = PyList_New(0);
    for (const std::string &word : words) {
        PyObject *one = PyUnicode_DecodeFSDefault(word.c_str());
        if (one == nullptr || argv == nullptr || PyList_Append(argv, one) != 0)
            PyErr_Clear();
        Py_XDECREF(one);
    }
    if (argv == nullptr || PyObject_SetAttrString(sys, "argv", argv) != 0)
        PyErr_Clear();
    Py_XDECREF(argv);
    Py_DECREF(sys);
}

int run_python_script(const std::string &script_path, const std::vector<std::string> &script_args,
                      ScriptReport *report) {
    report->name = script_path == "-" ? kTheStandardInputTracebackName : script_path;
    const bool joins_an_interpreter = an_interpreter_is_already_up();
    PythonRuntime runtime;
    if (!joins_an_interpreter) {
        runtime = resolve_python_runtime();
        if (!runtime.error.empty()) {
            ProcessLog::instance().note_python_problem(runtime.error);
            refuse_the_run(report, runtime.error);
            return operators::kRefused;
        }
        // python3XX.dll 住在 exe 旁 python/ 下，加载器不会去那里找；首次用 CPython 前必须把该目录登记给加载器（DELAYLOAD 为这一刻）。
        // 加载期那次解析由便携 exe 清单里的 python 程序集包了；首次用 CPython 前再把该目录登记一次，扩展模块自己还要的那些
        // DLL 也就能从同一个目录里解析。

        register_python_runtime_dll_dir(runtime);
        if (!runtime.fallback_note.empty())
            ProcessLog::instance().note_python_fallback(runtime.fallback_note);
    }

    const bool from_stdin = script_comes_from_stdin(script_path);
    const std::string name = from_stdin ? std::string(kTheStandardInputTracebackName) : script_path;
    std::string source;
    std::FILE *fp = nullptr;
    if (from_stdin) {
        if (!read_standard_input(&source)) {
            const std::string why = TextBuilder()
                                        .literal("python script: cannot read ")
                                        .literal(script_path)
                                        .literal(" from the standard input")
                                        .take();
            refuse_the_run(report, why);
            return operators::kRefused;
        }
    } else {
        fp = open_script(script_path);
        if (fp == nullptr) {
            const std::string why = TextBuilder().literal("cannot open python script: ").literal(script_path).take();
            refuse_the_run(report, why);
            return operators::kRefused;
        }
    }

    std::vector<std::string> argv_strings;
    argv_strings.push_back(script_path);
    argv_strings.insert(argv_strings.end(), script_args.begin(), script_args.end());
    std::vector<char *> argv;
    argv.reserve(argv_strings.size());
    for (auto &s : argv_strings)
        argv.push_back(const_cast<char *>(s.c_str()));

    if (joins_an_interpreter) {
        join_the_interpreter();
        set_script_arguments(argv_strings);
        program_directories_on_path();
    } else {
        PyConfig config;
        PyConfig_InitPythonConfig(&config);
        config.parse_argv = 0;
        if (const std::string problem = prepare_python_config(&config, runtime); !problem.empty()) {
            ProcessLog::instance().note_python_problem(problem);
            refuse_the_run(report, problem);
            if (fp != nullptr)
                std::fclose(fp);
            PyConfig_Clear(&config);
            return operators::kRefused;
        }
        PyStatus status = PyConfig_SetBytesArgv(&config, static_cast<int>(argv.size()), argv.data());
        if (PyStatus_Exception(status)) {
            if (fp != nullptr)
                std::fclose(fp);
            PyConfig_Clear(&config);
            Py_ExitStatusException(status);
        }

        if (const std::string register_problem = register_python_modules(); !register_problem.empty()) {
            ProcessLog::instance().note_python_problem(register_problem);
            refuse_the_run(report, register_problem);
            if (fp != nullptr)
                std::fclose(fp);
            PyConfig_Clear(&config);
            return operators::kRefused;
        }

        status = Py_InitializeFromConfig(&config);
        PyConfig_Clear(&config);
        if (PyStatus_Exception(status)) {
            if (fp != nullptr)
                std::fclose(fp);
            Py_ExitStatusException(status);
        }

        // Where the interpreter came from is a note for the person reading the terminal, not the script's output:
        // a script's stdout belongs to the script (an agent front end speaks JSON on it).
        note_embedded_python(runtime);
        if (const std::string problem = load_python_package(runtime); !problem.empty()) {
            ProcessLog::instance().note_python_problem(problem);
            refuse_the_run(report, problem);
            if (fp != nullptr)
                std::fclose(fp);
            return operators::kRefused;
        }
        join_the_interpreter();
        program_directories_on_path();
    }

    int rc = 0;
    report->ran = true;
    if (from_stdin) {
        //   One script body, compiled under the name the bytes came from: what a file gets from PyRun_SimpleFile, and
        //   the same traceback shape, without a file that was never there.
        PyObject *main_module = PyImport_AddModule("__main__");
        PyObject *globals = main_module == nullptr ? nullptr : PyModule_GetDict(main_module);
        PyObject *compiled =
            globals == nullptr ? nullptr : Py_CompileString(source.c_str(), name.c_str(), Py_file_input);
        if (compiled == nullptr) {
            rc = -1;
        } else {
            PyObject *result = PyEval_EvalCode(compiled, globals, globals);
            Py_DECREF(compiled);
            if (result == nullptr)
                rc = -1;
            else
                Py_DECREF(result);
        }
    } else {
        //   PyRun_SimpleFileExFlags prints and clears an uncaught exception before returning, so the observer would
        //   have no traceback to read; running the file into __main__ directly leaves the failure pending here.
        PyObject *main_module = PyImport_AddModule("__main__");
        PyObject *globals = main_module == nullptr ? nullptr : PyModule_GetDict(main_module);
        if (globals == nullptr) {
            rc = -1;
        } else {
            if (PyDict_GetItemString(globals, "__file__") == nullptr) {
                PyObject *file_name = PyUnicode_DecodeFSDefault(name.c_str());
                if (file_name != nullptr) {
                    if (PyDict_SetItemString(globals, "__file__", file_name) != 0)
                        PyErr_Clear();
                    Py_DECREF(file_name);
                } else {
                    PyErr_Clear();
                }
            }
            PyObject *result = PyRun_FileExFlags(fp, name.c_str(), Py_file_input, globals, globals, 0, nullptr);
            if (result == nullptr) {
                rc = -1;
            } else {
                Py_DECREF(result);
                rc = 0;
            }
        }
        std::fclose(fp);
    }
    if (rc == -1) {
        if (PyErr_Occurred() != nullptr) {
            read_the_pending_failure(nullptr, &report->traceback);
            PyErr_Print();
        }
        rc = operators::kJudgedNo;
    }

    if (leave_the_interpreter() && Py_FinalizeEx() < 0 && rc == 0)
        rc = 1;
    return rc;
}

}

int CommandFront::run_script(const ScriptArguments &named) {
    return in_script_scope(*this,
                           [&] {
                               ScriptReport report;
                               report.exit_code = run_python_script(named.script, named.script_args, &report);
                               return report;
                           })
        .exit_code;
}

PythonHost::PythonHost() {
    if (g_python_users > 0) {
        join_the_interpreter();
        main_module_ = g_main_module;
        return;
    }
    const PythonRuntime runtime = resolve_python_runtime();
    if (!runtime.error.empty()) {
        ProcessLog::instance().note_python_problem(runtime.error);
        problem_ = runtime.error;
        return;
    }
    register_python_runtime_dll_dir(runtime);
    if (!runtime.fallback_note.empty())
        ProcessLog::instance().note_python_fallback(runtime.fallback_note);

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;
    const std::string config_problem = prepare_python_config(&config, runtime);
    if (!config_problem.empty()) {
        ProcessLog::instance().note_python_problem(config_problem);
        PyConfig_Clear(&config);
        problem_ = config_problem;
        return;
    }
    if (const std::string why = register_python_modules(); !why.empty()) {
        ProcessLog::instance().note_python_problem(why);
        PyConfig_Clear(&config);
        problem_ = why;
        return;
    }
    const PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        Py_ExitStatusException(status);
        problem_ = status.err_msg != nullptr ? std::string(status.err_msg)
                                             : std::string("cannot initialize the embedded interpreter");
        return;
    }
    note_embedded_python(runtime);
    problem_ = load_python_package(runtime);
    if (!problem_.empty()) {
        ProcessLog::instance().note_python_problem(problem_);
        return;
    }
    join_the_interpreter();
    main_module_ = g_main_module;
}

PythonHost::~PythonHost() {
    if (!problem_.empty())
        return;
    if (!leave_the_interpreter())
        return;
    if (Py_FinalizeEx() < 0)
        ProcessLog::instance().note_python_finalize_warning();
}

PyObject *PythonHost::fresh_globals() const {
    if (main_module_ == nullptr)
        return nullptr;
    PyObject *dict = PyDict_New();
    if (dict == nullptr)
        return nullptr;
    PyObject *builtins = PyEval_GetBuiltins();
    if (builtins != nullptr && PyDict_SetItemString(dict, "__builtins__", builtins) != 0) {
        Py_DECREF(dict);
        return nullptr;
    }
    return dict;
}

std::string prepare_python_config(PyConfig *config, const PythonRuntime &runtime) {
    if (config == nullptr)
        return "prepare_python_config: config is a null pointer";
    if (runtime.home.empty())
        return "prepare_python_config: no runtime home was selected";

    // The site module reads PYTHONUSERBASE from os.environ independently of CPython startup overrides.
    config->use_environment = 0;
    config->user_site_directory = !runtime.is_portable();
    config->safe_path = 1;
    config->write_bytecode = 0;

    if (PyStatus status = PyConfig_SetBytesString(config, &config->home, runtime.home.c_str());
        PyStatus_Exception(status)) {
        return std::string("cannot set config.home: ") + (status.err_msg ? status.err_msg : "(no message)");
    }

    PyStatus read_status = PyConfig_Read(config);
    if (PyStatus_Exception(read_status)) {
        return std::string("PyConfig_Read failed: ") + (read_status.err_msg ? read_status.err_msg : "(no message)");
    }

    const std::string pth = pth_file_for(runtime.home, runtime.version);
    if (pth.empty()) {
        return TextBuilder()
            .literal("the selected runtime's ABI cannot be read, so the ._pth name cannot be computed: ")
            .literal(runtime.home)
            .take();
    }
    if (!file_exists(pth))
        return std::string();
    std::vector<std::string> entries;
    std::string error;
    if (!read_pth(pth, entries, error))
        return error;
    if (entries.empty()) {
        return TextBuilder()
            .literal("python3XX._pth holds no path at all: ")
            .literal(pth)
            .literal(" (the standard library will not be found; that is a broken runtime, not something a fallback can "
                     "repair)")
            .take();
    }
    for (const std::string &entry : entries) {
        wchar_t *wide = Py_DecodeLocale(entry.c_str(), nullptr);
        if (wide == nullptr)
            return TextBuilder().literal("Py_DecodeLocale cannot decode this path: ").literal(entry).take();
        if (PyStatus status = PyWideStringList_Append(&config->module_search_paths, wide); PyStatus_Exception(status)) {
            PyMem_RawFree(wide);
            return TextBuilder()
                .literal("cannot append to module_search_paths: ")
                .literal(entry)
                .literal(": ")
                .literal(status.err_msg ? status.err_msg : "(no message)")
                .take();
        }
    }
    config->module_search_paths_set = 1;
    return std::string();
}

int run_pip(const std::vector<std::string> &args, const PythonRuntime &runtime) {
    const auto refuse = [](const std::string &reason) {
        ProcessLog::instance().note_python_problem(reason);
        return operators::kRefused;
    };
    const std::string vendor = bundled_pip_directory();
    if (vendor.empty())
        return refuse("Bundled pip is missing from python_vendor next to mmdm.");
    const DataDirs dirs = resolve_data_dirs();
    if (!dirs.error.empty())
        return refuse(dirs.error);
    const std::string prefix = packages_dir(dirs);
    if (prefix.empty())
        return refuse("No packages directory could be resolved.");

    register_python_runtime_dll_dir(runtime);

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;
    if (const std::string problem = prepare_python_config(&config, runtime); !problem.empty()) {
        PyConfig_Clear(&config);
        return refuse(problem);
    }
    std::vector<char *> argv;
    argv.reserve(args.size());
    for (const auto &arg : args)
        argv.push_back(const_cast<char *>(arg.c_str()));
    PyStatus status = PyConfig_SetBytesArgv(&config, static_cast<Py_ssize_t>(argv.size()), argv.data());
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.run_module, L"pip");
    if (!PyStatus_Exception(status))
        status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status))
        Py_ExitStatusException(status);

    if (!configure_packages(prefix, vendor, true)) {
        PyErr_Print();
        Py_FinalizeEx();
        return refuse("Cannot configure the private pip environment.");
    }
    return Py_RunMain();
}

int print_python_info(std::ostream &out, std::ostream &err) {
    const PythonRuntime runtime = resolve_python_runtime();
    for (const std::string &line : render_python_runtime(runtime))
        out << line << "\n";
    if (runtime.is_portable()) {
        const std::string packages = packages_dir(resolve_data_dirs());
        out << "[INFO] packages root: " << (packages.empty() ? "(no data root)" : packages) << "\n";
    }
    if (!runtime.error.empty()) {
        err << runtime.error << "\n";
        return operators::kRefused;
    }
    return operators::kJudgedYes;
}

}
