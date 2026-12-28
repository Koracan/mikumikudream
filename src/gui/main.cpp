import cli11;
import mmdm.clifront;
import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

import mmdm.text;
#include "gui/window.h"

#include "gui/operator_table.h"
#include "gui/script_entry.h"

#include "mmdm_version.h"
import mmdm.operator_base;
import mmdm.runtime;

#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

namespace {

std::string version_text() {
    std::string text("mmdm_gui ");
    text.append(MMDM_VERSION);
    text.append(" (MikuMikuDream)");
    return text;
}

std::string gui_footer() {
    return "With no argument at all it opens the window, and while that window is open the control port answers on the "
           "loopback address (config/control-port under the data root turns it off for good).\n"
           "Everything else this window can do is a name in its operator table: call it from a script.\n";
}

}

int main(int argc, char **argv) {
    using mmdm::ProcessLog;
    mmdm::gui::install_operators();
    const std::vector<std::string> args(argv + 1, argv + argc);
    const mmdm::clifront::SplitLine line = mmdm::clifront::split_at_separator(args);
    CLI::App app;
    mmdm::clifront::configure(app, "mmdm_gui", "mmdm_gui (MikuMikuDream) - the window, built on QML", version_text());
    std::string script;
    CLI::App *python = mmdm::clifront::add_script_command(
        app, "python",
        "one Python script on this window's session ('-' reads the whole script from standard input; the words after "
        "'--' are the script's own)",
        script);
    bool no_port = false;
    int port = 0;
    CLI::Option *port_option =
        app.add_option("--port", port, "the same window, listening on that port (0 lets the system pick a free one)")
            ->check(CLI::Range(0, 65535));
    CLI::Option *no_port_option =
        app.add_flag("--no-port", no_port, "the same window with no port at all for this run");
    port_option->excludes(no_port_option);
    no_port_option->excludes(port_option);
    python->excludes(port_option);
    python->excludes(no_port_option);
    std::vector<std::string> paths;
    app.add_option("path", paths, "the same window, opening every path it names the way a drop opens one")
        ->expected(-1);
    app.footer(gui_footer());

    const mmdm::clifront::ParseResult parsed = mmdm::clifront::parse(app, line.before);
    if (parsed.outcome == mmdm::clifront::Outcome::Help || parsed.outcome == mmdm::clifront::Outcome::Version) {
        std::cout << parsed.text << "\n";
        std::cout.flush();
        return mmdm::operators::kJudgedYes;
    }
    if (parsed.outcome == mmdm::clifront::Outcome::Refused) {
        ProcessLog::instance().note_front_problem(mmdm::clifront::refusal_text("mmdm_gui", parsed.text));
        return mmdm::operators::kRefused;
    }

    const bool script_mode = python->parsed();
    ProcessLog &log = ProcessLog::instance();
    log.set_terminal(script_mode ? mmdm::LogTerminal::Stderr : mmdm::LogTerminal::Stdout);
    log.begin();
    log.note_process_started("mmdm_gui", MMDM_VERSION);
    int code = mmdm::operators::kJudgedYes;
    if (script_mode) {
        code = mmdm::gui::run_a_script(argc, argv, script, line.after);
    } else {
        mmdm::gui::WindowWish wish;
        wish.given = port_option->count() > 0;
        wish.none = no_port;
        wish.port = port;
        wish.paths = paths;
        wish.paths.insert(wish.paths.end(), line.after.begin(), line.after.end());
        code = mmdm::gui::window_runs(argc, argv, wish);
    }
    log.note_process_ended("mmdm_gui", code);
    log.end();
    return code;
}
