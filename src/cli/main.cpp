#include "cli/api_json.h"
#include "host_next/python_script.h"
#include "cli/session_host.h"
#include "cli/temporary_session.h"
#include "core/env.h"
#include "core/file_ops.h"
#include "core/log_line.h"
#include "operators/registry.h"
#include "registration/registration.h"
#include "runtime/data_dirs.h"
#include "runtime/version_text.h"

#include <algorithm>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

namespace {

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

struct UsageRow {
    const char *spelling;
    const char *what;
};

const UsageRow *usage_rows(std::size_t *count) {
    static const UsageRow kRows[] = {
        {"--version", "print the tool version"},
        {"--help", "this page: the command line's own gestures"},
        {"python <script.py> [-- args...]", "run a script in a temporary session; its rc is this one"},
        {"--python-info", "which CPython runtime this exe will use, and why"},
        {"--api-json", "the registry as machine-readable JSON (reads it, runs nothing)"},
        {"--data-dir", "where portable data goes (creates it), and why"},
        {"--session start [--port <n>]", "start a background host; it prints the port and the pid"},
        {"--session stop", "end the background host this data root published, and its file"},
    };
    *count = sizeof(kRows) / sizeof(kRows[0]);
    return kRows;
}

void print_usage(std::ostream &os) {
    std::size_t count = 0;
    const UsageRow *rows = usage_rows(&count);
    std::size_t width = 0;
    for (std::size_t i = 0; i < count; ++i)
        width = std::max(width, std::string(rows[i].spelling).size());
    os << "MikuMikuDream CLI\n"
          "\n"
          "usage:\n";
    for (std::size_t i = 0; i < count; ++i) {
        const std::string spelling = rows[i].spelling;
        os << "  mmdm " << spelling << std::string(width - spelling.size() + 3, ' ') << rows[i].what << "\n";
    }
    os << "\n"
          "operators are not commands: a script is the way to one, and the module it imports has one entry,\n"
          "invoke_operator(name, **params).\n"
          "\n";
    print_exit_codes(os);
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

// 帮助页与算子的答案同形：写完要确认它真的送出去了；送不出去就按拒绝收（rc=2）并点名，
// 不交出「rc=0 + 空页」。那道窗（fault=drop）只开窗口：不改答案、产物字节与退出码。
template <typename Render> mmdm::ExitCode answer_the_help_page(Render render) {
    const char *fault = mmdm::environment("MMDM_OPERATOR_ANSWER_FAULT");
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

// 旧拼法留在这一处只为说清"它没有了、换哪条路"：把它当拼错的参数，来的人会去查 --help 找一个仍然不存在的开关。
mmdm::ExitCode the_old_script_spelling(const std::string &first) {
    const std::string gone = first == "--python" ? std::string("'--python <script.py>'") : "'-b --python <script.py>'";
    std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                gone + " is gone: a script runs as 'mmdm python <script.py> [-- args...]'")
              << "\n";
    return mmdm::exit_code_refused();
}

mmdm::ExitCode no_such_command(const std::string &first) {
    std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                "there is no command named '" + first + "', and no operator with that name either")
              << "\n";
    std::cerr << mmdm::log_line(mmdm::LogLevel::Info, "run 'mmdm --help' to list this command line's own gestures")
              << "\n";
    return mmdm::exit_code_refused();
}

// no_entry 的含义是「这个名字是算子，不是命令行的命令」：脚本是够得到算子的那条路，所以这一句要说出它。
mmdm::ExitCode an_operator_is_not_a_command(const std::string &name) {
    std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                "'" + name +
                                    "' is an operator, not one of this command line's gestures: run it in a"
                                    " script ('mmdm python <script.py>', where mmdm.invoke_operator reaches it)")
              << "\n";
    return mmdm::exit_code_no_entry();
}

}

mmdm::ExitCode run_the_command_line(const std::vector<std::string> &args) {
    if (args.empty()) {
        return answer_the_help_page([]() { print_usage(std::cout); });
    }
    const std::string &first = args[0];
    if (first == "--help" || first == "-h" || first == "help") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail,
                                        "'" + first +
                                            "' takes no arguments: this command line lists its own gestures,"
                                            " and an operator's page is not one of them (its declaration is in"
                                            " --api-json)")
                      << "\n";
            return mmdm::exit_code_refused();
        }
        return answer_the_help_page([]() { print_usage(std::cout); });
    }
    if (first == "--version" || first == "-V") {
        if (args.size() != 1) {
            std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "--version takes no arguments") << "\n";
            return mmdm::exit_code_refused();
        }
        return answer_the_help_page([]() {
            for (const std::string &line : mmdm::version_lines())
                std::cout << line << "\n";
        });
    }
    if (first == "python") {
        return the_status_answered_elsewhere(
            mmdm::run_a_script_in_a_temporary_session(std::vector<std::string>(args.begin() + 1, args.end())));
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
    if (first == "-b" || first == "--batch" || first == "--python") {
        return the_old_script_spelling(first);
    }
    if (!first.empty() && first[0] == '-') {
        std::cerr << mmdm::log_line(mmdm::LogLevel::Fail, "unknown global option: " + first) << "\n";
        return mmdm::exit_code_refused();
    }
    if (mmdm::Registry::instance().find(first) != nullptr) {
        return an_operator_is_not_a_command(first);
    }
    return no_such_command(first);
}

int main(int argc, char **argv) {
    mmdm::install_the_operators_or_stop();
    const std::vector<std::string> args(argv + 1, argv + argc);
    return mmdm::exit_status(run_the_command_line(args));
}
