import cli11;
import mmdm.clifront;
import mmdm.gizmo;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "cli/script_entry.h"
#include "cli/session_gesture.h"

#include "core/path_text.h"
#include "host/python_ops_source.h"
#include "host/python_script.h"
#include "mmdm_version.h"
import mmdm.operator_base;
import mmdm.operators;
import mmdm.runtime;
import mmdm.format;
import mmdm.host;

#include <cstdio>
#include <iostream>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace {

std::string exit_codes_text() {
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
    std::string out = "exit codes:\n";
    for (const Row &row : rows) {
        out.append("  ");
        out.append(std::to_string(row.code));
        out.append("  ");
        out.append(row.name);
        out.append("  ");
        out.append(row.meaning);
        out.push_back('\n');
    }
    return out;
}

std::string version_text() {
    std::string out;
    for (const std::string &line : mmdm::version_lines()) {
        if (!out.empty())
            out.push_back('\n');
        out.append(line);
    }
    return out;
}

std::string cli_footer() {
    std::string out = "operators are not commands: a script is the way to one, and it calls them as mmdm.ops.<name>("
                      "**params)\n(a number in a string takes getattr(mmdm.ops, name)).\n\n";
    out.append(exit_codes_text());
    return out;
}

void note_problem(std::string_view problem) { mmdm::ProcessLog::instance().note_front_problem(problem); }

int run_data_dir_gesture() {
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    for (const std::string &line : mmdm::render_data_dirs(dirs))
        std::cout << line << "\n";
    if (!dirs.error.empty()) {
        mmdm::TextBuilder why;
        why.literal("data dirs: ").literal(dirs.error);
        note_problem(why.value());
        return mmdm::operators::kRefused;
    }
    std::string error;
    if (!mmdm::ensure_data_dirs(dirs, &error)) {
        mmdm::TextBuilder why;
        why.literal("data dirs: ").literal(error);
        note_problem(why.value());
        return mmdm::operators::kRefused;
    }
    std::cout << "[OK] data dirs are usable: " << dirs.root << "\n";
    return mmdm::operators::kJudgedYes;
}

int run_project_schema_gesture() {
    std::string schema;
    std::string error;
    if (!mmdm::format::project_schema(&schema, &error)) {
        mmdm::TextBuilder why;
        why.literal("project schema: ").literal(error);
        note_problem(why.value());
        return mmdm::operators::kRefused;
    }
    std::cout << schema;
    std::cout.flush();
    return mmdm::operators::kJudgedYes;
}

int an_operator_is_not_a_command(const std::string &name) {
    mmdm::TextBuilder why;
    why.literal("'").literal(name).literal(
        "' is an operator, not one of this command line's gestures: run it in a script ('python "
        "<script.py>', where mmdm.ops reaches it)");
    note_problem(why.take());
    return mmdm::operators::kNoSuchName;
}

int refuse_tail(const std::string &command) {
    mmdm::TextBuilder why;
    why.literal("mmdm: ").literal(command).literal(" does not take arguments after '--'; nothing was done");
    note_problem(why.take());
    return mmdm::operators::kRefused;
}

int run_command_line(const std::vector<std::string> &args) {
    const mmdm::PythonRuntime runtime = mmdm::resolve_python_runtime();
    if (!args.empty() && args.front() == "pip") {
        if (runtime.is_portable())
            return mmdm::run_pip(args, runtime);
        note_problem("there is no command named 'pip' in this build");
        return mmdm::operators::kNoSuchName;
    }
    const mmdm::clifront::SplitLine line = mmdm::clifront::split_at_separator(args);
    CLI::App app;
    mmdm::clifront::configure(app, "mmdm", "MikuMikuDream CLI", version_text());
    std::string script;
    CLI::App *python = mmdm::clifront::add_script_command(
        app, "python",
        "run a script on a session of its own (a lone '-' reads the script from stdin); its rc is this one", script);
    CLI::App *data_dir = app.add_subcommand("data-dir", "where portable data goes (creates it), and why");
    CLI::App *python_info = app.add_subcommand("python-info", "which CPython runtime this exe will use, and why");
    if (runtime.is_portable())
        app.add_subcommand("pip",
                           "run the bundled pip against the packages directory (arguments pass straight through)");
    CLI::App *project_schema =
        app.add_subcommand("project-schema", "the project document's JSON Schema, as JSON on stdout (reads nothing)");
    CLI::App *api_json = app.add_subcommand("api-json", "this package's API as machine-readable JSON");
    api_json->group("");
    CLI::App *python_stub = app.add_subcommand("python-stub", "the stub of mmdm.ops");
    python_stub->group("");
    CLI::App *session = app.add_subcommand("session", "the background host this data root publishes");
    session->require_subcommand(1);
    CLI::App *start = session->add_subcommand("start", "start a background host; it prints the port and the pid");
    int port = 0;
    start->add_option("--port", port, "port to listen on (0 lets the system pick a free one)")
        ->check(CLI::Range(0, 65535));
    session->add_subcommand("stop", "end the background host this data root published, and its file");
    app.footer(cli_footer());

    const mmdm::clifront::ParseResult parsed = mmdm::clifront::parse(app, line.before);
    if (parsed.outcome == mmdm::clifront::Outcome::Help || parsed.outcome == mmdm::clifront::Outcome::Version) {
        std::cout << parsed.text << "\n";
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (parsed.outcome == mmdm::clifront::Outcome::Refused) {
        if (!args.empty() && !args.front().empty() && args.front()[0] != '-' &&
            mmdm::operators::OperatorTable::instance().find(args.front()) != nullptr)
            return an_operator_is_not_a_command(args.front());
        note_problem(mmdm::clifront::refusal_text("mmdm", parsed.text));
        return mmdm::operators::kRefused;
    }
    if (python->parsed())
        return mmdm::cli::run_a_script(script, line.after);
    if (data_dir->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("data-dir");
        return run_data_dir_gesture();
    }
    if (python_info->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("python-info");
        return mmdm::print_python_info(std::cout, std::cerr);
    }
    if (project_schema->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("project-schema");
        return run_project_schema_gesture();
    }
    if (api_json->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("api-json");
        std::cout << mmdm::api_json_text(MMDM_VERSION);
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (python_stub->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("python-stub");
        std::cout << mmdm::python_ops_source(true);
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (session->parsed()) {
        if (line.separated && !line.after.empty())
            return refuse_tail("session");
        if (start->parsed())
            return mmdm::cli::run_session_gesture({mmdm::cli::SessionAction::Kind::Start, port});
        return mmdm::cli::run_session_gesture({mmdm::cli::SessionAction::Kind::Stop, 0});
    }
    std::cout << app.help();
    std::cout.flush();
    return mmdm::operators::kJudgedYes;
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
