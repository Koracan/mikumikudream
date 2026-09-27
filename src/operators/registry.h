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

// ---- 内置算子工厂（各票在自己的 .cpp 里实现并注册）----
Operator make_version_operator();

}  // namespace mmdm
