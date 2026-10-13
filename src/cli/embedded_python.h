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
//   会话上那一族名字的**唯一**声明表住在算子层：旧面这个命名空间与机读出口那一块都渲染自它
//   （不是第二份声明），而"哪一条动作要什么上下文"那一列就是算子自己的声明。
#include "operators/session_family.h"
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

// ---- 界面层那一层的出口（`mmdm_gui`）：**登记制** ----
//
//   两层各自的出口是**两个模块**：算子层那些入口住在上面的 `mmdm` 里，界面层那些入口住在
//   `mmdm_gui` 里。没有窗口的前端里后者**不存在** —— 它不是"名字不存在"，是一条具名的话
//   （说清这个前端没有窗口那一层），而机读出口里那一块**整个缺席**（缺席就是"没有"，不是空表）。
//
//   名字只有这一处：没有那一层的那个前端照样要说得出来它叫什么。界面层登记的是**它的实现**
//   （初始化函数与那两张表），命令行那个程序里没有任何人登记，于是它没有那一层。
typedef PyObject* (*PythonModuleInit)(void);

const char* ui_python_module_name();
void register_ui_python_module(PythonModuleInit init,
                               const std::vector<PythonEntryDecl>& entries,
                               const std::vector<PythonRefusalDecl>& refusals);
bool ui_python_module_present();
// 解释器起停读的那一格：初始化函数（没有那一层时给的是**具名拒绝**那一个，import 当场失败）。
PythonModuleInit ui_python_module_init();
// 那两张声明表（机读出口那一块渲染的就是它们）。**没有那一层时是空表**：读的人先问 present()——
// "这个前端没有这一层"不许被报成"有这一层，里面什么都没有"。
const std::vector<PythonEntryDecl>& ui_python_module_entries();
const std::vector<PythonRefusalDecl>& ui_python_module_refusals();
// 一个出口能给的拒绝**不是每个出口一套名字**：算子层那四个类就是全部。按状态取那一行（名字与基类）
// 的读者问这里，于是"那些名字全仓只写了一次"仍然成立。那一行**不在**表里时给的是一行空名字（不是
// 一个猜出来的名字）：读的人按"名字为空"当场判得出来，"两个出口给了两个拒绝族"那件事瞒不住。
const PythonRefusalDecl& python_module_refusal(CallStatus status);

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

//   「问一句 / 要一个路径」的答复：界面层那一层给脚本的那条能力。**答案由驱动方喂**（今天那条
//   答案队列），这一侧只把答复原样交出去 —— 它自己不去点对话框、也不猜一个默认答案。
//   没有答案就是一次**具名拒绝**（拒绝 = 什么都没做）。
struct UiAskAnswer {
    bool refused = false;
    std::string answer;            // 答复：选中的那一个答案 / 一条路径
    std::string refusal;           // refused 时：那一句具名拒绝（与命令行上说的逐字相同）
    std::vector<std::string> report;   // 要原样打出来的那几行（谁在问、答案从哪来、取了第几个）
};

class SessionBinding {
public:
    virtual ~SessionBinding() = default;
    virtual bool has_session() const = 0;
    // 眼前有没有一个**真**窗口（无头平台的空壳不算）：没有 ⇒ 要窗口的调用被具名拒绝。
    virtual bool has_window() const = 0;
    virtual std::string surface() const = 0;
    virtual std::string state_json() const = 0;
    //   会话自己那本账（只追加）：旧面那条 log() 读它，控制端口 run 答案里那一段切片也读它
    //   —— 切片 = 这一次执行**新增**的那几行（前后各读一次，取差）。
    virtual std::vector<std::string> session_account() const = 0;
    //   位置参数与关键字参数分开给：命令收哪几个参数是**声明**（算子层那张表，session_rows()），
    //   形状判定与实现在会话那一侧做，这一侧不猜。
    virtual SessionCommandResult run(const std::string& command,
                                     const std::vector<std::string>& positional,
                                     const std::vector<std::pair<std::string, std::string>>& named) = 0;

    //   这一次算子调用借的那份交互上下文：**只有一处**说它带哪几格（gui/session_borrow.cpp 那条
    //   借条），而控制端口的 invoke 路借的是同一个地方 —— 于是"一个算子在这个前端看到什么"在两条
    //   路上是同一个答复。没有会话的那一侧（命令行那个程序）没有绑定 ⇒ 算子的 poll 照旧具名拒绝。
    virtual void borrow_interaction_context(const std::string& operator_name,
                                           InteractionContext* context) = 0;

    //   界面层那一层给脚本的能力：问一句（答案必须是 options 里的一个，别的答案点名拒绝而不是
    //   退回默认值）。这一条与下面那条要的东西是**同一个答案来源**。
    virtual UiAskAnswer ask_choice(const std::string& question,
                                   const std::vector<std::string>& options) = 0;
    //   界面层那一层给脚本的能力：要一个路径（kind 是那一份对话框名字表里的一个）。
    virtual UiAskAnswer ask_path(const std::string& kind) = 0;
};

void set_session_binding(SessionBinding* binding);
void clear_session_binding();

//   这一次执行绑的那个前端（没有绑定 = 这个前端一个也没绑上）。界面层那个出口问的是它 ——
//   "这一次执行看得见哪个前端"仍然只有 set_session_binding 那**一个**入口，这里只是读它。
SessionBinding* bound_session_binding();

// 缺会话 / 缺窗口那两句**具名**拒绝：它们问的是注册表那唯一的一份实现，所以同一件拒绝在
// 命令行、在控制台、在端口上是逐字相同的那一句。前端要报缺什么就问这两句，不要自己写。
std::string no_session_refusal(const std::string& what);
std::string no_window_refusal(const std::string& what);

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
    std::size_t account_before = 0;
    std::size_t account_after = 0;
    //   这一次往**会话账**里追加的那几行（前后两个计数也在：读的人不必再数一遍）。
    std::vector<std::string> account_lines;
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
//   边界如实写在这里：中断落在**纯 Python 字节码
//   处**，所以阻塞在 C 调用里（例如一段长时间的 sleep）的那一段收不到它。这不是这条路没做好，
//   是它固有的形状 —— 换来的是活仍然在用户的会话里做，不需要进程隔离。
//
//   调用方只在**解释器里真的有一段 Python 在跑**的时候调它：解释器没起来 / 已经停了的时候置那个
//   标志，只会让它落在**下一条**执行上（一次没人按过的打断变成静默状态）。这条纪律的另一半住在
//   执行器那一侧 —— 每一次 run() 起步时先把这个标志清一次。
void interrupt_running_script();

}  // namespace mmdm
