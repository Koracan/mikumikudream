#include "gui/window.h"

#include "core/app_paths.h"
#include "core/json_writer.h"
#include "core/text_builder.h"

#include <cstdio>

namespace mmdm {
namespace gui {
namespace {

std::string startup_problem(const ScriptReport &report) {
    if (!report.stderr_text.empty()) {
        std::fprintf(stderr, "%s\n", report.stderr_text.c_str());
        std::fflush(stderr);
    }
    if (the_run_completed(report))
        return {};
    return report.refusal.empty() ? the_last_line_of(report.traceback) : report.refusal;
}

}

void MainWindow::load_actions() {
    const ScriptReport report = interpreter().run_fresh("from mmdm_window import actions\nactions.connect()\n");
    if (const std::string problem = startup_problem(report); !problem.empty())
        command_failed(problem);
}

void MainWindow::load_plugins() {
    const ScriptReport report = interpreter().run_fresh(TextBuilder()
                                                            .literal("import mmdm_plugins\nmmdm_plugins.start(")
                                                            .literal(json::quote(mmdm::program_plugin_directory()))
                                                            .literal(")\n")
                                                            .take());
    if (const std::string problem = startup_problem(report); !problem.empty())
        command_failed(problem);
}

void MainWindow::open_paths(const std::vector<std::string> &paths) {
    if (paths.empty())
        return;
    TextBuilder code;
    code.literal("from mmdm_file import dropped\ndropped.open_paths([");
    for (std::size_t at = 0; at < paths.size(); ++at) {
        if (at != 0)
            code.literal(", ");
        code.text(paths[at]);
    }
    code.literal("])\n");
    const ScriptReport report = interpreter().run_fresh(code.take());
    if (const std::string problem = startup_problem(report); !problem.empty())
        command_failed(problem);
}

}
}
