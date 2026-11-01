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
    virtual std::vector<std::string> session_account() const = 0;

    virtual void borrow_interaction_context(const std::string &operator_name, InteractionContext *context) = 0;

    //  借出去那一份 context 的前台名（"谁在问"那一格）。默认由借出的那一方自己定；控制台借外层
    //  那一份跑一段代码时临时改成"console"，跑完恢复 —— 只有那一段代码用得上这两格。
    virtual void set_the_borrowed_surface(const std::string &) {}
    virtual void restore_the_borrowed_surface() {}

    virtual mmdm::CallStatus run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                              mmdm::OperatorResult &out, std::string *problem);

    //  一段脚本跑在一个最外层作用域里，与一条算子调用同一格：跑它的人只报"这一段开始了 / 这一段结束了"，
    //  最外层怎么算、要不要让窗口跟上一次，都由借出会话那一方那一处决定。没有窗口的宿主里两件事都不做。
    virtual unsigned begin_a_scope(bool it_is_a_call) { return 0; }
    virtual void end_a_scope(unsigned the_depth_it_took, bool it_did_something) {}

    //  一条声明写回编辑数据的算子，一次调用就是一次撤销：借出会话的一方在这里开一层 gesture，模块入口只管调。
    virtual void begin_an_edit_gesture(const std::string &) {}
    virtual void end_an_edit_gesture() {}

    virtual UiAskAnswer ask_choice(const std::string &question, const std::vector<std::string> &options) = 0;
    virtual UiAskAnswer ask_path(const std::string &kind) = 0;
};

mmdm::CallStatus run_the_operator_here(SessionAccess *access, const std::string &operator_name,
                                       const mmdm::Params &params, mmdm::OperatorResult &out, std::string *problem);

void set_session_access(SessionAccess *access);
void clear_session_access();

//  记下"这一跑有一条声明写回编辑数据的算子真的改了那份数据"：落点只有模块入口那一处（按声明与答案里
//  的 changed_edit_data 判，拒绝与"跑了但什么都没改"都不算），读的人是这一次执行收尾。
void note_a_script_wrote_edits();

SessionAccess *bound_session_access();

std::string no_session_refusal(const std::string &what);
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

    //  这一跑里至少有一条声明写回编辑数据的算子真的改了数据（模块入口那一处落，判据是那条声明与答案里的
    //  changed_edit_data）：脚本自己改过会话，跑完之后会话必须重算一次派生格；被拒绝的那一次什么都不算。
    bool wrote_edits = false;

    std::size_t account_before = 0;
    std::size_t account_after = 0;
    std::vector<std::string> account_lines;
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
    long long executions() const { return executions_; }

  private:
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
