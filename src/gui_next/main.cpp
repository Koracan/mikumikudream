#include "gui_next/window.h"

#include "gui_next/call_entry.h"
#include "gui_next/operator_table.h"
#include "gui_next/picture_probe.h"
#include "gui_next/probes.h"
#include "gui_next/script_entry.h"
#include "gui_next/smoke.h"

#include "host/api_document.h"
#include "operators/answer.h"

#include <QtCore/QSize>

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif

namespace {

//   This front end has no names yet: it is opened, asked for its table, or refused. The sentence says which of those
//   two a caller wanted, so a mistyped flag is not mistaken for a missing feature.
int no_such_name(const std::string &name) {
    std::fprintf(stderr,
                 "[FAIL] mmdm_gui_next: there is no name '%s' in this front end; the flags are --help, --version,"
                 " --api-json, --self-test, --smoke-test, --call and --picture; nothing was done\n",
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

//   A picture's canvas is the caller's number, written as WxH: a caller that compares two runs' bytes has to name the
//   same pair for both. Anything that is not two whole positive numbers is refused rather than guessed at.
QSize the_canvas_named(const std::string &text) {
    const std::size_t across = text.find('x');
    if (across == std::string::npos || across == 0 || across + 1 >= text.size())
        return QSize();
    const std::string width = text.substr(0, across);
    const std::string height = text.substr(across + 1);
    char *end = nullptr;
    const long the_width = std::strtol(width.c_str(), &end, 10);
    if (end == nullptr || *end != '\0' || the_width <= 0)
        return QSize();
    const long the_height = std::strtol(height.c_str(), &end, 10);
    if (end == nullptr || *end != '\0' || the_height <= 0)
        return QSize();
    return QSize(static_cast<int>(the_width), static_cast<int>(the_height));
}

int a_canvas_that_is_not_a_pair(const std::string &text) {
    std::fprintf(
        stderr, "[FAIL] --canvas takes one pair of positive pixels written WxH, and this one is %s; nothing was done\n",
        text.empty() ? "missing" : ("'" + text + "'").c_str());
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
               "  mmdm_gui_next --self-test    one plain window, measured (can this machine draw at all)\n"
               "  mmdm_gui_next --smoke-test   the whole window scene, every key item checked by name\n"
               "  mmdm_gui_next --call NAME [k=v ...]  one call of this window, answered as text\n"
               "  mmdm_gui_next --picture PATH [--canvas WxH] [-- NAME k=v ...]...\n"
               "                               one beat of this window drawn into a PNG (the calls it is given run"
               " first; --canvas names the pair the file is written at, and without it the file is the pair the"
               " viewport draws at)\n"
               "  mmdm_gui_next python <script.py> [-- args...]  one Python file on this window's session\n"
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
    if (first == "python")
        return mmdm::gui::run_a_script(argc, argv, std::vector<std::string>(args.begin() + 1, args.end()));
    if (first == "--api-json") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return print_the_api_json();
    }
    if (first == "--self-test") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return mmdm::gui::the_self_test(argc, argv);
    }
    if (first == "--call") {
        if (args.size() < 2)
            return no_such_name(std::string());
        const std::string name = args[1];
        const std::vector<std::string> pairs(args.begin() + 2, args.end());
        return mmdm::gui::the_one_call(argc, argv, name, pairs);
    }
    if (first == "--smoke-test") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return mmdm::gui::the_smoke_test(argc, argv);
    }
    if (first == "--picture") {
        if (args.size() < 2)
            return no_such_name(first);
        //   The calls are written as groups: each group after a '--' is one call, its first word the name and the
        //   rest the name=value pairs of that call. A word outside a group names nothing and is refused.
        std::vector<std::vector<std::string>> calls;
        std::size_t from = 2;
        QSize canvas;
        if (from < args.size() && args[from] == "--canvas") {
            if (from + 1 >= args.size())
                return a_canvas_that_is_not_a_pair(std::string());
            canvas = the_canvas_named(args[from + 1]);
            if (canvas.isEmpty())
                return a_canvas_that_is_not_a_pair(args[from + 1]);
            from += 2;
        }
        for (std::size_t at = from; at < args.size(); at++) {
            if (args[at] == "--") {
                calls.emplace_back();
                continue;
            }
            if (calls.empty()) {
                std::fprintf(stderr,
                             "[FAIL] --picture takes its calls after a '--' (each '--' starts one call: the name and"
                             " then its name=value pairs), and this one came before any: %s; nothing was done\n",
                             args[at].c_str());
                std::fflush(stderr);
                return mmdm::operators::kRefused;
            }
            calls.back().push_back(args[at]);
        }
        return mmdm::gui::the_picture_written(argc, argv, args[1], canvas, calls);
    }
    return no_such_name(first);
}
