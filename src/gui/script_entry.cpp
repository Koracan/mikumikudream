import mmdm.gizmo;
import mmdm.operators;
import mmdm.runtime;
import mmdm.session;

import mmdm.text;
#include "gui/script_entry.h"

#include "gui/platform.h"
#include "gui/window.h"

#include "gpu_render/viewport_rhi.h"
#include "host/python_script.h"
import mmdm.operator_base;

#include <QtWidgets/QApplication>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

int run_a_script(int argc, char **argv, const std::string &script, const std::vector<std::string> &script_args) {
    const ScriptArguments named{script, script_args};
    RhiRequest backend;
    std::string backend_problem;
    const bool backend_is_known = backend_this_run_asks_for(&backend, &backend_problem);
    start_on_offscreen_platform_unless_one_was_named(backend_is_known && backend.backend == RhiBackend::Vulkan);
    if (const std::string refusal = platform_refusal(); !refusal.empty()) {
        ProcessLog::instance().note_front_problem(refusal);
        return operators::kRefused;
    }
    QApplication app(argc, argv);
    MainWindow window;
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();
    return window.run_script(named);
}

}
}
