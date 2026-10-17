#include "operators/registry.h"

#include "core/switch.h"
#include "operators/interaction_context.h"

#include <algorithm>
#include <cstdlib>

namespace mmdm {

std::string log_line(LogLevel level, const std::string& text) {
    const char* tag = "INFO";
    switch (level) {
        case LogLevel::Ok:   tag = "OK";   break;
        case LogLevel::Warn: tag = "WARN"; break;
        case LogLevel::Fail: tag = "FAIL"; break;
        case LogLevel::Info: break;
    }
    return std::string("[") + tag + "] " + text;
}

//   一次拒绝的答案**只有这一种写法**：判定否 + 那一格 + 那一句具名理由 + 人读的那一行（并起来
//   是同源的：那一行就是 log_line(Fail, refusal)）。它是 refuse 的唯一定义处，所以"拒绝的答案长
//   什么样"不会在前端各拼一份。
void OperatorResult::refuse(const std::string& why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

Registry& Registry::instance() {
    static Registry registry;  // C++11 起函数内静态对象初始化是线程安全的
    return registry;
}

bool Registry::add(const Operator& op) {
    return ops_.emplace(op.name, op).second;
}

const Operator* Registry::find(const std::string& name) const {
    const auto it = ops_.find(name);
    return it == ops_.end() ? nullptr : &it->second;
}

std::vector<std::string> Registry::names() const {
    std::vector<std::string> out;
    out.reserve(ops_.size());
    for (const auto& kv : ops_) out.push_back(kv.first);
    std::sort(out.begin(), out.end());
    return out;
}

bool add_operator(const Operator& op) {
    return Registry::instance().add(op);
}

// 缺窗口 / 缺会话 / 缺约束图各有一句具名理由，**全仓只有这一处实现**：前端换一套、
// 端口再写一份、帮助里再抄一遍，都会立刻漂成两份「同一件拒绝」。
std::string missing_context_reason(unsigned requirement, const std::string& operator_name) {
    // 三句都写成**一整行**字面量：这样「这句拒绝在全仓只写了一次」是可以判的（判据按字节找它）。
    switch (requirement) {
        case kNeedsWindow:
            return operator_name + ": refusing: this entry needs a window to run in and this call carries no interactive context at all (ctx == nullptr), so nothing was done";
        case kNeedsSession:
            return operator_name + ": refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session to act on and nothing was done";
        case kNeedsIkConstraintGraph:
            return operator_name + ": refusing: the interactive context carries no IK constraint graph (ctx.ik_graph == nullptr), so there is no graph to act on and nothing was done";
        default:
            break;
    }
    return operator_name + ": refusing: the interactive context is missing something this entry needs";
}

//   同上：这一句也**全仓只写了一次**（一整行字面量 ⇒ "它只写了一次"按字节可判）。它说的是**前端**
//   的事实：界面层是编译期拼进前端的，这一版链的是窗口那个程序，而问话的前端没链 —— 所以那一层
//   自己的东西这里**根本不在**（不是"在，但这一次拒绝了"）。前端各写一份就是会漂的第二份措辞。
std::string missing_interface_layer_reason(const std::string& what) {
    return what + ": refusing: this front end has no window layer at all (this version composes the interface layer into the front end that links it, and the one asking here does not link it), so the interface layer's own things are not here and nothing was done";
}

//   同上：这句话**全仓只写了一次**（一整行字面量 ⇒ "它只写了一次"按字节可判）。
//   它说的是"这段文本不是一份 JSON 对象"：那串字节是**同一个可执行文件自己拼的**，拼坏了是 bug、
//   不是调用方的错，所以**拒绝**（exit_code 2），而不是把一段读不回来的文本交出去 —— 交出去会让
//   失败落在离原因很远的地方（调用方在自己下标访问那一行才炸）。
std::string not_one_json_object_refusal(const std::string& what) {
    return what + ": the text it produced is not one JSON object (this front end builds that text itself, so that is a bug, not a caller error); it is refused rather than handed back as text";
}

std::function<std::string(const Params&, const InteractionContext*)> needs_context(
    unsigned requirements, const std::string& operator_name) {
    return [requirements, operator_name](const Params&, const InteractionContext* context) -> std::string {
        if (requirements == 0) return {};
        if (context == nullptr) return missing_context_reason(kNeedsWindow, operator_name);
        //   「要一个会话」问的是**有没有会话**，不是"有没有可变引用"：只借到只读视图的算子照样有会话
        //   （读类算子拿到的就是只读那一格），于是它照样能跑；可变引用给不给是另一件事（算子自己的
        //   writes_edit_data 说了算，宿主照它借）。
        if ((requirements & kNeedsSession) != 0 && context->scene == nullptr &&
            context->scene_read == nullptr) {
            return missing_context_reason(kNeedsSession, operator_name);
        }
        if ((requirements & kNeedsIkConstraintGraph) != 0 && context->ik_graph == nullptr &&
            context->ik_graph_read == nullptr) {
            return missing_context_reason(kNeedsIkConstraintGraph, operator_name);
        }
        return {};
    };
}

std::function<std::string(const Params&, const InteractionContext*)> declare_context(
    Operator& op, unsigned requirements) {
    // 一个入口同时填两处：poll 闭包里捕获的那几位，与 Operator 上**存下来**的那几位
    //（--api-json 读的是后者）。写成两步的工厂早晚会只改一处，于是「poll 问的」与
    // 「出口报的」变成两个答案。
    op.context_requirements = requirements;
    op.poll = needs_context(requirements, op.name);
    return op.poll;
}

InteractionContext context_copy_at_frame(const InteractionContext& base, std::int32_t frame) {
    InteractionContext copy = base;
    copy.frame = frame;
    return copy;
}

InteractionContext context_copy_with_selection(const InteractionContext& base, const BoneSelection& selection) {
    InteractionContext copy = base;
    copy.selection = &selection;
    return copy;
}

namespace {

//   「这一格没点名」的写法：全仓只有这一个字（可省略的那几根钉子都这么写），而这个字住在
//   core/switch.h —— 开关那一类值用它判"这一格没点名"（见 parse_switch_or_default），所以这里读的
//   是同一处，这个字不会漂成两份。它**不参与**类型判定 —— 收下它、交给算子自己按它的意思处理
//   （写错的人照样会在那里被具名拒绝）。
bool is_reserved_none(const std::string& value) { return value == reserved_none_text(); }

std::string trimmed(const std::string& value) {
    const std::size_t first = value.find_first_not_of(" \t");
    if (first == std::string::npos) return {};
    const std::size_t last = value.find_last_not_of(" \t");
    return value.substr(first, last - first + 1);
}

bool is_whole_number(const std::string& value) {
    if (value.empty()) return false;
    std::size_t i = (value[0] == '+' || value[0] == '-') ? 1 : 0;
    if (i >= value.size()) return false;
    for (; i < value.size(); ++i) {
        if (value[i] < '0' || value[i] > '9') return false;
    }
    return true;
}

// 整段就是一个数（前后不许有空白：strtod 会跳过前导空白，那不是"这段文本是一个数"）。
bool is_number(const std::string& value) {
    if (value.empty() || value.front() == ' ' || value.back() == ' ') return false;
    char* end = nullptr;
    std::strtod(value.c_str(), &end);
    return end != nullptr && *end == '\0';
}

// 逗号分隔的那一列：每一段（周围允许空白）都是这种数，段数与含义由算子自己判。
bool is_number_list(const std::string& value, bool whole_only) {
    std::size_t start = 0;
    while (start <= value.size()) {
        const std::size_t comma = value.find(',', start);
        const std::string item = trimmed(value.substr(
            start, comma == std::string::npos ? std::string::npos : comma - start));
        if (item.empty()) return false;
        if (whole_only ? !is_whole_number(item) : !is_number(item)) return false;
        if (comma == std::string::npos) return true;
        start = comma + 1;
    }
    return false;
}

//   一句人话："这个参数收的是哪一类值"（拒绝里那句"must be <这句>"）。它按类型逐个写，而**开关那一类
//   不在这里写**：它的拼法属于那个类型（src/core/switch.h），这句话由它拼出来 —— 收的与说的因此不可能
//   分成两份（这一句是那个类型的表的函数：表里删掉一个拼法，这句话跟着少一个）。
std::string type_expectation(ParamType type) {
    switch (type) {
        case ParamType::Text:     return "text";
        case ParamType::Integer:  return "an integer";
        case ParamType::Number:   return "a number";
        case ParamType::Switch:   return switch_expectation();
        case ParamType::Integers: return "integers separated by commas";
        case ParamType::Numbers:  return "numbers separated by commas";
    }
    return "text";
}

}  // namespace

const char* param_type_name(ParamType type) {
    switch (type) {
        case ParamType::Text:     return "text";
        case ParamType::Integer:  return "integer";
        case ParamType::Number:   return "number";
        case ParamType::Switch:   return switch_type_name();
        case ParamType::Integers: return "integers";
        case ParamType::Numbers:  return "numbers";
    }
    return "text";
}

//   一次不合形状的拒绝：**全仓只有这一句**（四条前端读的都是它，所以同一个输入在四个前端上
//   连一个字节都不差）。理由里点名三样：哪个参数、它收的是哪一类值、实际拿到的是哪一段文本。
std::string param_text_problem(const std::string& operator_name, const std::string& param_name,
                               ParamType type, const std::string& value) {
    if (type == ParamType::Text) return {};
    if (is_reserved_none(value)) return {};
    switch (type) {
        case ParamType::Integer:
            if (is_whole_number(value)) return {};
            break;
        case ParamType::Number:
            if (is_number(value)) return {};
            break;
        case ParamType::Switch:
            //   开关那一列收的字只有一处：那个类型自己那张表（见 core/switch.h）。
            if (parse_switch(value, nullptr)) return {};
            break;
        case ParamType::Integers:
            if (is_number_list(value, true)) return {};
            break;
        case ParamType::Numbers:
            if (is_number_list(value, false)) return {};
            break;
        case ParamType::Text:
            return {};
    }
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be " +
           type_expectation(type) + " (got '" + value + "'); nothing was done";
}

//   原生值那一维：Python 面手里那个值自己的种类（list / dict / None / 一个对象）决定它能不能
//   代表这个类型。命令行与控制端口手里本来就只有文本，所以这一问只有那一个前端会问，而**规则**
//   住在这里（它是声明的一部分）。收进类型里的那几类由前端写成规范文本，写不出来的一次都不许收。
std::string param_native_problem(const std::string& operator_name, const std::string& param_name,
                                 ParamType type, NativeValueKind kind, const std::string& what) {
    //   None 是"这一格没点名"的写法：它代表任何类型（算子自己按它的意思处理）。
    if (kind == NativeValueKind::ReservedNone) return {};
    //   一段文本对每一种类型都收：它就是那个类型自己写下来的样子，形状由上面那一问判。
    if (kind == NativeValueKind::Text) return {};
    bool fits = false;
    switch (type) {
        case ParamType::Text:         fits = false; break;
        case ParamType::Integer:  fits = kind == NativeValueKind::WholeNumber || kind == NativeValueKind::Switch; break;
        case ParamType::Number:       fits = kind == NativeValueKind::WholeNumber || kind == NativeValueKind::Number ||
                                             kind == NativeValueKind::Switch; break;
        case ParamType::Switch:       fits = kind == NativeValueKind::Switch || kind == NativeValueKind::WholeNumber; break;
        case ParamType::Integers: fits = kind == NativeValueKind::NumberList; break;
        case ParamType::Numbers:      fits = kind == NativeValueKind::NumberList; break;
    }
    if (fits) return {};
    return "operator '" + operator_name + "': refusing: --" + param_name + " must be " +
           type_expectation(type) + " (got " + what + "); nothing was done";
}

std::string validate_params(const Operator& op, const Params& params) {
    for (const auto& kv : params) {
        bool declared = false;
        for (const auto& spec : op.params) declared = declared || spec.name == kv.first;
        // 拼错的参数不该被静默忽略。
        if (!declared) return "operator '" + op.name + "' has no parameter --" + kv.first;
    }
    for (const auto& spec : op.params) {
        if (spec.required && params.count(spec.name) == 0)
            return "operator '" + op.name + "' requires --" + spec.name;
    }
    //   值的**形状**：声明里那一格说这个参数收的是哪一类值。它判的是**文本**（四条前端手里的
    //   规范写法）而且与执行路径无关，所以它排在这里 —— 分路之前，两条路问的是同一句。
    for (const auto& spec : op.params) {
        const auto it = params.find(spec.name);
        if (it == params.end()) continue;
        if (const std::string why = param_text_problem(op.name, spec.name, spec.type, it->second);
            !why.empty()) {
            return why;
        }
    }
    return {};
}

namespace {

//   反证开关（**只有反证会设它**）：$MMDM_OPERATOR_SILENT_ANSWER=<算子名> 把**那一个算子**判定否时
//   答案里的行全部剔掉（别的格一个字不动：ok / refused / refusal / outputs 都照旧）。它开出来的
//   局面是"一次判定否而答案里一行为空"—— 这一层必须能说出这件事（见下面那一条不变量），而不是让
//   调用方拿到一份说不出理由的否。只认一个算子名：写别的值（包括未设置）一律按没设处理。
std::string silent_answer_injection() {
    static const std::string injected = [] {
        const char* text = std::getenv("MMDM_OPERATOR_SILENT_ANSWER");
        return text == nullptr ? std::string() : std::string(text);
    }();
    return injected;
}

//   反证开关（**只有反证会设它**）：$MMDM_OPERATOR_ANSWER_REFUSAL 有两个取值，一处开关让"这一跑是
//   拒绝"那一格失效，两个方向各有一条会红的臂：
//     * drop  —— 把那一格**折掉**（= 加这一格之前的行为：拒绝与判定否一起报 rc=1）；
//     * force —— 只要判定否就**冒充**拒绝（= 前端把这两档混成一档的那种坏法：rc=1 那一档消失）。
//   为什么必须是开关而不是"改坏了再编译"：那一格住在答案里，而四个前端读的是**同一份**答案 ——
//   开关让同一个二进制上只有这一格失效，于是正控与反证读的是同一份代码、同一条读数。
//   只认这两个取值：别的取值（包括未设置）一律按没设处理 —— 一个拼错的开关不许悄悄改变结论。
enum class AnswerRefusalInjection { None, Drop, Force };

AnswerRefusalInjection answer_refusal_injection() {
    static const AnswerRefusalInjection injected = [] {
        const char* text = std::getenv("MMDM_OPERATOR_ANSWER_REFUSAL");
        if (text == nullptr) return AnswerRefusalInjection::None;
        const std::string name(text);
        if (name == "drop") return AnswerRefusalInjection::Drop;
        if (name == "force") return AnswerRefusalInjection::Force;
        return AnswerRefusalInjection::None;
    }();
    return injected;
}

//   一条路在**人话**里的名字：那句"这个参数不在这一条路上"要说清它属于哪条路、这一次在哪条路上，
//   而"路"在用户面前不是一个位。
const char* the_way_in_words(Way way) {
    return way == Way::Invoke ? "the interactive way (invoke)" : "the headless way (execute)";
}

//   「这个参数属于另一条路 ⇒ 具名拒绝」。这句话**全仓只写这一处**（一整行字面量 ⇒ 它只写了一次
//   这件事按字节可判）：会话那一族从前自己写过一份，而那一份把理由写死成了 dump_bones 的事
//   （"walks a model file through a motion"），于是别处照抄它就只能是错的。
//
//   钉子那一位蕴含"会话那条路收它"（钉子就是它在那条路上被履行的那一种方式），所以钉子永远不会
//   被这一问拦下。kWaysNotWritten 在这里**不解除任何判断**：装完之后不会有算子带着这个字进来
//   （安装期填过或者报过问题），而自己注册一条的器械没走安装期 —— 它的"没写"不是一个结论。
std::string param_way_problem(const Operator& op, const OperatorParam& spec, Way way) {
    Ways honoured = spec.ways;
    if ((honoured & kAsAPinOnTheSessionWay) != 0) honoured |= kWayInvoke;
    if (honoured == kWaysNotWritten) return {};
    const Ways this_way = way == Way::Invoke ? kWayInvoke : kWayExecute;
    if ((honoured & this_way) != 0) return {};
    return "operator '" + op.name + "': refusing: --" + spec.name + " is a parameter of " +
           the_way_in_words(way == Way::Invoke ? Way::Execute : Way::Invoke) +
           " and this call is on " + the_way_in_words(way) +
           ", so it would be taken and silently ignored; nothing was done";
}

// 执行之前的全部判定，写在**一处**：名字 -> 参数表 -> 路的规则（算子自己的 flag 适用域 -> 框架的
// 参数适用域）-> 有没有这条入口 -> poll。poll 排在 invoke 位之后、execute/invoke 之前：答否就意味着
// 这一次调用什么都没做。
CallStatus gate(const std::string& name, const Params& params, Way way,
                const InteractionContext* context, const Operator** op, std::string* reason) {
    *op = Registry::instance().find(name);
    if (*op == nullptr) {
        *reason = "unknown operator: " + name;
        return CallStatus::UnknownOperator;
    }
    if (const std::string why = validate_params(**op, params); !why.empty()) {
        *reason = why;
        return CallStatus::InvalidParams;
    }
    //   flag 适用域**两条路都问**，把路径交给规则自己（见 Operator::flag_scope_error 那段）：
    //   "值的组合"那一族（motion_set_key 一个值都没给）两条路上都成立 —— 静默成功会让绿色码被读成
    //   一次从来没发生过的编辑；"这几个 flag 只在无头那一跑上才谈得上效果"那一族（dump_bones 的
    //   --substeps 无 --profile）在交互那条路上答"没问题"，因为那条路对这些参数有它自己的具名拒绝。
    //   两条路都判在这里，是为了让"被拒绝的运行"在任何一条路上都不会留下半个产物。
    if ((*op)->flag_scope_error) {
        if (const std::string why = (*op)->flag_scope_error(params, way); !why.empty()) {
            *reason = why;
            return CallStatus::FlagScopeRefused;
        }
    }
    //   参数的**适用域**（它属于"路的规则"这一档，排在算子自己那条规则**之后**、在"有没有这条入口"
    //   与上下文的规则之前）：给了一条这一跑不履行的参数，就是"接受并丢掉"，所以拒绝。为什么排在
    //   算子自己那条规则之后：算子那一句**更具体**（它说的是这一条参数在它这儿是什么、场景与产物从
    //   哪儿来），而框架这一句只说得清"它属于另一条路"—— 两句都成立时，先说的那句应当是信息多的
    //   那一句。
    //
    //   它**不问**"这条路上有没有入口"（那仍然是后面那一步的事，答案仍是 NoExecute / NoInvoke）：
    //   这条路这一版根本没有入口时，调用方要的那件事不是"参数放错了地方"，而是"这个前端没有这条
    //   入口"（rc=3 只有那一份定义：四个码的语义不许被一句参数拒绝顶掉）。一条路上没有入口，
    //   它也就没有"这张参数表里的名字"可言。
    const bool this_way_has_an_entry = way == Way::Invoke ? bool((*op)->invoke) : bool((*op)->execute);
    if (this_way_has_an_entry) {
        for (const OperatorParam& spec : (*op)->params) {
            if (params.count(spec.name) == 0) continue;
            if (const std::string why = param_way_problem(**op, spec, way); !why.empty()) {
                *reason = why;
                return CallStatus::InvalidParams;
            }
        }
    }
    if (way == Way::Execute) {
        if (!(*op)->execute) return CallStatus::NoExecute;
        return CallStatus::Ran;
    }
    if (!(*op)->invoke) return CallStatus::NoInvoke;
    if (context == nullptr) {
        *reason = missing_context_reason(kNeedsWindow, name);
        return CallStatus::ContextRefused;
    }
    if ((*op)->poll) {
        if (const std::string why = (*op)->poll(params, context); !why.empty()) {
            *reason = why;
            return CallStatus::ContextRefused;
        }
    }
    return CallStatus::Ran;
}

}  // namespace

// 特别地：算子注册时的 flag 适用域声明（op.flag_scope_error）在**那一跑之前**判（两条路都判）—— 拒绝
// 就意味着那一跑一次都没跑，所以"被拒绝的运行"不会留下半个产物。
RunStatus run_operator(const std::string& name, const Params& params, OperatorResult& out,
                       std::string* problem) {
    const CallStatus status = call_operator(name, params, out, Way::Execute, nullptr, problem);
    if (status == CallStatus::Ran) return RunStatus::Ok;
    if (status == CallStatus::UnknownOperator) return RunStatus::UnknownOperator;
    if (status == CallStatus::InvalidParams) return RunStatus::InvalidParams;
    if (status == CallStatus::FlagScopeRefused) return RunStatus::FlagScopeRefused;
    return RunStatus::NoExecute;   // execute 路上剩下的只有「这个算子没有 execute 位」这一格
}

// 既有的交互入口：它把 poll 的拒绝折叠成 out.ok = false（这一档调用方读的是 ok，不是状态码），
// 所以窗口派发那一档今天怎么读它、明天还怎么读；要按退出码语义判就问 call_operator()。
InvokeStatus run_operator_invoke(const std::string& name, const Params& params, InteractionContext& ctx,
                                 OperatorResult& out, std::string* problem) {
    const CallStatus status = call_operator(name, params, out, Way::Invoke, &ctx, problem);
    if (status == CallStatus::Ran) return InvokeStatus::Ok;
    if (status == CallStatus::UnknownOperator) return InvokeStatus::UnknownOperator;
    if (status == CallStatus::InvalidParams) return InvokeStatus::InvalidParams;
    if (status == CallStatus::FlagScopeRefused) return InvokeStatus::FlagScopeRefused;
    if (status == CallStatus::NoInvoke) return InvokeStatus::NoInvoke;
    return InvokeStatus::Ok;   // ContextRefused：算子自己说这个上下文里不能跑（out.ok 已经是 false）
}

// ---- 退出码：全仓唯一的一份映射 ----
// 三个读法是**定义**，exit_code_for() 由它们拼出来（不是第二份映射）。
int exit_code_judged(bool judged_ok) { return judged_ok ? kExitJudgedYes : kExitJudgedNo; }
int exit_code_refused() { return kExitRefused; }
int exit_code_no_entry() { return kExitNoEntry; }

int exit_code_for(CallStatus status, const OperatorResult& answer) {
    //   跑过了那一格要看**答案**：判定否是 1，拒绝（什么都没做）是 2 —— 两个都让 ok 为 false，
    //   所以只递一个 ok 进来就等于把那一格丢了。
    if (status == CallStatus::Ran) {
        if (answer.refused) return exit_code_refused();
        return exit_code_judged(answer.ok);
    }
    if (status == CallStatus::NoExecute || status == CallStatus::NoInvoke) return exit_code_no_entry();
    return exit_code_refused();
}

CallStatus call_status_for(RunStatus status) {
    switch (status) {
        case RunStatus::Ok:               return CallStatus::Ran;
        case RunStatus::UnknownOperator:  return CallStatus::UnknownOperator;
        case RunStatus::InvalidParams:    return CallStatus::InvalidParams;
        case RunStatus::FlagScopeRefused: return CallStatus::FlagScopeRefused;
        case RunStatus::NoExecute:        return CallStatus::NoExecute;
    }
    return CallStatus::UnknownOperator;   // 没有第五个值（enum 就是五个）；到不了这里
}

CallStatus call_status_for(InvokeStatus status) {
    switch (status) {
        case InvokeStatus::Ok:               return CallStatus::Ran;
        case InvokeStatus::UnknownOperator:  return CallStatus::UnknownOperator;
        case InvokeStatus::InvalidParams:    return CallStatus::InvalidParams;
        case InvokeStatus::FlagScopeRefused: return CallStatus::FlagScopeRefused;
        case InvokeStatus::NoInvoke:         return CallStatus::NoInvoke;
    }
    return CallStatus::UnknownOperator;   // 同上
}

// ---- 机器可读的那一份（--api-json 读的就是这几句） ----

const std::vector<CallStatus>& call_status_values() {
    static const std::vector<CallStatus> values = {
        CallStatus::Ran, CallStatus::UnknownOperator, CallStatus::InvalidParams,
        CallStatus::FlagScopeRefused, CallStatus::ContextRefused,
        CallStatus::NoExecute, CallStatus::NoInvoke,
    };
    return values;
}

const char* call_status_name(CallStatus status) {
    switch (status) {
        case CallStatus::Ran:              return "Ran";
        case CallStatus::UnknownOperator:  return "UnknownOperator";
        case CallStatus::InvalidParams:    return "InvalidParams";
        case CallStatus::FlagScopeRefused: return "FlagScopeRefused";
        case CallStatus::ContextRefused:   return "ContextRefused";
        case CallStatus::NoExecute:         return "NoExecute";
        case CallStatus::NoInvoke:          return "NoInvoke";
    }
    return "Unknown";
}

namespace {

//   「跑过了」那一维的三个取值：状态是 Ran 时它们才是结局的一部分，而 1 与 2 的差别就在其中两个上
//   （判定否 / 拒绝）。名字就是机读出口那一列的写法。
struct RanAnswer {
    bool ok;
    bool refused;
    const char* name;
};
const RanAnswer kRanAnswers[] = {
    {true, false, "Ran (judged yes)"},
    {false, false, "Ran (judged no)"},
    {false, true, "Ran (refused)"},
};

OperatorResult answer_of(bool judged_ok, bool refused) {
    OperatorResult answer;
    answer.ok = judged_ok;
    answer.refused = refused;
    return answer;
}

//   落到某一码的那些**结局**名（" | " 分隔）。一个结局 = 状态那一维 + 「跑过了」那一维：Ran 是
//   唯一两个码都落得下的状态（判定否 = 1、拒绝 = 2），所以它按那一维列三次；别的状态各一次 ——
//   它们的码在跑起来之前就定了，答案那一维用不上。
//   这一处与 refusal_decls() 问的是同一份映射、同一份结局名：谁再手写一份，就会与它漂开。
std::string outcome_names(int code) {
    std::string out;
    const auto add = [&out](const std::string& name) {
        if (!out.empty()) out += " | ";
        out += name;
    };
    for (CallStatus status : call_status_values()) {
        if (status == CallStatus::Ran) {
            for (const RanAnswer& shape : kRanAnswers) {
                if (exit_code_for(status, answer_of(shape.ok, shape.refused)) == code) add(shape.name);
            }
            continue;
        }
        if (exit_code_for(status, OperatorResult{}) == code) add(call_status_name(status));
    }
    return out;
}

}  // namespace

const std::vector<ExitCodeDecl>& exit_code_decls() {
    //   四行的 outcome 全是**推导**出来的（0 与 1 也问那一份映射）："Ran (judged yes)" 与
    //   "Ran (judged no)" 就是那一维的两行答案，而 "Ran (refused)" 说明**同一个状态**也能落到 2 上。
    static const std::vector<ExitCodeDecl> table = {
        {kExitJudgedYes, outcome_names(kExitJudgedYes),
         "it ran and the judgement was yes"},
        {kExitJudgedNo, outcome_names(kExitJudgedNo),
         "it ran, and the judgement was no (a script that crashed on its own is this one too)"},
        {kExitRefused, outcome_names(kExitRefused),
         "it was refused: nothing was done"},
        {kExitNoEntry, outcome_names(kExitNoEntry),
         "this front end has no such entry"},
    };
    return table;
}

const std::vector<RefusalDecl>& refusal_decls() {
    static const std::vector<RefusalDecl> table = [] {
        std::vector<RefusalDecl> rows;
        for (CallStatus status : call_status_values()) {
            if (status == CallStatus::Ran) {
                //   跑过了那一格也在这一列里：它的答案说"什么都没做"时就是拒绝（判定否那一格不是）。
                for (const RanAnswer& shape : kRanAnswers) {
                    const int code = exit_code_for(status, answer_of(shape.ok, shape.refused));
                    if (code != kExitRefused) continue;
                    rows.push_back(RefusalDecl{shape.name, code});
                }
                continue;
            }
            const int code = exit_code_for(status, OperatorResult{});
            if (code != kExitRefused) continue;      // 「是不是拒绝」问的是那一份映射
            rows.push_back(RefusalDecl{call_status_name(status), code});
        }
        return rows;
    }();
    return table;
}

CallStatus call_operator(const std::string& name, const Params& params, OperatorResult& out,
                         Way way, InteractionContext* context, std::string* problem) {
    if (problem != nullptr) problem->clear();
    const Operator* op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, way, context, &op, &reason);
    if (status != CallStatus::Ran) {
        //   一条被拦下的调用的答案与"跑过了但什么都没做"那一次是同一种形状（唯一那个写法）。
        out.refuse(reason);
        if (problem != nullptr) *problem = reason;
        return status;
    }
    if (way == Way::Invoke) {
        out = op->invoke(params, *context);
    } else {
        out = op->execute(params);
    }
    const std::string silent = silent_answer_injection();
    if (!silent.empty() && silent == name && !out.ok && !out.refused) out.log.clear();
    //   一次**判定否**必须说得出来它为什么否。答案里一行都没有的那种否，调用方读到的与"这一跑根本
    //   没有答案"是同一样东西（退出码 1、两路零字节都是它），于是"没读到"会被读成"产品否了"。
    //   这一行不替算子编理由：它说的是"这个算子的答案里没有理由"这一件事本身。
    if (!out.ok && !out.refused && out.log.empty()) {
        out.log.push_back(log_line(LogLevel::Fail,
                                   "operator '" + name + "' judged no but its answer carries no line at all:"
                                   " an answer that says nothing is not a verdict (this line is the registry's,"
                                   " not the operator's)"));
    }
    switch (answer_refusal_injection()) {
        case AnswerRefusalInjection::Drop:
            //   加这一格之前的行为：拒绝被折进"跑了但判定否"，于是四个前端都报 1。
            out.refused = false;
            out.refusal.clear();
            break;
        case AnswerRefusalInjection::Force:
            //   前端把两档混成一档的那种坏法：只要判定否就冒充"什么都没做"，用的是它自己那一行。
            if (!out.ok && !out.refused) {
                out.refused = true;
                out.refusal = out.log.empty() ? std::string() : out.log.front();
            }
            break;
        case AnswerRefusalInjection::None:
            break;
    }
    return CallStatus::Ran;
}

std::string poll_operator(const std::string& name, const Params& params, Way way,
                          const InteractionContext* context) {
    const Operator* op = nullptr;
    std::string reason;
    const CallStatus status = gate(name, params, way, context, &op, &reason);
    // 「这个前端没有这条入口」不是一个上下文理由：它由调用方按状态读，不是由这句话说的。
    if (status == CallStatus::Ran || status == CallStatus::NoExecute || status == CallStatus::NoInvoke) return {};
    return reason;
}

}  // namespace mmdm