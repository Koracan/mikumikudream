// MikuMikuDream CLI：算子的前端。将来 GUI 调的是同一批算子。
// 无头路径只走 Operator::execute（ADR-0007）。
//
// --help 是**唯一用户可见的契约**（ADR-0007：算子表就是契约），所以它必须把注册表里
// 每个算子的参数表**原样渲染出来**（名字 + 值/开关 + 必填/可选 + param.help 文本）。
// 这里**只读注册表**，绝不 execute 任何算子 —— help 不许有副作用。
#include "cli/embedded_python.h"
#include "operators/registry.h"
#include "report/flag_scope.h"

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

int run_operator(const std::string& name, const mmdm::Params& params) {
    const mmdm::Operator* op = mmdm::Registry::instance().find(name);
    if (op == nullptr) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown operator: " + name) << "\n";
        std::cerr << mmdm::log_line(mmdm::LogLevel::Info, "run 'mmdm --help' to list operators") << "\n";
        return 2;
    }
    // 参数表里没声明的 key 一律拒绝（校验逻辑与 Python 模块共用）
    if (const std::string problem = mmdm::validate_params(*op, params); !problem.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, problem) << "\n";
        return 2;
    }
    // 票 23 / 票 29：操作子无法履行的 flag 不许静默忽略（实测事故：report --verify <m> --h1-mode replay 的
    // rc=0 被读成"H1 replay PASS"，其实 --h1-mode 被丢弃、H1 根本没算）。凡是在这个参数组合下没有意义的
    // flag 一律在这里拦下 -> **rc=2** + 一行点名信息（rc 的语义是判定结果，不是"跑完了"）。
    //
    // 表只有一份（src/report/flag_scope.cpp）：CLI 与能链接到 mmdm_report 的算子（bake）都调它；
    // dump_bones / physics_probe 的守卫只在这里 —— mmdm_eval 不能反向依赖 mmdm_report，而测试缝只有 CLI
    // （plan §7），所以这两条就以 CLI 为准（见 flag_scope.h 的链接方向说明）。
    {
        std::string problem;
        if (name == "report") {
            problem = mmdm::report_flag_scope_error(params);
        } else if (name == "bake") {
            problem = mmdm::bake_flag_scope_error(params);
        } else if (name == "dump_bones") {
            problem = mmdm::dump_bones_flag_scope_error(params);
        } else if (name == "physics_probe") {
            problem = mmdm::physics_probe_flag_scope_error(params);
        }
        if (!problem.empty()) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, problem) << "\n";
            return 2;
        }
    }
    if (!op->execute) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name + "' has no headless execute()") << "\n";
        return 3;
    }
    const mmdm::OperatorResult result = op->execute(params);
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
        return run_operator("version", mmdm::Params{});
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
    return run_operator(first, params);
}
