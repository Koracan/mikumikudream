// MikuMikuDream CLI：算子的前端。将来 GUI 调的是同一批算子。
// 无头路径只走 Operator::execute（ADR-0007）。
#include "cli/embedded_python.h"
#include "operators/registry.h"

#include <iostream>
#include <string>
#include <vector>

namespace {

void print_usage(std::ostream& os) {
    os << "MikuMikuDream CLI\n"
          "\n"
          "usage:\n"
          "  mmdm --version                        same as the 'version' operator\n"
          "  mmdm --help\n"
          "  mmdm <operator> [--key value ...]     run an operator (pure parameters)\n"
          "  mmdm -b --python script.py [-- args]  batch mode: run a script with the embedded CPython\n"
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
    mmdm::Params params;
    std::string err;
    if (!parse_params(args, 1, params, err)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, err) << "\n";
        return 2;
    }
    return run_operator(first, params);
}
