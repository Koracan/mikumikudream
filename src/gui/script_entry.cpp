#include "gui/script_entry.h"

#include "gui/platform.h"
#include "gui/window.h"

#include "gpu_render/viewport_rhi.h"
#include "host/python_script.h"
#include "operators/answer.h"
#include "operators/scope.h"

#include <QtWidgets/QApplication>

#include <cstdio>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

int run_a_script(int argc, char **argv, const std::vector<std::string> &args) {
    const ScriptArguments named = script_this_line_names(args);
    if (!named.problem.empty()) {
        std::fprintf(stderr, "[FAIL] %s; nothing was done\n", named.problem.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    RhiRequest backend;
    std::string backend_problem;
    const bool backend_is_known = backend_this_run_asks_for(&backend, &backend_problem);
    start_on_offscreen_platform_unless_one_was_named(backend_is_known && backend.backend == RhiBackend::Vulkan);
    if (const std::string refusal = platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    QApplication app(argc, argv);
    MainWindow window;
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();
    //   One script is one scope: the calls it makes land on this window's session and the checkpoint is pushed once
    //   when it closes, exactly as a click of this window does.
    const std::unique_ptr<operators::Scope> scope = window.host().open_a_scope();
    ScriptReport report;
    const int rc = run_python_script(named.script, named.script_args, &report);
    //   The layer is this front end's, so a run that did not finish is its failure: a run that joined somebody else's
    //   layer has no scope here and therefore no verdict to write.
    if (scope != nullptr && !the_run_completed(report))
        scope->it_failed(why_the_run_did_not_complete(report));
    return rc;
}

}
}
