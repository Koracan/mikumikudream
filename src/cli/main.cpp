// 这里**只读注册表**，绝不 execute 任何算子 —— help 与 --api-json 都不许有副作用。
#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "cli/session_host.h"   // --session 那一条手势（命令行自己的入口，不是算子）
#include "core/switch.h"        // 开关型参数的规范文本：判定那一处与写回那一处是同一张表
#include "operators/registry.h"
#include "registration/registration.h"
#include "runtime/data_dirs.h"

#include <algorithm>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

namespace {

// 稳定性要求（有测试钉着）：参数顺序 = 注册表顺序；列宽只由本算子内最长的名字决定。
// 第三列是**这个参数收的那一类值**：名字来自 param_type_name() 那一份（机读出口报的也是它），
// 于是"参数表里读得到类型"在帮助与出口上是同一个名字，不是各写一份。
void print_param_list(std::ostream& os, const mmdm::Operator& op, const std::string& indent) {
    std::vector<std::string> tokens;
    tokens.reserve(op.params.size());
    std::size_t width = 0;
    std::size_t kind_width = 0;
    for (const auto& p : op.params) {
        std::string token = "--" + p.name + " <value>";
        width = std::max(width, token.size());
        kind_width = std::max(kind_width, std::string(mmdm::param_type_name(p.type)).size());
        tokens.push_back(std::move(token));
    }
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        const mmdm::OperatorParam& p = op.params[i];
        const std::string kind = mmdm::param_type_name(p.type);
        os << indent << tokens[i] << std::string(width - tokens[i].size() + 2, ' ')
           << (p.required ? "required" : "optional") << "  " << kind
           << std::string(kind_width - kind.size() + 2, ' ');
        if (!p.help.empty()) os << p.help;
        os << "\n";
    }
}

void print_operator_help(std::ostream& os, const mmdm::Operator& op) {
    os << op.name << ": " << op.summary << "\n";
    os << "\nusage:\n  mmdm " << op.name;
    for (const auto& p : op.params) {
        //   **每条**参数都写 <value>：它收一个值，收的是哪一类由参数表那一列的类型名答
        //   （开关型的值就是 on / off）。这一页因此没有"(flag)"那种写法。
        if (p.required) {
            os << " --" << p.name << " <value>";
        } else {
            os << " [--" << p.name << " <value>]";
        }
    }
    os << "\n\nparams:\n";
    if (op.params.empty()) {
        os << "  (none)\n";
        return;
    }
    print_param_list(os, op, "  ");
}

// 全局列表只回答"这里有哪些算子"：完整参数表是 mmdm --help <算子> 那一段。
// 全局列表只回答"这里有哪些算子"：完整参数表是 mmdm --help <算子> 那一段。
// 全局列表只回答"这里有哪些算子"：完整参数表是 mmdm --help <算子> 那一段。
// 全局列表只回答"这里有哪些算子"：完整参数表是 mmdm --help <算子> 那一段。
// 全局列表只回答"这里有哪些算子"：完整参数表是 mmdm --help <算子> 那一段。
void print_usage(std::ostream& os) {
    os << "MikuMikuDream CLI\n"
          "\n"
          "usage:\n"
          "  mmdm --version                        print the tool version\n"
          "  mmdm --help                           list the operators, one line each\n"
          "  mmdm --help <operator>                one operator's parameters in full\n"
          "  mmdm <operator> --help                same as 'mmdm --help <operator>'\n"
          "  mmdm <operator> [--key value ...]     run an operator\n"
          "  mmdm -b --python script.py [-- args]  batch mode: run a script with the embedded CPython\n"
          "  mmdm --python-info                    which CPython runtime this exe will use, and why\n"
          "  mmdm --api-json                      the registry as machine-readable JSON (reads it, runs nothing)\n"
          "  mmdm --data-dir                       where portable data goes (creates it), and why\n"
          "  mmdm --session start [--port <n>]    start a background host; it prints the port and the pid\n"
          "  mmdm --session stop                  ask the host this data root published to go down\n"
          "\n"
          "(--help only reads the operator registry; it never executes an operator)\n"
          "\n"
          "operators:\n";
    const auto& registry = mmdm::Registry::instance();
    for (const auto& name : registry.names()) {
        const mmdm::Operator* op = registry.find(name);
        // 「内部」的唯一语义：**不进这份清单**（它照样注册、照样可被调用，`--help <内部>` 照样给
        // 它完整参数表 —— 验收器械要能调）。可见性是算子自己的声明，这里只读它，
        // 不另列一张手抄的名字表。
        if (op->declaration.visibility != mmdm::OperatorVisibility::Visible) continue;
        os << "  " << name << "\n        " << op->summary << "\n";
    }
}

//   op 是这一跑要点名的那个算子的**声明**（未知算子时是 nullptr）："这条参数收哪一类值、值能不能省"
//   问的都是它那张参数表，于是这条命令行前端里没有第二份"开关型名字"的名单；没声明过的名字照旧按
//   --key value 读（漏登记不会被放宽成静默忽略，那条拒绝仍然由 run_operator 按注册表给）。
bool parse_params(const std::vector<std::string>& args, std::size_t from, const mmdm::Operator* op,
                  mmdm::Params& out, std::string& err) {
    for (std::size_t i = from; i < args.size(); ++i) {
        const std::string& token = args[i];
        if (token.size() < 3 || token.compare(0, 2, "--") != 0) {
            err = "expected --key value, got: " + token;
            return false;
        }
        std::string key = token.substr(2);
        std::string value;
        bool value_in_token = false;
        const std::size_t eq = key.find('=');
        if (eq != std::string::npos) {
            value = key.substr(eq + 1);
            key = key.substr(0, eq);
            value_in_token = true;
        }
        if (key.empty()) {
            err = "empty parameter name";
            return false;
        }
        //   这一条名字在**声明**里收的是哪一类值（值能不能省由那一类答：开关型的值可以省，光给名字
        //   就是它的"开"那一段文本），以及它**可不可重复**。两件事都问同一份声明表，于是这里没有
        //   第二份"开关名字"或"可重复名字"的名单。
        bool a_switch = false;
        bool repeatable = false;
        if (op != nullptr) {
            for (const mmdm::OperatorParam& param : op->params) {
                if (param.name != key) continue;
                a_switch = param.type == mmdm::ParamType::Switch;
                repeatable = param.repeatable;
            }
        }
        if (!value_in_token) {
            const bool next_token_is_a_value = i + 1 < args.size() && args[i + 1].compare(0, 2, "--") != 0;
            if (next_token_is_a_value) {
                value = args[++i];
            } else if (a_switch) {
                //   开关型：**不吞下一个 token**（那个 token 是下一个参数或一句多余的话）。光给名字是
                //   "开"，"关"写 --name=off；那一对拼法住 core/switch.h 那一张表，这里只问它要"开"那一段。
                value = mmdm::switch_canonical_text(mmdm::Switch::On);
            } else {
                err = "missing value for --" + key;
                return false;
            }
        }
        const auto previous = out.find(key);
        if (previous != out.end()) {
            //   可重复的那一条：**按给的顺序**累积（多值用换行连成一份，算子自己按换行拆）。
            //   别的名字照旧拒 —— 下面那几句话一个字没动。
            if (!repeatable) {
                err = "duplicate parameter --" + key;
                return false;
            }
            if (!previous->second.empty()) previous->second += "\n";
            previous->second += value;
            continue;
        }
        out[key] = value;
    }
    return true;
}

//   答案送出去了没有 —— **唯一的实现**（--data-dir 与算子这两条答案路径读同一句）。
//   "判 0 而零字节"是这一族最贵的那种缺陷：调用方只能报"它什么都没说"，而它其实说了，只是没到。
//   （为什么要显式核对：写进 std::cout 的字节留在流缓冲里，靠 CRT 退出期那一次 flush 送出去，
//   而它**不被核对**。）
bool the_answer_went_out(std::string* why) {
    std::cout.flush();
    if (std::cout) return true;
    const int code = errno;
    const char* text = std::strerror(code);
    *why = std::string("stdout took none of it (errno ") + std::to_string(code) + ": " +
           (text != nullptr ? text : "unknown") + "; failbit=" +
           std::to_string(static_cast<int>(std::cout.fail())) + " badbit=" +
           std::to_string(static_cast<int>(std::cout.bad())) + ")";
    return false;
}

//   反证开关（**只有反证会设它**）：$MMDM_OPERATOR_ANSWER_FAULT 只把"答案送达"这一件事变成否
//   （与 $MMDM_DATA_DIR_ANSWER_FAULT 同形），两个取值：
//     drop      —— 一条算子的答案一个字都送不出去；
//     drop-late —— 前几行送得出去、**最后一行**送不出去，于是"最后一行"那道核对也有自己的反证。
//   别的一步不改：不注入时算子这一条命令与从前逐字节相同。
const char* const kAnswerFaultEnv = "MMDM_OPERATOR_ANSWER_FAULT";

//   rc=0/1 = execute 真的跑过了，rc 跟着**判定**走（rc 不是"跑完了"）。
// 拒绝时那行点名信息由入口放进 result.log，这里逐字原样写 stderr（既有测试钉着这段文本，
int run_operator_command(const std::string& name, const mmdm::Params& params) {
    mmdm::OperatorResult result;
    //   这一条命令只走无头那条路（execute）。它读的状态只有 CallStatus 那一个枚举，**没有 default**：
    //   七个值逐个处理，加一格就当场编译不过 —— 从前加一格会静默落进"跑过了"，于是那句拒绝一个字都
    //   不印、码也报错（这正是那一套按路固定的状态枚举该走的原因）。
    const mmdm::CallStatus status = mmdm::call_operator(name, params, result);
    switch (status) {
        case mmdm::CallStatus::UnknownOperator:
            for (const auto& line : result.log) std::cerr << line << "\n";
            std::cerr << mmdm::log_line(mmdm::LogLevel::Info, "run 'mmdm --help' to list operators") << "\n";
            break;
        case mmdm::CallStatus::InvalidParams:
        case mmdm::CallStatus::FlagScopeRefused:
        //   ContextRefused 在无头那条路上到不了（gate 只在交互那条路上问上下文的规则）：落在这里的
        //   话它也是一次拒绝、答案里那一行就是理由，所以它与上面两档同一句话。
        case mmdm::CallStatus::ContextRefused:
            for (const auto& line : result.log) std::cerr << line << "\n";
            break;
        case mmdm::CallStatus::NoExecute:
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name + "' has no headless execute()")
                      << "\n";
            break;
        //   NoInvoke 在无头那条路上到不了（它说的是"这条算子没有交互那条入口"）：写成 NoExecute 那一句
        //   会撒谎，所以它说的是自己这一件事。
        case mmdm::CallStatus::NoInvoke:
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name + "' has no interactive entry")
                      << "\n";
            break;
        case mmdm::CallStatus::Ran:
            //   跑过了那一档有两格：判过 / 判定否的日志走 stdout（那是它印出来的东西），**拒绝**
            //   那一档与别的拒绝一样走 stderr —— rc=2 的行不在 stdout 上，两个码因此连流都不混。
            if (result.refused) {
                for (const auto& line : result.log) std::cerr << line << "\n";
            }
            break;
    }
    if (status == mmdm::CallStatus::Ran && !result.refused) {
        //   一次**判定否**的答案也必须送到：送不出去就不是一次判定（rc=1 配零字节会让调用方把
        //   "答案没到"读成"产品什么都没说"）。两段核对与 --data-dir 那一支同形：整段一次、最后一行一次。
        const char* fault = std::getenv(kAnswerFaultEnv);
        const std::string fault_value = (fault != nullptr) ? std::string(fault) : std::string();
        if (fault_value == "drop") std::cout.setstate(std::ios_base::badbit);
        const std::size_t last = result.log.empty() ? 0 : result.log.size() - 1;
        for (std::size_t i = 0; i < last; i++) std::cout << result.log[i] << "\n";
        std::string why;
        if (!the_answer_went_out(&why)) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "operator '" + name + "': the answer could not be written to stdout (" +
                                            why + "); it ran, so nothing is undone")
                      << "\n";
            std::cerr.flush();
            return mmdm::exit_code_refused();
        }
        if (fault_value == "drop-late") std::cout.setstate(std::ios_base::badbit);
        if (!result.log.empty()) std::cout << result.log[last] << "\n";
        if (!the_answer_went_out(&why)) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "operator '" + name + "': the answer's last line could not be written to"
                                        " stdout (" + why + "); it ran, so nothing is undone")
                      << "\n";
            std::cerr.flush();
            return mmdm::exit_code_refused();
        }
    }
    // 「这一跑报几」只有注册表那**一份**（operators/registry.h 的 exit_code_for）：它读状态与
    // **答案**两样 —— 判定否与拒绝都让 ok 为 false，而它们是 1 与 2 两档，所以这一格必须递进去。
    // 这个前端不再自己写一个 2 或 3：上面那个状态直接递进去，「拒绝 = 2」的定义因此只有一处。
    return mmdm::exit_code_for(status, result);
}

}  // namespace

int run_batch(const std::vector<std::string>& args) {
    std::string script;
    std::vector<std::string> script_args;
    std::size_t i = 1;
    for (; i < args.size(); ++i) {
        if (args[i] == "--") {
            ++i;
            break;
        }
        if (args[i] == "--python") {
            if (i + 1 >= args.size()) {
                std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--python needs a script path") << "\n";
                return mmdm::exit_code_refused();
            }
            script = args[++i];
        } else {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown option for -b: " + args[i]) << "\n";
            return mmdm::exit_code_refused();
        }
    }
    for (; i < args.size(); ++i) script_args.push_back(args[i]);
    if (script.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "-b requires --python <script.py>") << "\n";
        return mmdm::exit_code_refused();
    }
    return mmdm::run_python_script(script, script_args);
}

// （"数据真的落在那儿"这件事要能被判，而不是只看一行声明）。走的是与将来一切写盘路径
// **同一个** resolve_data_dirs()/ensure_data_dirs()，所以这里说的就是那里做的。
// 本函数只负责：打出来、建出来、把"建不出来"变成 rc=2（**不是**崩），
// 并保证**答案真的送出去了**：判定是（rc=0）必须意味着那几行到了调用方手里（核对住
// the_answer_went_out，与 run_operator_command 同一句）。
int run_data_dir_command() {
    //   验收注入（判据的开关，不是产品行为）：$MMDM_DATA_DIR_ANSWER_FAULT 只注入"送达变成否"
    //   这一件事（同一个开关两档，与 $MMDM_CONTROL_PORT_SEND_FAULT=error,zero 同形）：
    //     drop      —— 一个字都送不出去（写入当场失败）；
    //     drop-late —— 前一半送得出去、最后那一句（[OK] …）送不出去，于是"最后一行"那道核对
    //                  也有自己的反证。
    //   别的一步不改；不注入时这一条命令与从前逐字节相同。
    //   （与 $MMDM_CONTROL_PORT_SEND_FAULT / $MMDM_SESSION_HOST_CLAIM_HOLD 同族。）
    const char* const fault = std::getenv("MMDM_DATA_DIR_ANSWER_FAULT");
    const std::string fault_value = (fault != nullptr) ? std::string(fault) : std::string();
    const bool answer_never_goes_out = fault_value == "drop";
    const bool answer_breaks_after_the_first_line = fault_value == "drop-late";
    if (answer_never_goes_out) {
        //   把标准输出置成"送不出去"的状态：写进去的字节一个也到不了调用方
        //   （与 $MMDM_CONTROL_PORT_SEND_FAULT 用注入的错误码造"送不出去"同一族）。
        std::cout.setstate(std::ios_base::badbit);
    }
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    for (const std::string& line : mmdm::render_data_dirs(dirs)) {
        std::cout << line << "\n";
    }
    std::string why;
    if (!the_answer_went_out(&why)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                    "data dirs: the answer could not be written to stdout (" + why +
                                        "); nothing was done")
                  << "\n";
        std::cerr.flush();
        return mmdm::exit_code_refused();
    }
    if (answer_breaks_after_the_first_line) std::cout.setstate(std::ios_base::badbit);
    if (!dirs.error.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "data dirs: " + dirs.error) << "\n";
        return mmdm::exit_code_refused();
    }
    std::string error;
    if (!mmdm::ensure_data_dirs(dirs, &error)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "data dirs: " + error) << "\n";
        return mmdm::exit_code_refused();
    }
    std::cout << "[OK] data dirs are usable: " << dirs.root << "\n";
    if (!the_answer_went_out(&why)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                    "data dirs: the answer's last line could not be written to stdout (" +
                                        why + "); the data dirs were created")
                  << "\n";
        std::cerr.flush();
        return mmdm::exit_code_refused();
    }
    return mmdm::exit_code_judged(true);
}

int main(int argc, char** argv) {
    //   第一句就是它：读注册表的每一条路（含 --help 与 --api-json 与 -b）都排在装完之后，于是
    //   "这一版有什么"只有一个答案，而不再是"哪个目标文件恰好没被裁掉"。
    mmdm::install_the_operators_or_stop();
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.empty()) {
        print_usage(std::cout);
        return mmdm::exit_code_judged(true);
    }
    const std::string& first = args[0];
    if (first == "--help" || first == "-h" || first == "help") {
        // 这里直接拒绝 —— 与"未知全局选项"同一处理。
        if (args.size() > 2) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "unexpected argument after '" + first + " " + args[1] + "': " + args[2] +
                                            " (--help takes at most one operator name; an extra argument would be "
                                            "silently ignored, so it is rejected)")
                      << "\n";
            return mmdm::exit_code_refused();
        }
        if (args.size() >= 2) {
            const mmdm::Operator* op = mmdm::Registry::instance().find(args[1]);
            if (op == nullptr) {
                std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown operator: " + args[1]) << "\n";
                return mmdm::exit_code_refused();
            }
            print_operator_help(std::cout, *op);
            return mmdm::exit_code_judged(true);
        }
        print_usage(std::cout);
        return mmdm::exit_code_judged(true);
    }
    if (first == "--version" || first == "-V") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--version takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return run_operator_command("version", mmdm::Params{});
    }
    // 机器可读的那一份（注册表的唯一出口；帮助与包里那份文档都从它渲染）。
    //   只读注册表：与 --help / --version / --python-info 同族，不执行任何算子，也不写任何文件。
    if (first == "--api-json") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--api-json takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        std::cout << mmdm::api_json_text();
        std::cout.flush();
        return mmdm::exit_code_judged(true);
    }
    if (first == "--python-info") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--python-info takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return mmdm::print_python_info(std::cout, std::cerr);
    }
    if (first == "--data-dir") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--data-dir takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return run_data_dir_command();
    }
    //   宿主的生死是**命令行自己的入口**（起会话 / 让它退 / 宿主自己那一条内部手势），
    //   **不做成算子** —— 进了算子注册表，它就会出现在窗口菜单、控制台与 mcp 里（Story 19）。
    //   这里的解析与拒绝都在 cli/session_host.cpp 那一处。
    if (first == "--session") {
        return mmdm::run_session_gesture(std::vector<std::string>(args.begin() + 1, args.end()));
    }
    if (first == "-b" || first == "--batch") {
        return run_batch(args);
    }
    if (!first.empty() && first[0] == '-') {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown global option: " + first) << "\n";
        return mmdm::exit_code_refused();
    }
    if (args.size() == 2 && (args[1] == "--help" || args[1] == "-h")) {
        if (const mmdm::Operator* op = mmdm::Registry::instance().find(first); op != nullptr) {
            print_operator_help(std::cout, *op);
            return mmdm::exit_code_judged(true);
        }
    }
    mmdm::Params params;
    std::string err;
    //   谁的名字、收不收值 —— 问注册表（未知算子在这里是 nullptr，于是解析仍按 --key value 读，
    //   随后那条"unknown operator"的拒绝照旧由 run_operator 给）。
    if (!parse_params(args, 1, mmdm::Registry::instance().find(first), params, err)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, err) << "\n";
        return mmdm::exit_code_refused();
    }
    return run_operator_command(first, params);
}
