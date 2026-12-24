import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

import mmdm.text;
#include "gui/window.h"

#include "gui/operator_table.h"
#include "gui/script_entry.h"

#include "host/api_document.h"
#include "mmdm_version.h"
import mmdm.operator_base;
#include "runtime/process_log.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

//   This front end has no option by that name: it is opened, asked for its table, run as a script, or refused. The
//   sentence names the options this run does take, so a word from an older command line is not mistaken for a feature.
int no_such_option(const std::string &name) {
    mmdm::ProcessLog::instance().note_front_problem(
        mmdm::TextBuilder()
            .literal("mmdm_gui: there is no option '")
            .literal(name)
            .literal("' in this front end; the command line is --help, --version, --api-json, python, --port,"
                     " --no-port and file paths; nothing was done")
            .take());
    return mmdm::operators::kRefused;
}

int a_flag_that_takes_nothing_else(const std::string &flag, const std::string &surplus) {
    mmdm::ProcessLog::instance().note_front_problem(
        mmdm::TextBuilder()
            .literal(flag)
            .literal(" takes no argument, and this one was given: ")
            .literal(surplus)
            .literal(" (an argument it does not take would be silently ignored, so it is refused); nothing was done")
            .take());
    return mmdm::operators::kRefused;
}

int print_version() {
    std::printf("mmdm_gui %s (MikuMikuDream)\n", MMDM_VERSION);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

int print_help() {
    std::fputs("mmdm_gui (MikuMikuDream) - the window, built on QML\n"
               "\n"
               "  mmdm_gui --api-json     the operator table, the exit codes and the schema string, as JSON\n"
               "  mmdm_gui python <script.py|-> [-- args...]\n"
               "                          one Python script on this window's session ('-' reads the whole script from\n"
               "                          standard input; the words after '--' are the script's own)\n"
               "  mmdm_gui --version      this program's version\n"
               "  mmdm_gui --help         this text\n"
               "\n"
               "  With no argument at all it opens the window, and while that window is open the control port answers"
               " on the loopback address (config/control-port under the data root turns it off for good).\n"
               "  mmdm_gui --port N       the same window, listening on that port (0 lets the system pick a free"
               " one)\n"
               "  mmdm_gui --no-port      the same window with no port at all for this run\n"
               "  mmdm_gui [path...]      the same window, opening every path it names the way a drop opens one\n"
               "\n"
               "  Everything else this window can do is a name in its operator table: read it with --api-json, and"
               " call it from a script.\n",
               stdout);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

int print_api_json() {
    const std::string text = mmdm::api_json_text(MMDM_VERSION);
    std::fwrite(text.data(), 1, text.size(), stdout);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

}

int main(int argc, char **argv) {
    using mmdm::ProcessLog;
    mmdm::gui::install_operators();
    const std::vector<std::string> args(argv + 1, argv + argc);
    const bool script_mode = !args.empty() && args.front() == "python";
    const bool window_mode = !script_mode && (args.empty() || args.front() == "--port" || args.front() == "--no-port" ||
                                              args.front().empty() || args.front()[0] != '-');
    const bool lifecycle = window_mode || script_mode;
    if (lifecycle) {
        ProcessLog &log = ProcessLog::instance();
        log.set_terminal(window_mode ? mmdm::LogTerminal::Stdout : mmdm::LogTerminal::Stderr);
        log.begin();
        log.note_process_started("mmdm_gui", MMDM_VERSION);
    }
    const int code = [&]() -> int {
        if (args.empty())
            return mmdm::gui::window_runs(argc, argv);
        const std::string &first = args.front();
        const bool one_flag = args.size() == 1;
        if (first == "--port" || first == "--no-port")
            return mmdm::gui::window_runs(argc, argv);
        if (first == "--help" || first == "-h")
            return print_help();
        if (first == "--version" || first == "-v") {
            if (!one_flag)
                return a_flag_that_takes_nothing_else(first, args[1]);
            return print_version();
        }
        if (first == "python")
            return mmdm::gui::run_a_script(argc, argv, std::vector<std::string>(args.begin() + 1, args.end()));
        if (first == "--api-json") {
            if (!one_flag)
                return a_flag_that_takes_nothing_else(first, args[1]);
            return print_api_json();
        }
        if (!first.empty() && first[0] == '-')
            return no_such_option(first);
        return mmdm::gui::window_runs(argc, argv);
    }();
    if (lifecycle) {
        ProcessLog &log = ProcessLog::instance();
        log.note_process_ended("mmdm_gui", code);
        log.end();
    }
    return code;
}
