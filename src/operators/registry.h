#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

using Params = std::map<std::string, std::string>;

enum class LogLevel { Info, Ok, Warn, Fail };

std::string log_line(LogLevel level, const std::string& text);

//   参数收的那一种值：**闭集**，名字只有这一份。
//
//   它是**声明**（帮助、机读出口与随包那两份文本报的都是它），也是**判据**（四条前端照它收或拒）。
//   命令行、控制端口与脚本出口交进来的都是**文本**（argv 的一段 / JSON 的一个元素 / 一个关键字
//   参数），这一层判那一段文本是不是这个类型；Python 面还收得到**原生值**（list / dict / 一个
//   对象），那些先问一句"它能不能代表这个类型" —— 给不出就是一次具名拒绝，**不许**把一个任意
//   对象 str() 进参数里（['a'] 会变成一根骨的名字，而读的人看不出来）。
//
//   保留字 None 是**全仓**"这一格没点名"的写法（可省略的那几根钉子就这么写），所以它不参与类型
//   判定：收下它，交给算子自己按它的意思处理 —— 那几处自己的具名拒绝一个字都不动。
enum class ParamType {
    Text,      // 一段文本：路径 / 名字 / 闭集取值 / 它自己的小语法
    Integer,   // 一个整数（可选符号 + 十进制数字）
    Number,    // 一个十进制数（整段就是一个数）
    Switch,    // 开关：on / off（也收 1/0、true/false、yes/no）
    Integers,  // 逗号分隔的整数（"0,0"）
    Numbers,   // 逗号分隔的数（"0,-98,0"）
};

//   一个类型一个名字：帮助与机读出口报的是**同一串**（出口那一格是 "type": "integer"），而且
//   每个名字都是**一个词** —— 帮助那张表是按空格读的，带空格的名字在那里读不回来。
const char* param_type_name(ParamType type);

//   一种**原生值**的种类。只有 Python 面有这一维（别的前端手里本来只有文本），而"哪一个原生值
//   能代表哪一个类型"是**声明的一部分**、不是某个前端的口味，所以这张表住在这里。
enum class NativeValueKind { Text, ReservedNone, WholeNumber, Number, Switch, NumberList, Other };

//   这个值能不能代表这个类型：空串 = 可以（前端照这个类型的写法把它写成规范文本）；非空 = **一行**
//   具名理由。what 是那个值自己的类名（"a list" / "a dict" / "an object of type Foo"）—— 它是
//   前端才看得见的东西，所以由前端交进来，只进那句理由。
std::string param_native_problem(const std::string& operator_name, const std::string& param_name,
                                 ParamType type, NativeValueKind kind, const std::string& what);

//   一段文本是不是这个类型：空串 = 是；非空 = **一行**具名理由。四条前端读的是**同一句**：
//   命令行与控制端口手里本来就是文本，Python 面把原生值写成规范文本之后走的也是这里。
std::string param_text_problem(const std::string& operator_name, const std::string& param_name,
                               ParamType type, const std::string& value);

//   "哪几条路"是一份位集，**只有这一处**定义：会话声明表那一家族的参数适用域、算子自己参数表的
//   适用域、以及框架那句"这个参数不在这一条路上"的拒绝，读的都是这三位 —— 一个位两个名字就是
//   第二份会漂的事实。
using Ways = unsigned;
constexpr Ways kWayExecute = 1u << 0;              // 无头那一跑（execute）
constexpr Ways kWayInvoke = 1u << 1;               // 会话那一跑（invoke）
constexpr Ways kAsAPinOnTheSessionWay = 1u << 2;   // 只是在会话那条路上是一根**钉子**（蕴含 kWayInvoke）
//   「这一格没写」的具名哨兵：它必须与"两条路都适用"（= kWayExecute | kWayInvoke）分得开 ——
//   一个忘了写适用域的算子因此不是一个恰好全对的算子。解读它的**只有安装期**（src/registration）：
//   没有交互路的算子被填成它自己那几条路，有交互路的算子则必须每一条参数都写出来，否则进问题清单。
constexpr Ways kWaysNotWritten = 0;

struct OperatorParam {
    //   六个位置都**必须**写：一个参数忘了写它收的是哪一类值，编译就过不去 ——
    //   "每条参数的声明里都读得到类型"这件事由编译器看着，不由人记着（构造函数不是聚合，
    //   少写一格就是编译错误，而不是悄悄空一格）。
    //
    //   第七格（适用域）与第八格（可重复）**带缺省值、放在最后**：全仓现存的声明一行都不用改。
    //   适用域那两个缺省值里，kWaysNotWritten 是"这一格没写"，不是"两条路都适用"（见上面那一段）；
    //   "这条参数能给几次"是声明自己的事实 —— 命令行前端不再手抄一张"哪些名字可重复"的名单
    //   （见 src/cli/main.cpp 的 parse_params）。两格都不进 --api-json（给参数表加一格 = 动那份公开的
    //   版本号，那是另一件事），所以"它可重复"写在**这个参数自己的帮助句**里。
    OperatorParam(std::string param_name, bool param_required, bool param_takes_value,
                  std::string param_help, std::string param_values, ParamType param_type,
                  Ways param_ways = kWaysNotWritten, bool param_repeatable = false)
        : name(std::move(param_name)),
          required(param_required),
          takes_value(param_takes_value),
          help(std::move(param_help)),
          values(std::move(param_values)),
          type(param_type),
          ways(param_ways),
          repeatable(param_repeatable) {}

    std::string name;         // 不含 "--"
    bool required = false;
    bool takes_value = true;  // false = 开关型参数
    std::string help;
    //   **闭集**的合法取值（逗号分隔，按顺序）；空 = 这个参数不是闭集。它是**声明**：帮助、
    //   机读出口与那份文档报的都是这一串，取值本身来自各自唯一那一份符号（这里不抄一份名字）。
    std::string values;
    //   这个参数收的那一种值（见上）：**每一条**声明都写着它，没有"没写就是文本"那一格。
    ParamType type;
    //   这一条参数**在哪几条路上**会被履行（按位或，见上面那三位）。空 = 这一格没写（不是"哪儿都不
    //   适用"）：安装期把"没写"从"两条路都适用"里分出来 —— 没有交互路的算子被填成它自己那几条路，
    //   有交互路的算子则必须写出来。给**读者**的那一句仍写在这个参数自己的 help 里。
    Ways ways = kWaysNotWritten;
    //   这一条参数**可重复**：一条命令行按顺序给多次，那几次按给的顺序累积成一份（命令行前端把
    //   多值用换行连起来放进 Params 的同一格 —— Params 仍是 map<string,string>，算子自己按换行拆）。
    //   不可重复的名字给了两次照旧是"duplicate parameter"（那句话一字不改）。
    bool repeatable = false;
};

// 算子**自己报出**它写了什么。前端不许"输出目录里现成的那个文件就算结果"：并发或上次残留时
// 那样猜会安装到别人的中间态。path 按算子写出去的原样报，不做规范化。
struct OperatorOutput {
    std::string role;   // "baked_vmd" / "manifest"：同一个运行里同一个路径只报一次
    std::string path;
    long long bytes = 0;
    std::string sha256;
};

struct OperatorResult {
    bool ok = true;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    //   算子**自己报**它有没有真的改到编辑数据。"跑了"与"改了"是两件事：把同一个值再写一遍照样跑完，
    //   但一个字节都没变 —— 而这件事的答案在算子手里（它本来就判过：只有真的改了才记进撤销栈）。
    //   宿主据此回答"数据变了没有"，不再靠前后各算一遍内容摘要（摘要只在有人点名要它时才算）。
    bool changed_edit_data = false;
    //   答案的**数据那一半**：在边界上就是**一份 JSON 文本**（一份对象）。空 = 这一份答案不带它。
    //   它与 log 平行：log 是人读的，这一格是给脚本下标的（前端把它解析成对象交出去）。
    //   交不交出去由算子自己的声明说了算（见下面 Operator::answer_carries_data）——
    //   声明为假时前端一格都不许带，哪怕这里被填了。
    std::string data_json;
    //   这一跑是**拒绝**（什么都没做）：判定那一格必为 false，退出码是 2 而不是 1。
    //   「跑了但判定否」与「拒绝」都让 ok 为 false，而它们是两档 —— 所以这一格必须由**实现**说出来
    //   （它本来就知道自己一个字节都没动），前端不再从措辞里去猜。
    bool refused = false;
    //   拒绝的那一句具名理由，**逐字**就是实现交回来的那一句（空 = 这一跑不是拒绝）。它与 log
    //   第一行同源：人读的那一行是 log_line(Fail, refusal)。
    std::string refusal;

    //   把一次拒绝写进这份答案：**唯一**的写法（结论那三格与人读的那一行一起填）——
    //   于是"一次拒绝的答案长什么样"只有一处，前端不会各拼一份。
    //   它**不**碰答案里别的格子：拒绝那一次照样可以带那一份数据（它说的是"会话现在长这样"，
    //   一个字节都没动）。
    void refuse(const std::string& why);
};

struct InteractionContext;
struct BoneSelection;

// 可见 / 内部：内部入口照样注册、照样可被调用（判据要能调它们），只是不占用户的注意力。
enum class OperatorVisibility { Visible, Internal };

// 「用哪条执行路径」是一次调用的**参数**，默认 execute（execute 不需要交互上下文）。
enum class Way { Execute, Invoke };

// 退出码只有这一份定义，换前端不许换码：
//   0 跑完且判过 / 1 跑了但判定否（脚本自己崩也是这一档）/ 2 拒绝（什么都没做）/
//   3 这个前端没有这条入口。
enum ExitCode : int {
    kExitJudgedYes = 0,
    kExitJudgedNo = 1,
    kExitRefused = 2,   // 全仓「拒绝 = 2」只出现在这一行 
    kExitNoEntry = 3,
};

// 交互上下文里缺什么：一个会话蕴含一个窗口（窗口持有会话）。
enum ContextRequirement : unsigned {
    kNeedsWindow = 1u << 0,
    kNeedsSession = 1u << 1,
    kNeedsIkConstraintGraph = 1u << 2,
};

struct Operator {
    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

    // 算子自己声明的三件事，前端不再各猜一遍：可不可见、这次调用改不改编辑数据
    // （宿主据此决定要不要留一条撤销）、以及在这个上下文里能不能跑。
    OperatorVisibility visibility = OperatorVisibility::Visible;
    bool writes_edit_data = false;
    //   这条算子的答案**带不带数据那一半**（OperatorResult::data_json）。声明住在这里、不住在
    //   前端：前端各列一张"哪些算子带数据"的名单，那就有两张会漂的名单；而这件事的**唯一**出处
    //   就是算子自己这一格 —— Python 出口与端口照它决定交不交那一格，机器可读的出口
    //   （--api-json）报的也是它。默认 false：没声明的算子那一格一格都没有，行为逐字节不变。
    bool answer_carries_data = false;
    // poll：空串 = 能跑；非空 = **一行**具名理由（点名缺什么），且**不执行**
    // （拒绝 = 什么都没做）。它只在 invoke 路径上被问：execute 本来就不需要交互上下文。
    std::function<std::string(const Params&, const InteractionContext*)> poll;
    // 「我需要交互上下文的哪几样」那几**位**（ContextRequirement 的按位或）。机器可读的出口
    //（--api-json）要报的就是它，而 poll 是个闭包、读不出它 ⇒ 这里存一份。**唯一的写法是
    // declare_context()**：它同时填这两个字段，于是「poll 问的」与「出口报的」不可能漂成两份。
    unsigned context_requirements = 0;

    // 声明写在每个算子自己的工厂里（make_*_operator()）——"我接受哪些 flag"是**算子的事实**，
    // 不是命令行前端的事实。表本身只有一份：src/core/flag_scope.{h,cpp}（mmdm_core，所有人的依赖）。
    // ok=false + 一行 [FAIL]，**不进入那一跑**（拒绝 = 什么都没做）。
    //
    // **按路**问：第二个参数是这一跑的路径。两族规则在这里合流，而它们要的答案不一样：
    //   * "这几个 flag 放在一起没有效果，绿色码会被读成一次从来没发生的事"——**值的组合**那一族
    //     （motion_set_key 的"translation 与 rotation 一个都没给"）：两条路上都成立，与路径无关。
    //   * "这一跑是**无头那一跑**（把一个文件过一遍），这几个 flag 在那条路上才谈得上效果"那一族
    //     （dump_bones 的 --substeps 无 --profile）：交互那条路上这些参数根本没有位置（它们写着
    //     "只有无头那条"），那一档由**参数的适用域**那一问答（见下面"顺序"第 3 条），所以这条规则
    //     在那条路上答"没问题"。
    //   ⇒ 问的那一处（gate）两条路都问，规则自己按路径决定答不答。
    std::function<std::string(const Params&, Way)> flag_scope_error;

    std::function<OperatorResult(const Params&)> execute;
    std::function<OperatorResult(const Params&, InteractionContext&)> invoke;
};

class Registry {
public:
    static Registry& instance();

    // 重名返回 false 且保留先注册者（名称是兼容性承诺，静默覆盖太危险）。
    bool add(const Operator& op);
    const Operator* find(const std::string& name) const;
    std::vector<std::string> names() const;  // 已排序

private:
    std::map<std::string, Operator> ops_;
};

bool add_operator(const Operator& op);

std::string validate_params(const Operator& op, const Params& params);

// 顺序（**不许换**）：
//   1. validate_params        —— 名字 / 必填 / 值的形状          -> 非空即 InvalidParams
//   2. op.flag_scope_error    —— 算子在注册时的声明（空串 = 没问题）-> 非空即 FlagScopeRefused
//   3. 参数的适用域            —— 这一跑不履行的那个参数给了值     -> 非空即 InvalidParams
//   4. op.execute             —— 只有前几步都过了才跑
//   2 排在 3 前面的理由：算子自己那一句更具体（它说的是这一条参数在它这儿是什么），框架这一句只说得清
//   "它属于另一条路"—— 两句都成立时先说的应当是信息多的那一句。
// UnknownOperator 也填（那段文本以前在两条前端各拼一份，于是"两边一样"只是看起来一样）。
enum class RunStatus {
    Ok,                // execute 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字            -> 拒绝，rc=2
    InvalidParams,     // 参数表校验没过 -> 拒绝，rc=2
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合 -> 拒绝，rc=2
    NoExecute,         // 这个算子没有无头 execute()（只预留给交互上下文）-> rc=3，不是"拒绝参数"
};
// **「拒绝」= rc=2 只有一份定义**：上面那三种状态（跑之前就定了）、交互路上那一种（poll 说不能跑），
// 再加**答案那一格**（跑过了，但这一跑什么都没做：out.refused）。换算成退出码只有 exit_code_for()
// 这一处。CLI 的 rc 与 Python 拒绝类上的 exit_code 都问它 —— 否则"参数写错了"与"脚本自己崩了"就混成一类。

RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem = nullptr);

// 为什么是**另一个 enum** 而不是往 RunStatus 里加一个值：RunStatus 的五个值被 CLI 的 switch 逐个处理
// （src/cli/main.cpp:139-155，**没有 default**），加第六个值会静默落进「execute 跑过了」那一格
// 于是「同一个参数组合在 GUI / Python / CLI 上得到同一段点名文本」这条纪律在交互入口上同样成立。
// 它也**没有** ContextRefused 那一格：poll 的拒绝在这里折叠成 ok=false（这一档调用方读的是 ok），
// 要按退出码语义判的那一档走 call_operator() + exit_code_for()。
enum class InvokeStatus {
    Ok,                // invoke 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字
    InvalidParams,     // 参数表校验没过
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合
    NoInvoke,          // 这个算子没有交互入口（只 execute）—— 与 NoExecute 对称
};

InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem = nullptr);

// ---- 前端唯一的一套 API：一个算子被问「在这儿能跑吗」，执行路径是这次调用的参数 ----

// 算子声明它需要交互上下文的哪几样；三句具名理由（缺窗口 / 缺会话 / 缺约束图）只有这一处实现，
// 所以任何前端都不会再自己写一份。context == nullptr 是**一个答复**（这个前端没有窗口），
// 不是没填的字段。
std::function<std::string(const Params&, const InteractionContext*)> needs_context(unsigned requirements,
                                                                               const std::string& operator_name);

// 缺窗口 / 缺会话 / 缺约束图这三句具名理由的**唯一**实现（就在上面那个文件里）。
// 算子的 poll 问它，窗口里的 Python 控制台与将来的控制端口也问它 —— 于是「同一件拒绝」
// 在每个前端都是**逐字相同**的那一句，而不是每个前端各写一遍（前端一写就会漂）。
std::string missing_context_reason(unsigned requirement, const std::string& operator_name);

//   没有界面层那一句的**唯一**实现（与上面那三句同一处）。它说的是**前端**的事实，不是某一次调用
//   缺了什么：这一版在编译期把界面层拼进链它的那个前端，而问话的这一个没链 —— 于是那一层自己的东西
//   （它的 Python 出口、它交进来的那几样读数）这里**根本不在**，不是"在，但这一次拒绝了"。
//   界面层那个 Python 出口、会话库里几处"界面层交进来的读数"的回落、以及声明里写着"要宿主能力"的
//   那几行，读的都是这一句；前端各写一份就是会漂的第二份措辞。
//   what = 谁在拒绝（那个模块名 / 那条动作 / 那份读数）。
std::string missing_interface_layer_reason(const std::string& what);

//   「它交出来的那段文本不是一份 JSON 对象」那一句具名理由的**唯一**实现（与上面那三句同一处）：
//   两个出口都问它 —— Python 出口把算子的答案解析成对象时、控制端口把那串文本嵌进信封之前。
//   于是同一件拒绝在两个出口逐字相同；前端各写一份就是第二份会漂的措辞。
//   what = 调用方给的名字或标签（Python 出口给算子的名字，端口给"哪条请求的哪个算子"）。
std::string not_one_json_object_refusal(const std::string& what);

// declare_context：声明「我需要交互上下文的哪几样」——**同时**记下那几位与 poll。
// 工厂里的唯一写法；返回 op.poll，好让工厂把它写在一行上（返回值与 op.poll 是同一个函数对象）。
std::function<std::string(const Params&, const InteractionContext*)> declare_context(Operator& op,
                                                                                  unsigned requirements);

// 「在这个上下文里能跑吗」：空串 = 能跑；非空 = 一行具名理由（点名缺什么）。只问，不执行。
std::string poll_operator(const std::string& name, const Params& params,
                          Way way = Way::Execute,
                          const InteractionContext* context = nullptr);

enum class CallStatus {
    Ran,               // 跑过了；判得怎么样在 out.ok 里，是不是一次拒绝在 out.refused 里
    UnknownOperator,   // 注册表里没有这个名字               -> 拒绝
    InvalidParams,     // 参数表校验没过                     -> 拒绝
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合        -> 拒绝
    ContextRefused,    // 算子自己的 poll 说这个上下文里不能跑 -> 拒绝
    NoExecute,         // 这个算子没有无头 execute()         -> 这个前端没有这条入口
    NoInvoke,          // 这个算子没有交互入口（只 execute）  -> 这个前端没有这条入口
};

// RunStatus / InvokeStatus 与 CallStatus 说的是**同一件事的三种问法**（只是执行路径那一位不同）。
// 翻译只有这两行：也就是说，CLI 手里读哪一种状态都不影响「状态 -> 退出码只有一份」这件事。
CallStatus call_status_for(RunStatus status);
CallStatus call_status_for(InvokeStatus status);

// 退出码那四行的三个读法（前端手里只有「判过 / 判否 / 拒绝」这类结论时用它们）。
// 它们与 exit_code_for() 一起构成**全仓唯一的一份映射**：想报一个码就问它们，
//   自己写一个 2 等于把「拒绝」又定义了一次。
int exit_code_judged(bool judged_ok);
int exit_code_refused();
int exit_code_no_entry();

// 一次调用 -> 退出码：**唯一**回答"这一跑该报几"的读法。状态说这次调用停在哪一处，答案说这一跑
// 判得怎么样、以及它是不是一次**拒绝**（什么都没做）—— 两样合起来才是那个码（由上面那三个拼出来，
// 所以它也是同一份定义，不是第二份）。
// 为什么答案也必须参与：判定否与拒绝都让 out.ok 为 false，而它们是 1 与 2 两档；只递一个 ok 进去
// 就等于把那一格丢了（那正是这一格加进来之前的行为）。
int exit_code_for(CallStatus status, const OperatorResult& answer);

// ---- 机器可读的那一份（--api-json 报的就是这几句；人读的接口文本也只在这里写一次） ----

const char* call_status_name(CallStatus status);
const std::vector<CallStatus>& call_status_values();

struct ExitCodeDecl {
    int code;
    std::string outcomes;   // 落到这一码的那些状态名（" | " 分隔）
    std::string meaning;    // 这一码的一句人话（英文接口文本）
};
const std::vector<ExitCodeDecl>& exit_code_decls();

// 「哪几种**结局**是拒绝」不是手列的：它**问** exit_code_for()（前提仍是那一份映射）。
// 一个结局 = 状态那一维 + 答案那一维（只有 Ran 读答案），所以这一列里既有一个状态名，
// 也有 "Ran (refused)" 这种写法 —— 它与退出码表那一列的写法是同一份。
struct RefusalDecl {
    std::string outcome;
    int exit_code;
};
const std::vector<RefusalDecl>& refusal_decls();

// 一次调用 = 名字 + 参数 + 哪条执行路径（默认 execute）+ 借来的交互上下文。
// context 指向**这次调用**借的那份（可以是一份改过一个字段的副本）；空 = 这个前端没有窗口。
CallStatus call_operator(const std::string& name, const Params& params, OperatorResult& out,
                         Way way = Way::Execute,
                         InteractionContext* context = nullptr,
                         std::string* problem = nullptr);

// 以宿主那份上下文为底复制一份、改一个字段，交给这一次调用。宿主那份不受影响
// （它是借出去的只读视图，不许被调用方就地改写）。只有「哪一帧」「哪一组选择」两样是
// 调用方有权改的 —— 缺会话 / 缺窗口 / 缺约束图一律是具名拒绝，不许用覆盖绕过去。
InteractionContext context_copy_at_frame(const InteractionContext& base, std::int32_t frame);
InteractionContext context_copy_with_selection(const InteractionContext& base, const BoneSelection& selection);

}  // namespace mmdm
