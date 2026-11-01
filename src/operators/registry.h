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

std::string log_line(LogLevel level, const std::string &text);

enum class ParamType {
    Text,
    Integer,
    Number,
    Switch,
    Integers,
    Numbers,
};

const char *param_type_name(ParamType type);

enum class NativeValueKind { Text, ReservedNone, WholeNumber, Number, Switch, NumberList, Other };

std::string param_native_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                 NativeValueKind kind, const std::string &what);

std::string param_text_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                               const std::string &value);

std::string param_integer(const Params &params, const std::string &operator_name, const std::string &param_name,
                          int *out);
std::string param_number(const Params &params, const std::string &operator_name, const std::string &param_name,
                         double *out);
std::string param_text(const Params &params, const std::string &param_name);
//   这一格写没写：没写与写了一个空值不是一回事（写了空值也算点名，认不出就按名拒绝）。
bool param_named(const Params &params, const std::string &param_name);

std::string one_line(const std::string &text);

using Ways = unsigned;
constexpr Ways kWayExecute = 1u << 0;
constexpr Ways kWayInvoke = 1u << 1;
constexpr Ways kAsAPinOnTheSessionWay = 1u << 2;
constexpr Ways kWaysNowhere = 1u << 3;
constexpr Ways kWaysNotWritten = 0;

struct OperatorParam {
    OperatorParam(std::string param_name, bool param_required, std::string param_help, std::string param_values,
                  ParamType param_type, Ways param_ways = kWaysNotWritten, bool param_repeatable = false)
        : name(std::move(param_name)), required(param_required), help(std::move(param_help)),
          values(std::move(param_values)), type(param_type), ways(param_ways), repeatable(param_repeatable) {}

    std::string name;
    bool required = false;
    std::string help;
    std::string values;
    ParamType type;
    Ways ways = kWaysNotWritten;
    bool repeatable = false;
};

struct OperatorOutput {
    std::string role;
    std::string path;
    long long bytes = 0;
    std::string sha256;
};

struct OperatorResult {
    bool ok = true;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool changed_edit_data = false;
    std::string data_json;
    bool refused = false;
    std::string refusal;

    void refuse(const std::string &why);
};

struct ReadingContext;
struct InteractionContext;
struct BoneSelection;

enum class OperatorVisibility { Visible, Internal };

enum class Way { Execute, Invoke };

//  不限定作用域：别的翻译单元把它存进 int 那一格（那一半今天没有类型），而这一条要的是反方向不成立
//  —— int 变不回 ExitCode，于是前端的返回路径写不出一个手写的数字。
enum ExitCode : int {
    kExitJudgedYes = 0,
    kExitJudgedNo = 1,
    kExitRefused = 2,
    kExitNoEntry = 3,
};

enum ContextRequirement : unsigned {
    kNeedsWindow = 1u << 0,
    kNeedsSession = 1u << 1,
    kNeedsIkConstraintGraph = 1u << 2,
};

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    FlagScopeRefused,
    ContextRefused,
    NoExecute,
    NoInvoke,
};

struct OperatorDeclaration {
    OperatorDeclaration(Ways the_ways, bool the_answer_carries_data, OperatorVisibility the_visibility)
        : ways(the_ways), answer_carries_data(the_answer_carries_data), visibility(the_visibility) {}

    Ways ways;
    bool answer_carries_data;
    OperatorVisibility visibility;
};

struct WayRuleAnswer {
    CallStatus status = CallStatus::Ran;
    std::string why;
};

struct OperatorPreflight {
    std::function<WayRuleAnswer(const Params &, Way)> rules_of_the_way;
    std::function<std::string(const Params &, const InteractionContext *)> rules_of_the_context;
};

struct Operator {
    Operator(std::string op_name, OperatorDeclaration the_declaration)
        : name(std::move(op_name)), declaration(the_declaration) {}

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;

    OperatorDeclaration declaration;

    unsigned context_requirements = 0;

    std::function<std::string(const Params &, Way)> rules_of_the_way;
    std::function<std::string(const Params &, const InteractionContext *)> rules_of_the_context;

    OperatorPreflight preflight;

    std::function<OperatorResult(const Params &)> execute;

    //  一条算子的两半各收一份不同形状的借条：只读的那一半收得到只读视图，改会话的那一半才收得到
    //  可写场景与撤销栈。两半的函数类型不同，所以"只读算子里写场景"在赋这一格的时候就编译不过。
    //  这一格没有缺省值：一条算子带着哪一半，它就是哪一种。
    std::function<OperatorResult(const Params &, ReadingContext &)> reads;
    std::function<OperatorResult(const Params &, InteractionContext &)> does;

    bool readonly() const { return !does; }
    bool has_an_invoke_answer() const { return reads || does; }
};

class Registry {
  public:
    static Registry &instance();

    bool add(const Operator &op);
    const Operator *find(const std::string &name) const;
    std::vector<std::string> names() const;

  private:
    std::map<std::string, Operator> ops_;
};

bool add_operator(const Operator &op);

std::string validate_params(const Operator &op, const Params &params);

std::string param_way_problem(const std::string &operator_name, const OperatorParam &spec, Way way);

std::function<std::string(const Params &, const InteractionContext *)> needs_context(unsigned requirements,
                                                                                     const std::string &operator_name);

std::string missing_context_reason(unsigned requirement, const std::string &operator_name);

std::string missing_interface_layer_reason(const std::string &what);

std::string not_one_json_object_refusal(const std::string &what);

std::string poll_operator(const std::string &name, const Params &params, Way way = Way::Execute,
                          const InteractionContext *context = nullptr);

ExitCode exit_code_judged(bool judged_ok);
ExitCode exit_code_refused();
ExitCode exit_code_no_entry();

ExitCode exit_code_for(CallStatus status, const OperatorResult &answer);

int exit_status(ExitCode code);

const char *call_status_name(CallStatus status);
const std::vector<CallStatus> &call_status_values();

struct ExitCodeDecl {
    std::string name;
    int code;
    std::string outcomes;
    std::string meaning;
};
const std::vector<ExitCodeDecl> &exit_code_decls();

struct RefusalDecl {
    std::string outcome;
    int exit_code;
};
const std::vector<RefusalDecl> &refusal_decls();

CallStatus call_operator(const std::string &name, const Params &params, OperatorResult &out, Way way = Way::Execute,
                         InteractionContext *context = nullptr, std::string *problem = nullptr);

InteractionContext context_copy_at_frame(const InteractionContext &base, std::int32_t frame);
InteractionContext context_copy_with_selection(const InteractionContext &base, const BoneSelection &selection);

}
