#pragma once

struct PyConfig;
typedef struct PyConfig PyConfig;
struct _object;
typedef struct _object PyObject;

#include <memory>
#include <ostream>
#include <string>
#include <utility>
#include <vector>

#include "operators/registry.h"
#include "runtime/runtime_home.h"

namespace mmdm {

struct PythonEntryDecl {
    std::string name;
    bool needs_context;
    std::string summary;
};
const std::vector<PythonEntryDecl> &python_module_entries();

struct PythonRefusalDecl {
    std::string exception_name;
    std::string base_class;
    CallStatus status;
};
const std::vector<PythonRefusalDecl> &python_module_refusals();

const char *python_module_name();

typedef PyObject *(*PythonModuleInit)(void);

const char *ui_python_module_name();
void register_ui_python_module(PythonModuleInit init, const std::vector<PythonEntryDecl> &entries,
                               const std::vector<PythonRefusalDecl> &refusals);
bool ui_python_module_present();
PythonModuleInit ui_python_module_init();
const std::vector<PythonEntryDecl> &ui_python_module_entries();
const std::vector<PythonRefusalDecl> &ui_python_module_refusals();
const PythonRefusalDecl &python_module_refusal(CallStatus status);

int run_python_script(const std::string &script_path, const std::vector<std::string> &script_args);

std::string prepare_python_config(PyConfig *config, const PythonRuntime &runtime);

int print_python_info(std::ostream &out, std::ostream &err);

class PythonHost {
  public:
    PythonHost();
    ~PythonHost();
    PythonHost(const PythonHost &) = delete;
    PythonHost &operator=(const PythonHost &) = delete;

    bool ok() const { return problem_.empty(); }
    const std::string &problem() const { return problem_; }
    PyObject *main_module() const { return main_module_; }
    PyObject *fresh_globals() const;

  private:
    std::string problem_;
    PyObject *main_module_ = nullptr;
};

struct UiAskAnswer {
    bool refused = false;
    std::string answer;
    std::string refusal;
    std::vector<std::string> report;
};
class SessionAccess {
  public:
    virtual ~SessionAccess() = default;

    //  借条只能从会话借出来：借出那一方手上才有构造它的那一格，于是这一条一定带着会话。
    virtual InteractionContext &borrow_interaction_context(const std::string &operator_name) = 0;

    //  借出去那一份 context 的前台名（"谁在问"那一格）。默认由借出的那一方自己定；控制台借外层
    //  那一份跑一段代码时临时改成"console"，跑完恢复 —— 只有那一段代码用得上这两格。
    virtual void set_the_borrowed_surface(const std::string &) {}
    virtual void restore_the_borrowed_surface() {}

    virtual UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) = 0;
};

void set_session_access(SessionAccess *access);
void clear_session_access();

SessionAccess *bound_session_access();

std::string no_window_refusal(const std::string &what);

struct ScriptReport {
    bool ready = false;
    std::string problem;
    bool ran = false;
    bool refused = false;
    int exit_code = 0;
    std::string text;
    std::string traceback;
    std::string refusal;

    //  text 是这一次写往 stdout 的文字；这里这三格是同一个命名空间里的另外三件事实：
    //  stderr 上写下的全部文字（未捕获异常的 traceback 接在后面，report.traceback 那一格照旧）,
    //  命名空间里那个 result 写成 JSON 的样子（初值 {}，写不成时是空串）,
    //  以及写不成时点名的那个键与那里的类型。
    std::string stderr_text;
    std::string result_json = "{}";
    std::string result_problem;

    //  这一条是打断结束的：宿主在它跑着的时候收到过一次打断，而它最后停在未捕获的异常上。
    bool interrupted = false;
};

struct ScriptRecordLine {
    std::string code;
    std::string verdict;
    bool judged_yes = false;
};
ScriptRecordLine script_record_line(const std::string &code, const ScriptReport &report);

class ScriptInterpreter {
  public:
    ScriptInterpreter();
    ~ScriptInterpreter();
    ScriptInterpreter(const ScriptInterpreter &) = delete;
    ScriptInterpreter &operator=(const ScriptInterpreter &) = delete;

    bool ready() const;
    const std::string &problem() const;
    ScriptReport run(const std::string &code);
    //  一条请求一份新的命名空间：上一次的名字一个都不留（run 会攒着它们，那是旧答案要用的一格）。
    ScriptReport run_fresh(const std::string &code);
    //  一个脚本文件：每一次一份新的命名空间，traceback 指得到盘上这一份文件（文件名与行号）。
    ScriptReport run_file(const std::string &path);
    long long executions() const { return executions_; }

  private:
    ScriptReport run_source(const std::string &code, const std::string &filename, bool program);

    std::unique_ptr<PythonHost> host_;
    PyObject *globals_ = nullptr;
    long long executions_ = 0;
};

// 这一次执行 print 出来的字节是否已经实时写到了真的标准输出：capture 把每一段写穿过去，写穿成功就是"已经在那里
// 了"，前端不必再把 report.text 重放一遍（重放会让同一份输出出现两次）。

bool script_stdout_was_forwarded();

// request_interrupt 不等 GIL：PyErr_SetInterrupt 只置中断标志（async-signal-safe），纯 Python 循环也能收到；阻塞在 C 调用里的一段收不到。

void interrupt_running_script();

}
