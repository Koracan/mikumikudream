#pragma once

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

struct Operator {
    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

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
    InvalidParams,     // 参数表校验没过                  -> 拒绝，rc=2（票 27）
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合    -> 拒绝，rc=2（票 06）
    NoExecute,         // 这个算子没有无头 execute()（只预留给交互上下文）-> rc=3，不是"拒绝参数"
};
// **「拒绝」= rc=2 只有一份定义，就是上面那三种状态**。CLI 的 rc 与 Python 拒绝类上的
// 换前端不许换码 —— 否则"参数写错了"与"脚本自己崩了"就混成一类。

RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem = nullptr);

// 为什么是**另一个 enum** 而不是往 RunStatus 里加一个值：RunStatus 的五个值被 CLI 的 switch 逐个处理
// （src/cli/main.cpp:139-155，**没有 default**），加第六个值会静默落进「execute 跑过了」那一格
// 于是「同一个参数组合在 GUI / Python / CLI 上得到同一段点名文本」这条纪律在交互入口上同样成立。
enum class InvokeStatus {
    Ok,                // invoke 跑过了；这一跑**判得怎么样**在 out.ok 里（false = 算子的判定失败）
    UnknownOperator,   // 注册表里没有这个名字
    InvalidParams,     // 参数表校验没过
    FlagScopeRefused,  // 算子声明不接受这个 flag 组合
    NoInvoke,          // 这个算子没有交互入口（只 execute）—— 与 NoExecute 对称
};

InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem = nullptr);

Operator make_version_operator();
Operator make_motion_set_key_operator();
Operator make_motion_delete_key_operator();

}  // namespace mmdm
