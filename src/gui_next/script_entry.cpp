#include "gui_next/script_entry.h"

#include "gui_next/platform.h"
#include "gui_next/window.h"

#include "host/python_script.h"
#include "operators/answer.h"
#include "operators/door.h"

#include <QtGui/QGuiApplication>

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

int run_a_script(int argc, char **argv, const std::vector<std::string> &args) {
    const ScriptArguments named = the_script_this_line_names(args);
    if (!named.problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s; nothing was done\n", named.problem.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    QGuiApplication app(argc, argv);
    MainWindow window;
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();
    //   One script is one outermost scope: the calls it makes land on this window's session and the checkpoint is
    //   pushed once when it closes, exactly as a click of this window does.
    const operators::OperatorDoor::ScriptScope the_scope = window.host().open_a_script_scope();
    return run_python_script(named.script, named.script_args);
}

}
}
