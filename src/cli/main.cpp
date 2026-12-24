import mmdm.gizmo;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "cli/script_entry.h"
#include "cli/session_gesture.h"

#include "core/path_text.h"
#include "format/project_format.h"
#include "host/api_document.h"
#include "host/python_ops_source.h"
#include "host/python_script.h"
#include "mmdm_version.h"
import mmdm.operator_base;
import mmdm.operators;
#include "runtime/data_dirs.h"
#include "runtime/process_log.h"
#include "runtime/version_text.h"

#include <algorithm>
#include <cstdio>
#include <iostream>
#include <optional>
#include <string>
#include <vector>

namespace {

using mmdm::operators::ExitCode;

void print_exit_codes(std::ostream &os) {
    struct Row {
        const char *name;
        int code;
        const char *meaning;
    };
    const Row rows[] = {
        {"judged_yes", mmdm::operators::kJudgedYes, "it ran and the judgement was yes"},
        {"judged_no", mmdm::operators::kJudgedNo, "it ran, and the judgement was no"},
        {"refused", mmdm::operators::kRefused, "it was refused: nothing was done"},
        {"no_entry", mmdm::operators::kNoSuchName, "this front end has no such name"},
    };
    os << "exit codes:\n";
    for (const Row &row : rows)
        os << "  " << row.code << "  " << row.name << "  " << row.meaning << "\n";
}

void print_usage(std::ostream &os) {
    struct Row {
        const char *spelling;
        const char *what;
        bool portable_only = false;
    };
    const Row rows[] = {
        {"--version", "print the tool version"},
        {"--help", "this page: this command line's own gestures"},
        {"python <script.py|-> [-- args...]", "run a script on a session of its own (a lone '-' reads the script"
                                              " from stdin); its rc is this one"},
        {"pip [args...]", "run the bundled pip in the current data root (wheels only by default)", true},
        {"--python-info", "which CPython runtime this exe will use, and why"},
        {"--api-json", "the table as machine-readable JSON (reads it, runs nothing)"},
        {"--python-stub", "the stub of mmdm.ops as Python source (reads it, runs nothing)"},
        {"--project-schema", "the project document's JSON Schema, as JSON on stdout (reads nothing)"},
        {"--data-dir", "where portable data goes (creates it), and why"},
        {"--session start [--port <n>]", "start a background host; it prints the port and the pid"},
        {"--session stop", "end the background host this data root published, and its file"},
    };
    os << "MikuMikuDream CLI\n\nusage:\n";
    const bool portable = mmdm::resolve_python_runtime().is_portable();
    for (const Row &row : rows) {
        if (!row.portable_only || portable)
            os << "  mmdm " << row.spelling << "  " << row.what << "\n";
    }
    os << "\noperators are not commands: a script is the way to one, and it calls them as mmdm.ops.<name>(**params)\n"
          "(a number in a string takes getattr(mmdm.ops, name)).\n\n";
    print_exit_codes(os);
}

int run_data_dir_gesture() {
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    for (const std::string &line : mmdm::render_data_dirs(dirs))
        std::cout << line << "\n";
    if (!dirs.error.empty()) {
        mmdm::TextBuilder why;
        why.literal("data dirs: ").literal(dirs.error);
        mmdm::ProcessLog::instance().note_front_problem(why.value());
        return mmdm::operators::kRefused;
    }
    std::string error;
    if (!mmdm::ensure_data_dirs(dirs, &error)) {
        mmdm::TextBuilder why;
        why.literal("data dirs: ").literal(error);
        mmdm::ProcessLog::instance().note_front_problem(why.value());
        return mmdm::operators::kRefused;
    }
    std::cout << "[OK] data dirs are usable: " << dirs.root << "\n";
    return mmdm::operators::kJudgedYes;
}

// The old spelling is named here so a person who still types it is told where it went instead of reading a mistyped
// flag for a missing feature.
int old_script_spelling(const std::string &first) {
    const std::string gone = first == "--python" ? std::string("'--python <script.py>'") : "'-b --python <script.py>'";
    mmdm::TextBuilder why;
    why.literal(gone).literal(" is gone: a script runs as 'python <script.py> [-- args...]'");
    mmdm::ProcessLog::instance().note_front_problem(why.value());
    return mmdm::operators::kRefused;
}

int no_such_command(const std::string &first) {
    mmdm::TextBuilder why;
    why.literal("there is no command named '").literal(first).literal("', and no operator with that name either");
    mmdm::ProcessLog::instance().note_front_problem(why.value());
    return mmdm::operators::kRefused;
}

//   no_entry means "this name is an operator and not a gesture": a script is the way to it, so this sentence names it.
int an_operator_is_not_a_command(const std::string &name) {
    mmdm::TextBuilder why;
    why.literal("'").literal(name).literal(
        "' is an operator, not one of this command line's gestures: run it in a script ('python "
        "<script.py>', where mmdm.ops reaches it)");
    mmdm::ProcessLog::instance().note_front_problem(why.value());
    return mmdm::operators::kNoSuchName;
}

int a_flag_that_takes_nothing_else(const std::string &flag, const std::string &surplus) {
    mmdm::TextBuilder why;
    why.literal(flag).literal(" takes no argument, and this one was given: ").literal(surplus);
    mmdm::ProcessLog::instance().note_front_problem(why.value());
    return mmdm::operators::kRefused;
}

int run_command_line(const std::vector<std::string> &args) {
    if (args.empty()) {
        print_usage(std::cout);
        return mmdm::operators::kJudgedYes;
    }
    const std::string &first = args[0];
    const bool one_flag = args.size() == 1;
    if (first == "--help" || first == "-h" || first == "help") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        print_usage(std::cout);
        return mmdm::operators::kJudgedYes;
    }
    if (first == "--version" || first == "-V") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        for (const std::string &line : mmdm::version_lines())
            std::cout << line << "\n";
        return mmdm::operators::kJudgedYes;
    }
    if (first == "python")
        return mmdm::cli::run_a_script(std::vector<std::string>(args.begin() + 1, args.end()));
    if (first == "pip") {
        const mmdm::PythonRuntime runtime = mmdm::resolve_python_runtime();
        if (runtime.is_portable())
            return mmdm::run_pip(args, runtime);
    }
    if (first == "--api-json") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        std::cout << mmdm::api_json_text(MMDM_VERSION);
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (first == "--python-stub") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        std::cout << mmdm::python_ops_source(true);
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (first == "--project-schema") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        std::string schema;
        std::string error;
        if (!mmdm::format::project_schema(&schema, &error)) {
            mmdm::TextBuilder why;
            why.literal("project schema: ").literal(error);
            mmdm::ProcessLog::instance().note_front_problem(why.value());
            return mmdm::operators::kRefused;
        }
        std::cout << schema;
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (first == "--python-info") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return mmdm::print_python_info(std::cout, std::cerr);
    }
    if (first == "--data-dir") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return run_data_dir_gesture();
    }
    if (first == "--session")
        return mmdm::cli::run_session_gesture(std::vector<std::string>(args.begin() + 1, args.end()));
    if (first == "-b" || first == "--batch" || first == "--python")
        return old_script_spelling(first);
    if (!first.empty() && first[0] == '-') {
        mmdm::TextBuilder why;
        why.literal("unknown global option: ").literal(first);
        mmdm::ProcessLog::instance().note_front_problem(why.value());
        return mmdm::operators::kRefused;
    }
    if (mmdm::operators::OperatorTable::instance().find(first) != nullptr)
        return an_operator_is_not_a_command(first);
    return no_such_command(first);
}

int mmdm_main(const std::vector<std::string> &args) {
    using mmdm::ProcessLog;
    const bool script = !args.empty() && args.front() == "python";
    const bool served_host = mmdm::cli::this_process_is_the_served_host();
    const bool lifecycle = script || served_host;
    if (lifecycle) {
        ProcessLog &log = ProcessLog::instance();
        log.set_terminal(mmdm::LogTerminal::Stderr);
        log.begin();
        log.note_process_started("mmdm", MMDM_VERSION);
    }
    (void)mmdm::operators::OperatorTable::instance();
    int code = mmdm::operators::kJudgedYes;
    if (const std::optional<int> served = mmdm::cli::serve_the_port_the_environment_hands_over(); served.has_value())
        code = *served;
    else
        code = run_command_line(args);
    if (lifecycle) {
        ProcessLog &log = ProcessLog::instance();
        log.note_process_ended("mmdm", code);
        log.end();
    }
    return code;
}

}

#ifdef _WIN32
int wmain(int argc, wchar_t **argv) {
    std::vector<std::string> args;
    args.reserve(argc - 1);
    for (int i = 1; i < argc; ++i)
        args.push_back(mmdm::to_utf8(argv[i]));
    return mmdm_main(args);
}
#else
int main(int argc, char **argv) {
    const std::vector<std::string> args(argv + 1, argv + argc);
    return mmdm_main(args);
}
#endif
