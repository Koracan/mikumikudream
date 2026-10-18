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

// ---- 一次执行够到的那份会话：脚本里跑一条算子时借到的东西 ----
//
// 算子层与 Python 层都不许依赖 GUI 层（mmdm.exe 不链接 Qt），所以这里是**一个抽象**：绑什么由
// 那一侧给（控制端口那条路绑的是**宿主**给出的那一份，见 control/host_session_access.h；窗口控制台
// 那条路绑的是它自己那一份，见 gui/session_executor.cpp），这一侧只转发两件事 —— 一次算子调用借的
// 交互上下文，与脚本执行前后读的那本会话账。绑一次执行的那份访问只有一个入口
// （set_session_access）—— 窗口里的控制台、窗口探针那条「跑代码」的 op、命令行上的脚本入口都经
// 它，所以「一段 Python 看得见哪个会话」只有一个答案。

//   「问一句 / 要一个路径」的答复：界面层那一层给脚本的那条能力。**答案由驱动方喂**（今天那条
//   答案队列），这一侧只把答复原样交出去 —— 它自己不去点对话框、也不猜一个默认答案。
//   没有答案就是一次**具名拒绝**（拒绝 = 什么都没做）。
struct UiAskAnswer {
    bool refused = false;
    std::string answer;            // 答复：选中的那一个答案 / 一条路径
    std::string refusal;           // refused 时：那一句具名拒绝（与命令行上说的逐字相同）
    std::vector<std::string> report;   // 要原样打出来的那几行（谁在问、答案从哪来、取了第几个）
};
class SessionAccess {
public:
    virtual ~SessionAccess() = default;
    //   会话自己那本账（只追加）：控制端口 run 答案里那一段切片读它 —— 切片 = 这一次执行**新增**
    //   的那几行（前后各读一次，取差）。
    virtual std::vector<std::string> session_account() const = 0;

    //   这一段脚本刚刚跑过的那条算子**点名要了外观**吗：调用方按算子名问，而"哪几条点名要外观"
    //   只有一个出处（gui/session_executor.cpp 的 names_the_appearance）。脚本那条路用它把"这一段
    //   脚本点了名"交给前端 —— 端口那条收尾据此把窗口推给会话；端口自己那条 run_operator 不问它
    //   （那条路径默认什么都不算）。
    virtual void the_script_named(const std::string& operator_name) = 0;

    //   这一次算子调用借的那份交互上下文：**只有一处**说它带哪几格（session/session_borrow.cpp 那条
    //   借条），而控制端口的 invoke 路借的是同一个地方 —— 于是"一个算子在这个前端看到什么"在两条
    //   路上是同一个答复。没有会话的那一侧（命令行那个程序）没有绑定 ⇒ 算子的上下文规则照旧具名拒绝。
    virtual void borrow_interaction_context(const std::string& operator_name,
                                           InteractionContext* context) = 0;

    //   在这个前端上跑一条 invoke 算子：借上下文（上面那一处）→ 那一处 run_the_operator_here（下面）。
    //   **四个前端都经这一处**（控制台 / 窗口探针 / 脚本出口 / 控制端口），所以"跑一条算子"只有
    //   一条路。带界面的那一份在自己的实现里再问窗口自己的两件杂务（跑之前交像素 / 跑完问那一拍），
    //   没有窗口的那一台上就是这一份默认的答复。
    virtual mmdm::CallStatus run_the_operator(const std::string& operator_name,
                                              const mmdm::Params& params,
                                              mmdm::OperatorResult& out, std::string* problem);

    //   界面层那一层给脚本的能力：问一句（答案必须是 options 里的一个，别的答案点名拒绝而不是
    //   退回默认值）。这一条与下面那条要的东西是**同一个答案来源**。
    virtual UiAskAnswer ask_choice(const std::string& question,
                                   const std::vector<std::string>& options) = 0;
    //   界面层那一层给脚本的能力：要一个路径（kind 是那一份对话框名字表里的一个）。
    virtual UiAskAnswer ask_path(const std::string& kind) = 0;
};

//   一次 invoke 算子的**唯一**那条路：这个前端那一份上下文（access 为空 = 一份空上下文，那是
//   "这个前端没有窗口"这个答复）+ 那一处 call_operator。带界面的那一份在它两侧各问一次窗口自己的
//   杂务（见 gui/session_executor.cpp）；这里不管杂务，只管"借到的那份上下文里跑"。
mmdm::CallStatus run_the_operator_here(SessionAccess* access, const std::string& operator_name,
                                       const mmdm::Params& params, mmdm::OperatorResult& out,
                                       std::string* problem);

void set_session_access(SessionAccess* access);
void clear_session_access();

//   这一次执行绑的那个前端（没有绑定 = 这个前端一个也没绑上）。界面层那个出口问的是它 ——
//   "这一次执行看得见哪个前端"仍然只有 set_session_access 那**一个**入口，这里只是读它。
SessionAccess* bound_session_access();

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
};

//   一次执行在**前端记录**里留下的那一行（那条记录本身住在会话上，写它的是 AppSession::note_console）。
//   为什么它住在这里：挑那一段只有**一处** —— 拒绝句 / 印出来的东西（崩了就把 traceback 追在后面）/
//   (no output)，而"判过吗"读的也是那唯一一份状态到退出码的映射。窗口里那条控制台那一笔执行账与
//   控制端口那条收尾（**两台宿主**走的是同一段代码）读的都是它，于是同一段执行在哪里记下的都是同一行。
struct ScriptRecordLine {
    std::string code;      // 折成一行的代码（note_console 那一格）
    std::string verdict;   // 折成一行的结论
    bool judged_yes = false;
};
ScriptRecordLine script_record_line(const std::string& code, const ScriptReport& report);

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
