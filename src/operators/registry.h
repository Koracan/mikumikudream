// 算子注册表（票 01 拥有）。CLI 与将来的 GUI 调用的是同一批算子。
//
// 每个算子有稳定名称（plan §5 的兼容性承诺）、参数表和两个入口：
//   execute —— 纯参数，无头 CLI 只走这条
//   invoke  —— 需要交互上下文（GUI 会话），本票只预留槽位，见 ADR-0007
#pragma once

#include <functional>
#include <map>
#include <string>
#include <vector>

namespace mmdm {

// 参数一律以字符串形式传入（命令行就是字符串）；算子自己解析与校验。
using Params = std::map<std::string, std::string>;

// 统一日志前缀，供 CLI 缝断言（plan §5）。一律用 ASCII，避免控制台编码问题。
enum class LogLevel { Info, Ok, Warn, Fail };

// -> "[OK] text" / "[FAIL] text" / ...
std::string log_line(LogLevel level, const std::string& text);

struct OperatorParam {
    std::string name;         // 不含 "--"
    bool required = false;
    bool takes_value = true;  // false = 开关型参数
    std::string help;
};

// 运行期结果。ok=false 让 CLI 以非零码退出；log 建议每行一条（已带前缀）。
struct OperatorResult {
    bool ok = true;
    std::vector<std::string> log;
};

// 预留：GUI/交互会话上下文（ADR-0007）。本票不定义、不使用。
struct InteractionContext;

struct Operator {
    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

    // 票 06：算子**声明自己接受哪些 flag**。签名是一个纯函数（没有副作用、不看全局状态）：
    //   空串  = 这个参数组合没问题（没有会被静默忽略的 flag）；
    //   非空  = 一行点名信息（哪些 flag 在这个组合下没有效果 + 它们需要什么才能生效）。
    // 声明写在每个算子自己的工厂里（make_*_operator()）——"我接受哪些 flag"是**算子的事实**，
    // 不是命令行前端的事实。表本身只有一份：src/core/flag_scope.{h,cpp}（mmdm_core，所有人的依赖）。
    //
    // 声明为空（默认）等价于"这个算子没有适用域约束"。非空的声明由 run_operator() 在 execute 之前拦下：
    // ok=false + 一行 [FAIL]，**不进入 execute**（拒绝 = 什么都没做）。
    std::function<std::string(const Params&)> flag_scope_error;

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

// 静态初始化期注册用；返回值只用于让 const 变量有初值。
bool add_operator(const Operator& op);

// 按参数表校验：未声明的 key、缺必需参数都算错误。返回空串 = 通过。
std::string validate_params(const Operator& op, const Params& params);

// ---- 票 06：运行一个算子的**唯一入口**；票 27：拒绝的**码**与**文本**也只有这一份 ----
//
// 三个前端（CLI / Python / 将来的 GUI，ADR-0007）都走这里，于是"这个算子不接受这个 flag"
// 与"参数表校验没过 / 没有这个算子"在每条路上的判定与文本都是同一个 —— 不再有"CLI 拦得住、
// Python 静默放行"的洞（票 06），也不再有两边各拼一份点名文本、各给一个退出码的洞（票 27）。
//
// 顺序（**不许换**）：
//   1. validate_params        —— 未声明的 key / 缺必填 -> InvalidParams
//   2. op.flag_scope_error    —— 算子在注册时的声明（空串 = 没问题）-> 非空即 FlagScopeRefused
//   3. op.execute             —— 只有前两步都过了才跑
//
// out 是给前端的**共享结果**：拒绝时 out.ok=false 且 out.log 恰好一行 log_line(Fail, 点名信息)
// （不碰 stdout/stderr，也不构造半个产物 —— 拒绝 = 什么都没做）。
//
// problem（可以为 nullptr）：拒绝时的**裸文本**（不含 "[FAIL] " 前缀）—— 三种拒绝都填，
// UnknownOperator 也填（票 27：那段文本以前在两条前端各拼一份，于是"两边一样"只是看起来一样）。
// 前端只翻译它：CLI 写 stderr + rc=2；Python 抛带 exit_code 的拒绝类（见 cli/embedded_python.cpp）。
enum class RunStatus {
    Ok,                // execute 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字            -> 拒绝，rc=2
    InvalidParams,     // 参数表校验没过                  -> 拒绝，rc=2（票 27）
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合    -> 拒绝，rc=2（票 06）
    NoExecute,         // 这个算子没有无头 execute()（只预留给交互上下文）-> rc=3，不是"拒绝参数"
};
//
// 票 27：**「拒绝」= rc=2 只有一份定义，就是上面那三种状态**。CLI 的 rc 与 Python 拒绝类上的
// exit_code 取的是**同一个数**（main.cpp 与 embedded_python.cpp 各翻译一次，不是各定义一次）：
// 换前端不许换码 —— 否则"参数写错了"与"脚本自己崩了"就混成一类（票 27 的票面）。

RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem = nullptr);

// ---- 票 32：交互入口（invoke）的**唯一**入口；三个拒绝与 execute **同码同文本** ----
//
// 为什么是**另一个 enum** 而不是往 RunStatus 里加一个值：RunStatus 的五个值被 CLI 的 switch 逐个处理
// （src/cli/main.cpp:139-155，**没有 default**），加第六个值会静默落进「execute 跑过了」那一格
// （rc = out.ok ? 0 : 1）—— 而 src/cli 不在票 32 的边界里。前三种拒绝与 execute 是**同一批判定、同一份
// 文本**（registry.cpp 里两条路共用同一个内部函数），NoInvoke 与 NoExecute 对称。
//
// 顺序与 run_operator 完全一致（**不许换**）：validate_params -> flag_scope_error -> invoke。
// 于是「同一个参数组合在 GUI / Python / CLI 上得到同一段点名文本」这条纪律（票 06/27）在交互入口上同样成立。
//
// 宿主（GUI / 测试）自己把 InvokeStatus 与 out.ok 翻译成它需要的形状；无头 CLI 只走 run_operator。
enum class InvokeStatus {
    Ok,                // invoke 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字
    InvalidParams,     // 参数表校验没过
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合
    NoInvoke,          // 这个算子没有交互入口（只 execute）—— 与 NoExecute 对称
};

InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem = nullptr);

// ---- 内置算子工厂（各票在自己的 .cpp 里实现并注册）----
Operator make_version_operator();
// 票 32：内存内编辑算子（实现在 src/eval/motion_edit_operator.cpp；两条入口共用 eval/motion_edit.h 的核心）
Operator make_motion_set_key_operator();
Operator make_motion_delete_key_operator();

}  // namespace mmdm
