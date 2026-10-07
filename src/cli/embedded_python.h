#pragma once

// 所以本头文件只声明有一个这样的结构体，把它塞进函数签名**指针**里；
struct PyConfig;
typedef struct PyConfig PyConfig;
//   同理：解释器对象也只是一个**指针**（这份头文件不进 Python.h 的依赖面）。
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

// ---- 模块表面（Python 那一侧真正的声明；--api-json 报的就是它） ----
//
// 为什么它是**声明**而不是文档里的一段话：`mmdm` 模块对外只有这两个入口与这四种拒绝，
// 而它们的定义就在下面那个文件里（kMethods 与 kRefusalTypes）。文档（包里那份 Python API
// 说明）从这张表渲染 ⇒ 文档与模块不可能漂成两份。

struct PythonEntryDecl {
    std::string name;
    bool needs_context;         // 这条入口是不是要走交互上下文（invoke 那一侧）
    std::string summary;        // 一句人话（英文接口文本）
};
const std::vector<PythonEntryDecl>& python_module_entries();

struct PythonRefusalDecl {
    std::string exception_name;  // mmdm.<这个>
    std::string base_class;      // 兼容用的基类（KeyError / RuntimeError）
    CallStatus status;           // 它对应注册表的那一种状态
};
const std::vector<PythonRefusalDecl>& python_module_refusals();

// 模块名（`import mmdm` 里的那一个）。
const char* python_module_name();

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args);

std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime);

int print_python_info(std::ostream& out, std::ostream& err);

// ---- 嵌入解释器的一份生命周期 ----
//
// 控制台要一个**长活**的命名空间（REPL 语义：第一次执行定义的变量，第二次仍可见），
// 命令行的脚本入口要一次性的。两者共用同一份初始化（同一份 sys.path 口径），所以起停
// 只有这一份实现，而且是**引用计数**的：嵌套持有不许互相 Finalize。
class PythonHost {
public:
    PythonHost();
    ~PythonHost();
    PythonHost(const PythonHost&) = delete;
    PythonHost& operator=(const PythonHost&) = delete;

    bool ok() const { return problem_.empty(); }
    const std::string& problem() const { return problem_; }
    PyObject* main_module() const { return main_module_; }
    // 一份**空的**全局命名空间：它就是 REPL 语义的那份身份（执行器持有它，跨执行复用）。
    PyObject* fresh_globals() const;

private:
    std::string problem_;
    PyObject* main_module_ = nullptr;
};

// ---- mmdm.session：脚本看**那个会话**的那一面 ----
//
// 算子层与 Python 层都不许依赖 GUI 层（mmdm.exe 不链接 Qt），所以这里是**一个抽象**：
// 绑什么由那一侧给（gui/session_executor.cpp 给的是窗口持有的 AppSession），这一侧只转发。
// 绑一次执行的会话只有一个入口（set_session_binding）—— 窗口里的控制台、窗口探针那条
// 「跑代码」的 op、命令行上的脚本入口都经它，所以「一段 Python 看得见哪个会话」只有一个答案。

struct SessionCommandResult {
    bool refused = false;     // 拒绝 = 什么都没做（退出码问那唯一一份映射要）
    int exit_code = 0;        // 0 / 1 / 2
    std::string text;         // 接口文本（英文）：结论；拒绝时**逐字**就是拒绝那一句
    std::string state_json;   // 跑完之后**现读**的会话状态（一个 JSON 对象的文本）
};

class SessionBinding {
public:
    virtual ~SessionBinding() = default;
    virtual bool has_session() const = 0;
    // 眼前有没有一个**真**窗口（无头平台的空壳不算）：没有 ⇒ 要窗口的调用被具名拒绝。
    virtual bool has_window() const = 0;
    virtual std::string surface() const = 0;
    virtual std::string state_json() const = 0;
    virtual std::vector<std::string> command_log() const = 0;
    //   位置参数与关键字参数分开给：命令收哪几个参数是**声明**（session_command_decls），
    //   形状判定与实现在会话那一侧做，这一侧不猜。
    virtual SessionCommandResult run(const std::string& command,
                                     const std::vector<std::string>& positional,
                                     const std::vector<std::pair<std::string, std::string>>& named) = 0;
};

void set_session_binding(SessionBinding* binding);
void clear_session_binding();

// 缺会话 / 缺窗口那两句**具名**拒绝：它们问的是注册表那唯一的一份实现，所以同一件拒绝在
// 命令行、在控制台、在端口上是逐字相同的那一句。前端要报缺什么就问这两句，不要自己写。
std::string no_session_refusal(const std::string& what);
std::string no_window_refusal(const std::string& what);

// mmdm.session 上那些方法的**唯一**声明：Python 那一侧的名字、会话命令稳定名、每条命令收哪几个
// 参数（每个参数一句说明，闭集带合法取值）、文档句。方法表由这张表**生成**（PyInit_mmdm 里那一段），
// 所以「模块里真的有这些」与「声明说这些」不可能漂成两份。
//
//   参数那一层为什么要带说明与合法取值：mmdm --api-json 把这张表渲染成机器可读的那一块，算子那张
//   表每个参数是一个对象（名字 / 必填 / 收不收值 / 说明），而只报参数**名字**的那一张让消费者说不
//   出 component 的七个合法取值、也说不出 value 是什么格式。两张表现在**同一个形状**（见
//   src/cli/api_json.cpp 的 append_param_rows），闭集那一格带 values。
struct SessionParamDecl {
    const char* name;     // 参数名（关键字参数也按这个名字匹配：session_executor.cpp 按声明取）
    const char* help;     // 一句英文说明：这个参数要什么、什么格式
    const char* values;   // **闭集**的合法取值（逗号分隔，按顺序）；空 = 不是闭集
};

struct SessionCommandDecl {
    const char* name;      // mmdm.session.<这个>
    const char* command;   // 会话命令稳定名（与窗口 op / AppOutcome::command 同一族）
    std::vector<SessionParamDecl> params;   // 这一条收哪几个参数（按顺序）；空 = 不收参数
    const char* doc;       // 一句英文接口文本；收参数的那几条在句子里写出签名 <command>(<参数名>, ...)
};
const std::vector<SessionCommandDecl>& session_command_decls();

// ---- 执行器：窗口里的控制台、将来的控制端口、命令行上的脚本入口**共用这一个** ----

struct ScriptReport {
    bool ready = false;      // 解释器起来了
    std::string problem;     // 起不来的具名理由（拒绝 = 什么都没做）
    bool ran = false;        // 这一段代码真的跑了
    bool refused = false;    // 拒绝：什么都没做
    int exit_code = 0;       // 0 / 1 / 2（问那唯一一份映射要）
    //   这一段代码**印出来**的东西：print 的字节（外加这一次的裸表达式回显），按它们真的发生
    //   的先后。三格各管各的、一条规则没有分支 —— 拒绝句在 refusal 那一格、崩溃的 traceback 在
    //   traceback 那一格，谁都不往这一格塞第三样（消费点按「拒绝 → 文本 → traceback」依次取）。
    std::string text;
    std::string traceback;   // 代码自己抛了才有（Python 的 traceback）
    std::string refusal;     // 拒绝那一句，**逐字**与命令行打印的那一行相同
    std::size_t log_before = 0;
    std::size_t log_after = 0;
    std::vector<std::string> log;   // 这一次往会话命令日志里追加的那几行
    std::string state_json;         // 跑完之后**现读**的会话状态
};

// 一个**持久命名空间**：第一次执行定义的变量，第二次仍可见（REPL 语义）。
// 端口那一份每次新建（控制端口那一族），控制台这一份长活 —— 差别只是命名空间的生命周期，
// 执行器只有这一个实现：没有「控制台专用」与「命令行专用」的第二条路。
class ScriptInterpreter {
public:
    ScriptInterpreter();
    ~ScriptInterpreter();
    ScriptInterpreter(const ScriptInterpreter&) = delete;
    ScriptInterpreter& operator=(const ScriptInterpreter&) = delete;

    bool ready() const;
    const std::string& problem() const;
    // 在这一份命名空间里跑一段代码。会话由**这一次**的绑定给出（bind/clear 在 run 之内完成）。
    ScriptReport run(const std::string& code);
    long long executions() const { return executions_; }

private:
    //   解释器**懒启动**：窗口一建起来就把 CPython 拉起来是不该的（冒烟、截图、每一条探针
    //   都要建一次窗口，而绝大多数窗口里那个控制台一次都没被用过）。第一次 run() 才起。
    std::unique_ptr<PythonHost> host_;
    PyObject* globals_ = nullptr;
    long long executions_ = 0;
};

// ---- 打断**正在跑的那一段** Python（控制端口那条 kill 的另一端） ----
//
//   **任何线程**都可以调，而且它**不等 GIL**：走的是 CPython「模拟一次信号到达」的那一条路
//   （只置一次中断标志，下一次解释器走到字节码边界时以 KeyboardInterrupt 的形式，在**跑着那段
//   代码的那条线程**上抛出来）。等 GIL 的话，卡在一段**持有 GIL 的 C 调用**里的那一次会把端口
//   线程也一起卡住 —— 而那正是端口最需要还能答话的时候。
//
//   边界如实写在这里（帮助文本里也写着，因为它也是用户读到的东西）：中断落在**纯 Python 字节码
//   处**，所以阻塞在 C 调用里（例如一段长时间的 sleep）的那一段收不到它。这不是这条路没做好，
//   是它固有的形状 —— 换来的是活仍然在用户的会话里做，不需要进程隔离。
//
//   调用方只在**解释器里真的有一段 Python 在跑**的时候调它：解释器没起来 / 已经停了的时候置那个
//   标志，只会让它落在**下一条**执行上（一次没人按过的打断变成静默状态）。这条纪律的另一半住在
//   执行器那一侧 —— 每一次 run() 起步时先把这个标志清一次。
void interrupt_running_script();

}  // namespace mmdm
