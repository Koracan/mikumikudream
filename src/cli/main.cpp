// MikuMikuDream CLI：算子的前端。将来 GUI 调的是同一批算子。
// 无头路径只走 Operator::execute（ADR-0007）。
//
// --help 是**唯一用户可见的契约**（ADR-0007：算子表就是契约），所以它必须把注册表里
// 每个算子的参数表**原样渲染出来**（名字 + 值/开关 + 必填/可选 + param.help 文本）。
// 这里**只读注册表**，绝不 execute 任何算子 —— help 不许有副作用。
#include "cli/embedded_python.h"
#include "operators/registry.h"
#include "runtime/data_dirs.h"

#include <algorithm>
#include <iostream>
#include <string>
#include <vector>

namespace {

// 一行一个参数：名字（带 <value> / (flag)）+ required|optional + help 文本。
// 稳定性要求（有测试钉着）：参数顺序 = 注册表顺序；列宽只由本算子内最长的名字决定。
void print_param_list(std::ostream& os, const mmdm::Operator& op, const std::string& indent) {
    std::vector<std::string> tokens;
    tokens.reserve(op.params.size());
    std::size_t width = 0;
    for (const auto& p : op.params) {
        std::string token = "--" + p.name + (p.takes_value ? " <value>" : " (flag)");
        width = std::max(width, token.size());
        tokens.push_back(std::move(token));
    }
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        const mmdm::OperatorParam& p = op.params[i];
        os << indent << tokens[i] << std::string(width - tokens[i].size() + 2, ' ')
           << (p.required ? "required" : "optional");
        if (!p.help.empty()) os << "  " << p.help;
        os << "\n";
    }
}

void print_operator_help(std::ostream& os, const mmdm::Operator& op) {
    os << op.name << ": " << op.summary << "\n";
    os << "\nusage:\n  mmdm " << op.name;
    for (const auto& p : op.params) {
        if (p.required) {
            os << " --" << p.name;
            if (p.takes_value) os << " <value>";
        } else {
            os << " [--" << p.name;
            if (p.takes_value) os << " <value>";
            os << "]";
        }
    }
    os << "\n\nparams:\n";
    if (op.params.empty()) {
        os << "  (none)\n";
        return;
    }
    print_param_list(os, op, "  ");
}

void print_usage(std::ostream& os) {
    os << "MikuMikuDream CLI\n"
          "\n"
          "usage:\n"
          "  mmdm --version                        same as the 'version' operator\n"
          "  mmdm --help [<operator>]              list operators with their full parameter help\n"
          "  mmdm <operator> --help                same as 'mmdm --help <operator>'\n"
          "  mmdm <operator> [--key value ...]     run an operator (pure parameters)\n"
          "  mmdm -b --python script.py [-- args]  batch mode: run a script with the embedded CPython\n"
          "  mmdm --python-info                     which CPython runtime this exe will use, and why\n"
          "  mmdm --data-dir                        where portable data goes (creates it), and why\n"
          "\n"
          "(--help only reads the operator registry; it never executes an operator)\n"
          "\n";
    const auto& registry = mmdm::Registry::instance();
    os << "operators:\n";
    for (const auto& name : registry.names()) {
        const mmdm::Operator* op = registry.find(name);
        os << "  " << name;
        for (const auto& p : op->params) {
            os << " --" << p.name;
            if (p.takes_value) os << " <value>";
        }
        os << "\n        " << op->summary << "\n";
        os << "        params:\n";
        if (op->params.empty()) {
            os << "          (none)\n";
            continue;
        }
        print_param_list(os, *op, "          ");
    }
}

// 解析 <operator> 之后的一串 "--key value" / "--key=value"。
bool parse_params(const std::vector<std::string>& args, std::size_t from,
                  mmdm::Params& out, std::string& err) {
    for (std::size_t i = from; i < args.size(); ++i) {
        const std::string& token = args[i];
        if (token.size() < 3 || token.compare(0, 2, "--") != 0) {
            err = "expected --key value, got: " + token;
            return false;
        }
        std::string key = token.substr(2);
        std::string value;
        const std::size_t eq = key.find('=');
        if (eq != std::string::npos) {
            value = key.substr(eq + 1);
            key = key.substr(0, eq);
        } else {
            if (i + 1 >= args.size() || args[i + 1].compare(0, 2, "--") == 0) {
                err = "missing value for --" + key;
                return false;
            }
            value = args[++i];
        }
        if (key.empty()) {
            err = "empty parameter name";
            return false;
        }
        if (out.count(key) != 0) {
            err = "duplicate parameter --" + key;
            return false;
        }
        out[key] = value;
    }
    return true;
}

// 票 06：命令行前端**不再**自己按算子名字查表。参数表校验与 flag 适用域都由唯一的入口
// mmdm::run_operator() 判定（算子在注册时声明自己的适用域），本函数只把那个判定翻译成
// **退出码**与两路输出：
//
//   rc=2  = 拒绝（**三种**，票 27 把"这个码只有一份定义"钉在这里）：unknown operator /
//           参数表校验没过 / 算子声明它不接受这个 flag 组合；
//   rc=3  = 这个算子没有无头 execute()；
//   rc=0/1 = execute 真的跑过了，rc 跟着**判定**走（rc 不是"跑完了"）。
//
// 拒绝时那行点名信息由入口放进 result.log，这里逐字原样写 stderr（既有测试钉着这段文本，
// 也因为"rc=2 + 点名"是本仓库对"静默忽略"的唯一答复，见 core/flag_scope.h 的纪律）。
// 票 27：Python 前端对同一批拒绝给**同一个码**（拒绝类上的 exit_code，见 embedded_python.cpp），
// 两边的文本都取自入口那一行 —— 本函数只是把同一个数翻译成 rc=2，不是另一处定义。
int run_operator_command(const std::string& name, const mmdm::Params& params) {
    mmdm::OperatorResult result;
    switch (mmdm::run_operator(name, params, result)) {
        case mmdm::RunStatus::UnknownOperator:
            // 票 27：点名文本来自唯一入口（不再在这里拼一份），本前端只翻译成输出与退出码。
            for (const auto& line : result.log) std::cerr << line << "\n";
            std::cerr << mmdm::log_line(mmdm::LogLevel::Info, "run 'mmdm --help' to list operators") << "\n";
            return 2;
        case mmdm::RunStatus::InvalidParams:
        case mmdm::RunStatus::FlagScopeRefused:
            for (const auto& line : result.log) std::cerr << line << "\n";
            return 2;
        case mmdm::RunStatus::NoExecute:
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name + "' has no headless execute()")
                      << "\n";
            return 3;
        case mmdm::RunStatus::Ok:
            break;
    }
    for (const auto& line : result.log) std::cout << line << "\n";
    std::cout.flush();
    return result.ok ? 0 : 1;
}

}  // namespace

// 批处理模式：mmdm -b --python script.py [-- args...]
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
                return 2;
            }
            script = args[++i];
        } else {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown option for -b: " + args[i]) << "\n";
            return 2;
        }
    }
    for (; i < args.size(); ++i) script_args.push_back(args[i]);
    if (script.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "-b requires --python <script.py>") << "\n";
        return 2;
    }
    return mmdm::run_python_script(script, script_args);
}

// 票 05 的判据出口：把「数据会落在哪、为什么」原样打出来，并且**真的把目录建出来**
// （"数据真的落在那儿"这件事要能被判，而不是只看一行声明）。走的是与将来一切写盘路径
// **同一个** resolve_data_dirs()/ensure_data_dirs()，所以这里说的就是那里做的。
// 不可写时的降级（exe 旁 → %LOCALAPPDATA%）由 resolve_data_dirs 决定并给出一条 [WARN]；
// 本函数只负责：打出来、建出来、把"建不出来"变成 rc=2（**不是**崩）。
int run_data_dir_command() {
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    for (const std::string& line : mmdm::render_data_dirs(dirs)) {
        std::cout << line << "\n";
    }
    if (!dirs.error.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "data dirs: " + dirs.error) << "\n";
        return 2;
    }
    std::string error;
    if (!mmdm::ensure_data_dirs(dirs, &error)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "data dirs: " + error) << "\n";
        return 2;
    }
    std::cout << "[OK] data dirs are usable: " << dirs.root << "\n";
    return 0;
}

int main(int argc, char** argv) {
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.empty()) {
        print_usage(std::cout);
        return 0;
    }
    const std::string& first = args[0];
    if (first == "--help" || first == "-h" || first == "help") {
        // 票 23 的同一纪律：--help 之外多出来的参数过去会被**静默丢弃**（"mmdm --help bake junk" 照旧 rc=0）。
        // 这里直接拒绝 —— 与"未知全局选项"同一处理。
        if (args.size() > 2) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "unexpected argument after '" + first + " " + args[1] + "': " + args[2] +
                                            " (--help takes at most one operator name; an extra argument would be "
                                            "silently ignored, so it is rejected)")
                      << "\n";
            return 2;
        }
        // mmdm --help [<operator>]：给了算子名就只渲染它（只读注册表）。
        if (args.size() >= 2) {
            const mmdm::Operator* op = mmdm::Registry::instance().find(args[1]);
            if (op == nullptr) {
                std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown operator: " + args[1]) << "\n";
                return 2;
            }
            print_operator_help(std::cout, *op);
            return 0;
        }
        print_usage(std::cout);
        return 0;
    }
    if (first == "--version" || first == "-V") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--version takes no arguments") << "\n";
            return 2;
        }
        return run_operator_command("version", mmdm::Params{});
    }
    if (first == "--python-info") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--python-info takes no arguments") << "\n";
            return 2;
        }
        return mmdm::print_python_info(std::cout, std::cerr);
    }
    if (first == "--data-dir") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--data-dir takes no arguments") << "\n";
            return 2;
        }
        return run_data_dir_command();
    }
    if (first == "-b" || first == "--batch") {
        return run_batch(args);
    }
    if (!first.empty() && first[0] == '-') {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown global option: " + first) << "\n";
        return 2;
    }
    // mmdm <operator> --help：与该算子的详细帮助等价（同样只读注册表）。
    if (args.size() == 2 && (args[1] == "--help" || args[1] == "-h")) {
        if (const mmdm::Operator* op = mmdm::Registry::instance().find(first); op != nullptr) {
            print_operator_help(std::cout, *op);
            return 0;
        }
    }
    mmdm::Params params;
    std::string err;
    if (!parse_params(args, 1, params, err)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, err) << "\n";
        return 2;
    }
    return run_operator_command(first, params);
}
