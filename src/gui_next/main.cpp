#include "gui_next/window.h"

#include "gui_next/operator_table.h"
#include "host/api_document.h"
#include "operators/answer.h"

#include <cstdio>
#include <string>
#include <vector>

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace {

int no_such_name(const std::string &name) {
    std::fprintf(stderr,
                 "[FAIL] mmdm_gui_next: there is no name '%s' in this front end; the flags are --help, --version,"
                 " --api-json, --port and --no-port; nothing was done\n",
                 name.c_str());
    std::fflush(stderr);
    return mmdm::operators::kRefused;
}

int a_flag_that_takes_nothing_else(const std::string &flag, const std::string &surplus) {
    std::fprintf(stderr,
                 "[FAIL] %s takes no argument, and this one was given: %s (an argument it does not take would be"
                 " silently ignored, so it is refused); nothing was done\n",
                 flag.c_str(), surplus.c_str());
    std::fflush(stderr);
    return mmdm::operators::kRefused;
}

int print_the_version() {
    std::printf("mmdm_gui_next %s (MikuMikuDream)\n", MMDM_VERSION);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

int print_the_help() {
    std::fputs("mmdm_gui_next (MikuMikuDream) - the window, built on QML\n"
               "\n"
               "  mmdm_gui_next --api-json     the operator table, the exit codes and the schema string, as JSON\n"
               "  mmdm_gui_next --version      this program's version\n"
               "  mmdm_gui_next --help         this text\n"
               "\n"
               "  With no argument at all it opens the window, and while that window is open the control port answers"
               " on the loopback address (config/control-port under the data root turns it off for good).\n"
               "  mmdm_gui_next --port N       the same window, listening on that port (0 lets the system pick a free"
               " one)\n"
               "  mmdm_gui_next --no-port      the same window with no port at all for this run\n",
               stdout);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

int print_the_api_json() {
    const std::string text = mmdm::the_api_json_text(MMDM_VERSION);
    std::fwrite(text.data(), 1, text.size(), stdout);
    std::fflush(stdout);
    return mmdm::operators::kJudgedYes;
}

}

int main(int argc, char **argv) {
    mmdm::gui::install_the_operators();
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.empty())
        return mmdm::gui::the_window_runs(argc, argv);
    const std::string &first = args.front();
    const bool one_flag = args.size() == 1;
    if (first == "--port" || first == "--no-port")
        return mmdm::gui::the_window_runs(argc, argv);
    if (first == "--help" || first == "-h")
        return print_the_help();
    if (first == "--version" || first == "-v") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return print_the_version();
    }
    if (first == "--api-json") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return print_the_api_json();
    }
    return no_such_name(first);
}
