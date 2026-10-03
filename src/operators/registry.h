#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace mmdm {

using Params = std::map<std::string, std::string>;

enum class LogLevel { Info, Ok, Warn, Fail };

std::string log_line(LogLevel level, const std::string& text);

struct OperatorParam {
    std::string name;         // 不含 "--"
    bool required = false;
    bool takes_value = true;  // false = 开关型参数
    std::string help;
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
};

struct InteractionContext;
struct BoneSelection;

// 可见 / 内部：内部入口照样注册、照样可被调用（判据要能调它们），只是不占用户的注意力。
enum class OperatorVisibility { Visible, Internal };

// 「用哪条执行路径」是一次调用的**参数**，默认 execute（execute 不需要交互上下文）。
enum class ExecutionPath { Execute, Invoke };

// 退出码只有这一份定义，换前端不许换码：
//   0 跑完且判过 / 1 跑了但判定否（脚本自己崩也是这一档）/ 2 拒绝（什么都没做）/
//   3 这个前端没有这条入口。
enum ExitCode : int {
    kExitJudgedYes = 0,
    kExitJudgedNo = 1,
    kExitRefused = 2,   // ★ 全仓「拒绝 = 2」只出现在这一行 ★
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
    // poll：空串 = 能跑；非空 = **一行**具名理由（点名缺什么），且**不执行**
    // （拒绝 = 什么都没做）。它只在 invoke 路径上被问：execute 本来就不需要交互上下文。
    std::function<std::string(const Params&, const InteractionContext*)> poll;

    // 声明写在每个算子自己的工厂里（make_*_operator()）——"我接受哪些 flag"是**算子的事实**，
    // 不是命令行前端的事实。表本身只有一份：src/core/flag_scope.{h,cpp}（mmdm_core，所有人的依赖）。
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

bool add_operator(const Operator& op);

std::string validate_params(const Operator& op, const Params& params);

// 顺序（**不许换**）：
//   2. op.flag_scope_error    —— 算子在注册时的声明（空串 = 没问题）-> 非空即 FlagScopeRefused
//   3. op.execute             —— 只有前两步都过了才跑
// UnknownOperator 也填（那段文本以前在两条前端各拼一份，于是"两边一样"只是看起来一样）。
enum class RunStatus {
    Ok,                // execute 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字            -> 拒绝，rc=2
    InvalidParams,     // 参数表校验没过 -> 拒绝，rc=2
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合 -> 拒绝，rc=2
    NoExecute,         // 这个算子没有无头 execute()（只预留给交互上下文）-> rc=3，不是"拒绝参数"
};
// **「拒绝」= rc=2 只有一份定义**：就是上面那三种状态加交互路上那一种（poll 说不能跑），
// 换算成退出码只有 exit_code_for() 这一处。CLI 的 rc 与 Python 拒绝类上的
// 换前端不许换码 —— 否则"参数写错了"与"脚本自己崩了"就混成一类。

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

// 「在这个上下文里能跑吗」：空串 = 能跑；非空 = 一行具名理由（点名缺什么）。只问，不执行。
std::string poll_operator(const std::string& name, const Params& params,
                          ExecutionPath path = ExecutionPath::Execute,
                          const InteractionContext* context = nullptr);

enum class CallStatus {
    Ran,               // 跑过了；判得怎么样在 out.ok 里（false = 这一跑判定为否）
    UnknownOperator,   // 注册表里没有这个名字               -> 拒绝
    InvalidParams,     // 参数表校验没过                     -> 拒绝
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合        -> 拒绝
    ContextRefused,    // 算子自己的 poll 说这个上下文里不能跑 -> 拒绝
    NoExecute,         // 这个算子没有无头 execute()         -> 这个前端没有这条入口
    NoInvoke,          // 这个算子没有交互入口（只 execute）  -> 这个前端没有这条入口
};

// 状态 -> 退出码：**全仓唯一的一份映射**（前端不许自己再写一个 2）。
int exit_code_for(CallStatus status, bool judged_ok);

// 一次调用 = 名字 + 参数 + 哪条执行路径（默认 execute）+ 借来的交互上下文。
// context 指向**这次调用**借的那份（可以是一份改过一个字段的副本）；空 = 这个前端没有窗口。
CallStatus call_operator(const std::string& name, const Params& params, OperatorResult& out,
                         ExecutionPath path = ExecutionPath::Execute,
                         InteractionContext* context = nullptr,
                         std::string* problem = nullptr);

// 以宿主那份上下文为底复制一份、改一个字段，交给这一次调用。宿主那份不受影响
// （它是借出去的只读视图，不许被调用方就地改写）。只有「哪一帧」「哪一组选择」两样是
// 调用方有权改的 —— 缺会话 / 缺窗口 / 缺约束图一律是具名拒绝，不许用覆盖绕过去。
InteractionContext context_copy_at_frame(const InteractionContext& base, std::int32_t frame);
InteractionContext context_copy_with_selection(const InteractionContext& base, const BoneSelection& selection);

Operator make_version_operator();
Operator make_motion_set_key_operator();
Operator make_motion_delete_key_operator();

}  // namespace mmdm
