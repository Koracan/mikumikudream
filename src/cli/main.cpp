#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "cli/session_host.h"
#include "core/file_ops.h"
#include "core/switch.h"
#include "operators/registry.h"
#include "registration/registration.h"
#include "runtime/data_dirs.h"
#include "core/env.h"

#include <algorithm>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

namespace {

void print_param_list(std::ostream &os, const mmdm::Operator &op, const std::string &indent) {
    std::vector<std::string> tokens;
    tokens.reserve(op.params.size());
    std::size_t width = 0;
    std::size_t kind_width = 0;
    for (const auto &p : op.params) {
        std::string token = "--" + p.name + " <value>";
        width = std::max(width, token.size());
        kind_width = std::max(kind_width, std::string(mmdm::param_type_name(p.type)).size());
        tokens.push_back(std::move(token));
    }
    for (std::size_t i = 0; i < op.params.size(); ++i) {
        const mmdm::OperatorParam &p = op.params[i];
        const std::string kind = mmdm::param_type_name(p.type);
        os << indent << tokens[i] << std::string(width - tokens[i].size() + 2, ' ')
           << (p.required ? "required" : "optional") << "  " << kind << std::string(kind_width - kind.size() + 2, ' ');
        if (!p.help.empty())
            os << p.help;
        os << "\n";
    }
}

void print_operator_help(std::ostream &os, const mmdm::Operator &op) {
    os << op.name << ": " << op.summary << "\n";
    os << "\nusage:\n  mmdm " << op.name;
    for (const auto &p : op.params) {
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

void print_exit_codes(std::ostream &os) {
    const std::vector<mmdm::ExitCodeDecl> &rows = mmdm::exit_code_decls();
    std::size_t width = 0;
    for (const mmdm::ExitCodeDecl &row : rows)
        width = std::max(width, row.name.size());
    os << "exit codes:\n";
    for (const mmdm::ExitCodeDecl &row : rows) {
        os << "  " << row.code << "  " << row.name << std::string(width - row.name.size() + 2, ' ') << row.meaning
           << "\n";
    }
}

void print_usage(std::ostream &os) {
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
          "  mmdm --session stop                  end the background host this data root published, and its file\n"
          "\n"
          "(--help only reads the operator registry; it never executes an operator)\n"
          "\n";
    print_exit_codes(os);
    os << "\n"
          "operators:\n";
    const auto &registry = mmdm::Registry::instance();
    for (const auto &name : registry.names()) {
        const mmdm::Operator *op = registry.find(name);
        if (op->declaration.visibility != mmdm::OperatorVisibility::Visible)
            continue;
        os << "  " << name << "\n        " << op->summary << "\n";
    }
}

bool parse_params(const std::vector<std::string> &args, std::size_t from, const mmdm::Operator *op, mmdm::Params &out,
                  std::string &err) {
    for (std::size_t i = from; i < args.size(); ++i) {
        const std::string &token = args[i];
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
        bool a_switch = false;
        bool repeatable = false;
        if (op != nullptr) {
            for (const mmdm::OperatorParam &param : op->params) {
                if (param.name != key)
                    continue;
                a_switch = param.type == mmdm::ParamType::Switch;
                repeatable = param.repeatable;
            }
        }
        if (!value_in_token) {
            const bool next_token_is_a_value = i + 1 < args.size() && args[i + 1].compare(0, 2, "--") != 0;
            if (next_token_is_a_value) {
                value = args[++i];
            } else if (a_switch) {
                value = mmdm::switch_canonical_text(mmdm::Switch::On);
            } else {
                err = "missing value for --" + key;
                return false;
            }
        }
        const auto previous = out.find(key);
        if (previous != out.end()) {
            if (!repeatable) {
                err = "duplicate parameter --" + key;
                return false;
            }
            if (!previous->second.empty())
                previous->second += "\n";
            previous->second += value;
            continue;
        }
        out[key] = value;
    }
    return true;
}

bool the_answer_went_out(std::string *why) {
    std::cout.flush();
    if (std::cout)
        return true;
    const int code = errno;
    *why = std::string("stdout took none of it (errno ") + std::to_string(code) + ": " + mmdm::errno_text(code) +
           "; failbit=" + std::to_string(static_cast<int>(std::cout.fail())) +
           " badbit=" + std::to_string(static_cast<int>(std::cout.bad())) + ")";
    return false;
}

// 三个入口（脚本 / --python-info / 会话手势）在它们自己那一半里问过注册表，回到这里的是一个 int。
// 这一行是 int 变回退出状态的唯一一处：本文件其余的返回路径只有那四个值。
mmdm::ExitCode the_status_answered_elsewhere(int code) { return static_cast<mmdm::ExitCode>(code); }

const char *const kAnswerFaultEnv = "MMDM_OPERATOR_ANSWER_FAULT";

mmdm::ExitCode run_operator_command(const std::string &name, const mmdm::Params &params) {
    const mmdm::Operator *named = mmdm::Registry::instance().find(name);
    if (named != nullptr && mmdm::there_is_no_headless_entry(*named, params)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                    "operator '" + name +
                                        "' has no entry on this front end: it runs through a session, and this"
                                        " command line carries none")
                  << "\n";
        return mmdm::exit_code_no_entry();
    }
    mmdm::OperatorResult result;
    const mmdm::CallStatus status = mmdm::call_the_headless_operator(name, params, result);
    switch (status) {
    case mmdm::CallStatus::UnknownOperator:
        for (const auto &line : result.log)
            std::cerr << line << "\n";
        std::cerr << mmdm::log_line(mmdm::LogLevel::Info, "run 'mmdm --help' to list operators") << "\n";
        break;
    case mmdm::CallStatus::InvalidParams:
    case mmdm::CallStatus::FlagScopeRefused:
    case mmdm::CallStatus::ContextRefused:
        for (const auto &line : result.log)
            std::cerr << line << "\n";
        break;
    case mmdm::CallStatus::Ran:
        if (result.refused) {
            for (const auto &line : result.log)
                std::cerr << line << "\n";
        }
        break;
    }
    if (status == mmdm::CallStatus::Ran && !result.refused) {
        const char *fault = mmdm::environment(kAnswerFaultEnv);
        const std::string fault_value = (fault != nullptr) ? std::string(fault) : std::string();
        if (fault_value == "drop")
            std::cout.setstate(std::ios_base::badbit);
        const std::size_t last = result.log.empty() ? 0 : result.log.size() - 1;
        for (std::size_t i = 0; i < last; i++)
            std::cout << result.log[i] << "\n";
        std::string why;
        if (!the_answer_went_out(&why)) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name +
                                                                  "': the answer could not be written to stdout (" +
                                                                  why + "); it ran, so nothing is undone")
                      << "\n";
            std::cerr.flush();
            return mmdm::exit_code_refused();
        }
        if (fault_value == "drop-late")
            std::cout.setstate(std::ios_base::badbit);
        if (!result.log.empty())
            std::cout << result.log[last] << "\n";
        if (!the_answer_went_out(&why)) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "operator '" + name +
                                                                  "': the answer's last line could not be written to"
                                                                  " stdout (" +
                                                                  why + "); it ran, so nothing is undone")
                      << "\n";
            std::cerr.flush();
            return mmdm::exit_code_refused();
        }
    }
    return mmdm::exit_code_for(status, result);
}

// 帮助页与算子的答案同形：写完要确认它真的送出去了；送不出去就按拒绝收（rc=2）并点名，
// 不交出「rc=0 + 空页」。那道窗（fault=drop）只开窗口：不改答案、产物字节与退出码。
template <typename Render> mmdm::ExitCode answer_the_help_page(Render render) {
    const char *fault = mmdm::environment(kAnswerFaultEnv);
    if (fault != nullptr && std::string(fault) == "drop")
        std::cout.setstate(std::ios_base::badbit);
    render();
    std::string why;
    if (!the_answer_went_out(&why)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                    "the help page could not be written to stdout (" + why + "); nothing was done")
                  << "\n";
        std::cerr.flush();
        return mmdm::exit_code_refused();
    }
    return mmdm::exit_code_judged(true);
}

}

mmdm::ExitCode run_batch(const std::vector<std::string> &args) {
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
    for (; i < args.size(); ++i)
        script_args.push_back(args[i]);
    if (script.empty()) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "-b requires --python <script.py>") << "\n";
        return mmdm::exit_code_refused();
    }
    return the_status_answered_elsewhere(mmdm::run_python_script(script, script_args));
}

mmdm::ExitCode run_data_dir_command() {
    const char *const fault = mmdm::environment("MMDM_DATA_DIR_ANSWER_FAULT");
    const std::string fault_value = (fault != nullptr) ? std::string(fault) : std::string();
    const bool answer_never_goes_out = fault_value == "drop";
    const bool answer_breaks_after_the_first_line = fault_value == "drop-late";
    if (answer_never_goes_out) {
        std::cout.setstate(std::ios_base::badbit);
    }
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    for (const std::string &line : mmdm::render_data_dirs(dirs)) {
        std::cout << line << "\n";
    }
    std::string why;
    if (!the_answer_went_out(&why)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "data dirs: the answer could not be written to stdout (" +
                                                              why + "); nothing was done")
                  << "\n";
        std::cerr.flush();
        return mmdm::exit_code_refused();
    }
    if (answer_breaks_after_the_first_line)
        std::cout.setstate(std::ios_base::badbit);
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
                                    "data dirs: the answer's last line could not be written to stdout (" + why +
                                        "); the data dirs were created")
                  << "\n";
        std::cerr.flush();
        return mmdm::exit_code_refused();
    }
    return mmdm::exit_code_judged(true);
}

mmdm::ExitCode run_the_command_line(const std::vector<std::string> &args) {
    if (args.empty()) {
        return answer_the_help_page([]() { print_usage(std::cout); });
    }
    const std::string &first = args[0];
    if (first == "--help" || first == "-h" || first == "help") {
        if (args.size() > 2) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "unexpected argument after '" + first + " " + args[1] + "': " + args[2] +
                                            " (--help takes at most one operator name; an extra argument would be "
                                            "silently ignored, so it is rejected)")
                      << "\n";
            return mmdm::exit_code_refused();
        }
        if (args.size() >= 2) {
            const mmdm::Operator *op = mmdm::Registry::instance().find(args[1]);
            if (op == nullptr) {
                std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown operator: " + args[1]) << "\n";
                return mmdm::exit_code_refused();
            }
            return answer_the_help_page([op]() { print_operator_help(std::cout, *op); });
        }
        return answer_the_help_page([]() { print_usage(std::cout); });
    }
    if (first == "--version" || first == "-V") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--version takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return run_operator_command("version", mmdm::Params{});
    }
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
        return the_status_answered_elsewhere(mmdm::print_python_info(std::cout, std::cerr));
    }
    if (first == "--data-dir") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--data-dir takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return run_data_dir_command();
    }
    if (first == "--session") {
        return the_status_answered_elsewhere(
            mmdm::run_session_gesture(std::vector<std::string>(args.begin() + 1, args.end())));
    }
    if (first == "-b" || first == "--batch") {
        return run_batch(args);
    }
    if (!first.empty() && first[0] == '-') {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown global option: " + first) << "\n";
        return mmdm::exit_code_refused();
    }
    if (args.size() == 2 && (args[1] == "--help" || args[1] == "-h")) {
        if (const mmdm::Operator *op = mmdm::Registry::instance().find(first); op != nullptr) {
            return answer_the_help_page([op]() { print_operator_help(std::cout, *op); });
        }
    }
    mmdm::Params params;
    std::string err;
    if (!parse_params(args, 1, mmdm::Registry::instance().find(first), params, err)) {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, err) << "\n";
        return mmdm::exit_code_refused();
    }
    return run_operator_command(first, params);
}

int main(int argc, char **argv) {
    mmdm::install_the_operators_or_stop();
    const std::vector<std::string> args(argv + 1, argv + argc);
    return mmdm::exit_status(run_the_command_line(args));
}
