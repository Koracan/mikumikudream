#include "gui/window.h"

#include "gui/keymap.h"
#include "gui/language.h"

#include "core/app_paths.h"
#include "core/json_writer.h"
#include "core/text_builder.h"

#include "operators/answer.h"

#include <QtCore/QString>
#include <QtCore/QVariant>
#include <QtQml/QQmlApplicationEngine>
#include <QtQml/QQmlContext>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {
namespace {

//   The commands module ships with the package, one module of the script tree beside the exe: this program imports it,
//   hands it the window it publishes on, and reads back whether it arrived. The path is put in as one literal, so the
//   file it names and the file this text runs cannot drift apart.
std::string commands_import_source(const std::string &path) {
    return TextBuilder()
        .literal("import importlib.util\n"
                 "import sys\n"
                 "from PySide6.QtGui import QGuiApplication\n"
                 "from PySide6.QtQml import QQmlEngine\n"
                 "from PySide6.QtQuick import QQuickWindow\n"
                 "\n"
                 "spec = importlib.util.spec_from_file_location('commands', ")
        .literal(json::quote(path))
        .literal(")\n"
                 "module = importlib.util.module_from_spec(spec)\n"
                 "sys.modules['commands'] = module\n"
                 "spec.loader.exec_module(module)\n"
                 "scene = next((window for window in QGuiApplication.topLevelWindows()\n"
                 "              if isinstance(window, QQuickWindow)), None)\n"
                 "if scene is None:\n"
                 "    raise RuntimeError('the scene has no window to publish the commands object on')\n"
                 "context = QQmlEngine.contextForObject(scene)\n"
                 "context.contextProperty('backend').publish_commands(module.the_commands)\n")
        .take();
}

//   The plugins module is handed the one plugin root this run resolved, so the directory it scans is the one this
//   executable was built to scan.
std::string plugins_import_source(const std::string &root) {
    return TextBuilder()
        .literal("import mmdm_plugins\n"
                 "mmdm_plugins.start(")
        .literal(json::quote(root))
        .literal(")\n")
        .take();
}

}

//   One import, once per run: the module runs inside the embedded interpreter, so a broken one is a failed execution
//   and not a crash, and the window it stands in goes on with the seven rows that module answers for switched off.
void MainWindow::load_commands() {
    const std::string path = mmdm::program_module_file("commands");
    ScriptReport report;
    //   The line stderr and commandsProblem carry is the English contract; the row this window says is the same fact
    //   read out of the catalog in the language this run speaks.
    QString said;
    if (path.empty()) {
        commands_problem_ = "this run cannot get the exe's own directory, so its commands module has no path";
        said = mmdm::gui::tr("toast.problem.commands_no_exe_dir");
    } else if (!file_exists(path)) {
        commands_problem_ = TextBuilder().literal("no commands module is at ").literal(path).take();
        said = mmdm::gui::tr("toast.problem.commands_missing").arg(QString::fromStdString(path));
    } else {
        report = interpreter().run_fresh(commands_import_source(path));
    }
    const bool arrived = the_run_completed(report) && commands_ != nullptr;
    if (commands_problem_.empty() && arrived) {
        commands_ready_ = true;
        emit commands_changed();
        return;
    }
    if (commands_problem_.empty()) {
        const bool published = the_run_completed(report);
        const std::string reason = the_last_line_of(report.traceback);
        commands_problem_ = TextBuilder()
                                .literal("the commands module at ")
                                .literal(path)
                                .literal(published ? " published no object" : " could not be imported: ")
                                .literal(published ? std::string() : reason)
                                .take();
        said = published ? mmdm::gui::tr("toast.problem.commands_no_object").arg(QString::fromStdString(path))
                         : mmdm::gui::tr("toast.problem.commands_import")
                               .arg(QString::fromStdString(path), QString::fromStdString(reason));
    }
    std::fprintf(stderr, "[FAIL] %s\n", commands_problem_.c_str());
    if (!report.stderr_text.empty())
        std::fprintf(stderr, "%s\n", report.stderr_text.c_str());
    std::fflush(stderr);
    say(said.toStdString(), ToastKind::Failure);
    emit commands_changed();
}

//   The plugin host is a module of this program's own script tree: it takes the plugin roots, imports every plugin and
//   publishes the one object the scene reads. A host that does not arrive costs the plugin rows and nothing else.
void MainWindow::load_plugins() {
    const std::string path = mmdm::program_module_file("mmdm_plugins");
    ScriptReport report;
    std::string problem;
    QString said;
    if (!file_exists(path)) {
        problem = TextBuilder().literal("no plugins module is at ").literal(path).take();
        said = mmdm::gui::tr("toast.problem.plugins_missing").arg(QString::fromStdString(path));
    } else {
        report = interpreter().run_fresh(plugins_import_source(mmdm::program_plugin_directory()));
    }
    //   What the host wrote on stderr is a reading of this run and not the answer to one question, so it is printed
    //   whether or not the host arrived: a skipped plugin directory has nowhere else to be said.
    if (!report.stderr_text.empty()) {
        std::fprintf(stderr, "%s\n", report.stderr_text.c_str());
        std::fflush(stderr);
    }
    const bool arrived = report.ran && report.exit_code == operators::kJudgedYes && plugins_ != nullptr;
    if (arrived)
        return;
    if (problem.empty()) {
        const bool published = the_run_completed(report);
        const std::string reason = the_last_line_of(report.traceback);
        problem = TextBuilder()
                      .literal("the plugins module at ")
                      .literal(path)
                      .literal(published ? " published no object" : " could not be imported: ")
                      .literal(published ? std::string() : reason)
                      .take();
        said = published ? mmdm::gui::tr("toast.problem.plugins_no_object").arg(QString::fromStdString(path))
                         : mmdm::gui::tr("toast.problem.plugins_import")
                               .arg(QString::fromStdString(path), QString::fromStdString(reason));
    }
    std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
    std::fflush(stderr);
    say(said.toStdString(), ToastKind::Failure);
}

void MainWindow::publish_commands(QObject *commands) {
    commands_ = commands;
    if (engine_ != nullptr)
        engine_->rootContext()->setContextProperty(QString::fromUtf8("commands"), commands);
}

void MainWindow::plugin_status(const QString &text) { say(text.toStdString(), ToastKind::Info); }

void MainWindow::publish_plugins(QObject *plugins) {
    plugins_ = plugins;
    if (engine_ != nullptr)
        engine_->rootContext()->setContextProperty(QString::fromUtf8("plugins"), plugins);
}

//   The language pass ends on the plugin rows: the window's own menus are rewritten first, so a plugin row is told after
//   the pass that would overwrite a row named like one of the window's.
void MainWindow::retranslate_plugins() {
    if (plugins_ != nullptr)
        QMetaObject::invokeMethod(plugins_, "retranslate");
}

}
}
