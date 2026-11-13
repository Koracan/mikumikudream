#include <QtCore/QByteArray>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"
#include "gpu_render/gpu_frame.h"
#include "gpu_render/offscreen_frame.h"
#include "gui/control_port.h"
#include "gui/python_command.h"
#include "gui/session_executor.h"
#include "gui/usage_text.h"
#include "registration/registration.h"
#include "report/digest.h"

#include "gui/main_internal.h"
#include "session/offscreen_session.h"

using namespace mmdm::gui::main_detail;

namespace {

const char *const kTheOneName = "python";

int no_such_name(const std::string &name) {
    std::fprintf(stderr,
                 "[FAIL] mmdm_gui: there is no name '%s' in this front end; it has one, '%s', and"
                 " 'mmdm_gui --help' says what it takes; nothing was done\n",
                 name.c_str(), kTheOneName);
    std::fflush(stderr);
    return mmdm::exit_code_refused();
}

int no_such_flag(const std::string &name) {
    std::fprintf(stderr,
                 "[FAIL] mmdm_gui: this front end takes no flag named '%s' (the flags are --help, --version,"
                 " --port, --no-port and --api-json; its one name is '%s', and 'mmdm_gui --help' says what it"
                 " takes); nothing was done\n",
                 name.c_str(), kTheOneName);
    std::fflush(stderr);
    return mmdm::exit_code_refused();
}

int a_flag_that_takes_nothing_else(const std::string &flag, const std::string &surplus) {
    std::fprintf(stderr,
                 "[FAIL] %s takes no argument, and this one was given: %s (an argument it does not take would be"
                 " silently ignored, so it is refused); nothing was done\n",
                 flag.c_str(), surplus.c_str());
    std::fflush(stderr);
    return mmdm::exit_code_refused();
}

//  帮助只有一个名字可选：那张表已经不在了，唯一的那个子命令就是这一行。
int print_help(const std::vector<std::string> &args) {
    for (std::size_t i = 1; i < args.size(); ++i) {
        if (i == 1 && args[i] == kTheOneName)
            continue;
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui --help: there is no name '%s' in this front end; it has one, '%s', and"
                     " 'mmdm_gui --help' says what it takes; nothing was done\n",
                     args[i].c_str(), kTheOneName);
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    std::fputs(mmdm::gui::usage_text().c_str(), stdout);
    std::fflush(stdout);
    return mmdm::exit_code_judged(true);
}

bool is_the_port_request(const std::string &arg) {
    return arg == "--port" || arg == "--no-port" || arg.compare(0, 7, "--port=") == 0;
}

}

int main(int argc, char **argv) {
    mmdm::install_the_operators_or_stop();
    //   离屏那一帧的设备由这一版宿主持有，渲染器表是函数表、挂不住它：这一跑把那一格交给 gpu 那条画法。
    mmdm::gui::set_the_offscreen_frame_provider(
        [] { return mmdm::gui::offscreen_frame_of(mmdm::session::the_offscreen_session()); });
    const std::vector<std::string> args(argv + 1, argv + argc);

    if (args.empty())
        return runWindow(argc, argv, mmdm::gui::ControlPortRequest{});

    const std::string &first = args.front();
    if (first == kTheOneName)
        return mmdm::gui::runPythonCommand(args, argc, argv);
    if (first == "--help" || first == "-h")
        return print_help(args);
    const bool one_flag = args.size() == 1;
    if (first == "--version" || first == "-v") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return printVersion();
    }
    if (first == "--self-test") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return runSelfTest(argc, argv);
    }
    if (first == "--smoke-test") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        return runSmokeTest(argc, argv);
    }
    if (first == "--api-json") {
        if (!one_flag)
            return a_flag_that_takes_nothing_else(first, args[1]);
        const std::string text = mmdm::api_json_text();
        std::fwrite(text.data(), 1, text.size(), stdout);
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }
    for (const std::string &arg : args) {
        if (!is_the_port_request(arg))
            continue;
        const mmdm::gui::ControlPortRequestParse parsed = mmdm::gui::parse_control_port_request(args);
        if (parsed.refused) {
            std::fprintf(stderr, "%s\n", parsed.message.c_str());
            std::fflush(stderr);
            return parsed.exit_code;
        }
        return runWindow(argc, argv, parsed.request);
    }
    if (!first.empty() && first[0] == '-')
        return no_such_flag(first);
    return no_such_name(first);
}
