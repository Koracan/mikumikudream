#include "gui/window.h"

#include "gui/language.h"

#include "core/app_paths.h"
#include "core/text_builder.h"

#include "io/data_sink_text.h"
#include "operators/answer.h"
#include "operators/scope.h"

#include <cstdio>
#include <memory>
#include <string>

namespace mmdm {
namespace gui {

//   One call of this window: the answer's typed values are written into a sink this scope owns, and what is left of
//   them is the text the panels and the last answer hand on. The window learns no key of any answer that way.
operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer) {
    return call(name, params, answer, nullptr);
}

operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer, std::string *values) {
    io::TextSink sink;
    const operators::CallStatus status = host_.call(name, params, answer, &sink);
    last_answer_command_ = name;
    last_answer_text_ = sink.take();
    if (values != nullptr)
        *values = last_answer_text_;
    if (!answer.ok && !answer.error.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", answer.error.c_str());
        std::fflush(stderr);
    }
    return status;
}

std::unique_ptr<operators::Scope> MainWindow::open_a_scope() { return host_.open_a_scope(); }

void MainWindow::command_failed(const std::string &line) {
    say(mmdm::gui::tr("toast.problem.command_line").arg(QString::fromStdString(line)).toStdString(),
        ToastKind::Failure);
}

ScriptInterpreter &MainWindow::interpreter() {
    if (interpreter_ == nullptr)
        interpreter_ = std::make_unique<ScriptInterpreter>();
    return *interpreter_;
}

std::string MainWindow::run_console_line(const std::string &code) {
    if (ConsolePanel *panel = console())
        panel->echo(QString::fromStdString(code));
    std::string said;
    {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        const ScriptReport report = interpreter().push(code);
        //   A line typed into the console owns a layer of its own, so a line that did not finish puts that layer back;
        //   the same line run from inside a script joins the script's layer and leaves the verdict to the script. A line
        //   the console is still collecting ran nothing, so its layer lands nothing either way.
        if (scope != nullptr && !report.more && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
        if (ConsolePanel *panel = console())
            panel->set_pending(report.more, report.more ? interpreter().pending_indent() : std::string());
        if (!report.more && !(report.text.empty() && report.traceback.empty()))
            said = text_of_a_report(report);
    }
    if (ConsolePanel *panel = console(); panel != nullptr && !said.empty())
        panel->append(QString::fromStdString(said));
    return said;
}

//   A time view gesture's script is a module of this program's own script tree, run by name on the search path that
//   tree publishes: the file the name stands for is what a missing one is said by, and nothing here spells a path of
//   its own.
bool MainWindow::run_time_script(const std::string &module) {
    const std::string path = mmdm::program_module_file(module);
    ScriptReport report;
    const bool missing = !mmdm::file_exists(path);
    if (missing) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = TextBuilder()
                             .literal("the time view's gesture script is not beside this program (")
                             .literal(path)
                             .literal("), so the gesture was answered and nothing acted on it")
                             .take();
        report.text = report.refusal;
    } else {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        report = interpreter().run_module(module);
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
    }
    if (report.refused || !report.ran || report.exit_code != operators::kJudgedYes) {
        const std::string said = text_of_a_report(report);
        std::fprintf(stderr, "[FAIL] %s\n", said.c_str());
        std::fflush(stderr);
        //   The script's own sentence is a foreign one, so it goes inside a translated frame as data; a missing script
        //   is this window's own sentence and says so whole.
        say(missing
                ? mmdm::gui::tr("toast.problem.gesture_script_missing").arg(QString::fromStdString(path)).toStdString()
                : mmdm::gui::tr("toast.problem.gesture_failed").arg(QString::fromStdString(said)).toStdString(),
            ToastKind::Failure);
    }
    return !report.refused && report.ran && report.exit_code == operators::kJudgedYes;
}

void MainWindow::run_time_gesture() { (void)run_time_script("mmdm_view.time_view_gesture"); }

bool MainWindow::select_all_keys() { return run_time_script("mmdm_view.time_view_select_all"); }

//   The IK switch's own scripts, modules of this program's script tree like the gesture's: on and off write this
//   frame's record and none takes it out, and all three read the chain and the frame off the session's own reading. A
//   script that is not there, or that did not land, says its one sentence on the panel the cells were clicked on, like
//   every other refusal that panel's cells earn.
void MainWindow::run_ik_script(const std::string &module) {
    const std::string path = mmdm::program_module_file(module);
    ScriptReport report;
    if (!mmdm::file_exists(path)) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = TextBuilder()
                             .literal("the IK switch script is not beside this program (")
                             .literal(path)
                             .literal("), so nothing was written")
                             .take();
        report.text = report.refusal;
    } else {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        report = interpreter().run_module(module);
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
    }
    const bool landed = !report.refused && report.ran && report.exit_code == operators::kJudgedYes;
    //   The panel prints one sentence, so a script that crashed hands it the line the crash is named by; the whole
    //   traceback stays in this run's log, which is where a person reads why. A landed click clears that sentence.
    std::string line;
    if (!landed) {
        line = report.refusal.empty() ? the_last_line_of(report.traceback) : report.refusal;
        if (line.empty())
            line = text_of_a_report(report);
    }
    if (properties_ != nullptr)
        properties_->show_problem(line);
    if (landed)
        return;
    std::fprintf(stderr, "[FAIL] %s\n", text_of_a_report(report).c_str());
    std::fflush(stderr);
}

void MainWindow::ik_switch_on() { run_ik_script("mmdm_ik.ik_switch_on"); }

void MainWindow::ik_switch_off() { run_ik_script("mmdm_ik.ik_switch_off"); }

void MainWindow::ik_switch_clear() { run_ik_script("mmdm_ik.ik_switch_clear"); }

}
}
