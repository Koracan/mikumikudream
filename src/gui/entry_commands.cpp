#include <QtCore/QByteArray>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/platform_plugin.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/time_view.h"
#include "gui/usage_text.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace {
#ifndef MMDM_VERSION
#error "the build of src/gui must define MMDM_VERSION (see src/gui/CMakeLists.txt)"
#endif
const char *const kToolVersion = MMDM_VERSION;

int count_size_checked() {
    int count = 0;
    for (const mmdm::gui::KeyWidget &key : mmdm::gui::key_widgets()) {
        if (key.kind == mmdm::gui::KeyKind::Widget)
            ++count;
    }
    return count;
}
}

namespace mmdm {
namespace gui {
namespace main_detail {
int language_clicks() {
    const QByteArray raw = qgetenv("MMDM_UI_LANG_CLICKS");
    if (raw.isEmpty())
        return 0;
    bool ok = false;
    const int count = raw.toInt(&ok);
    return ok && count > 0 ? count : 0;
}

int printVersion() {
    std::printf("mmdm_gui %s (MikuMikuDream)\n", kToolVersion);
    std::printf("Qt: build %s / runtime %s\n", QT_VERSION_STR, qVersion());
    std::fflush(stdout);
    const bool same = std::strcmp(QT_VERSION_STR, qVersion()) == 0;
    if (!same) {
        std::fprintf(
            stderr,
            "[FAIL] the build-time Qt %s and the run-time Qt %s differ: the headers and the DLL are not the same installation\n",
            QT_VERSION_STR, qVersion());
    }
    return same ? 0 : 1;
}

int runSelfTest(int argc, char **argv) {
    use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);

    QMainWindow window;
    QWidget *central = new QWidget(&window);
    QVBoxLayout *layout = new QVBoxLayout(central);
    QLabel *label = new QLabel(mmdm::gui::i18n::tr("selftest.label"), central);
    label->setObjectName(QString::fromUtf8("mmdm_gui_selftest_label"));
    layout->addWidget(label);
    window.setCentralWidget(central);
    window.setWindowTitle(mmdm::gui::i18n::tr("window.title"));
    window.resize(320, 200);
    window.show();
    app.processEvents();

    std::printf("[OK] gui self-test: Qt build %s / runtime %s, platform=%s, "
                "window=%dx%d, label(visible=%d)=%dx%d, top-level widgets=%lld\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window.width(),
                window.height(), label->isVisible() ? 1 : 0, label->width(), label->height(),
                static_cast<long long>(QApplication::topLevelWidgets().size()));
    std::fflush(stdout);
    return 0;
}

int runSmokeTest(int argc, char **argv) {
    use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    window.show();
    app.processEvents();

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr, "[FAIL] gui smoke: see the ones named above, one by one (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d (size + visibility checked on %d of them), menus=%s, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window.width(),
                window.height(), static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()), count_size_checked(),
                qPrintable(mmdm::gui::menu_titles(window)), static_cast<int>(QApplication::topLevelWidgets().size()));
    std::printf("%s\n", qPrintable(mmdm::gui::widget_dump(window)));
    std::fflush(stdout);
    return 0;
}

int runPythonScript(const std::string &script, const std::vector<std::string> &script_args) {
    use_offscreen_unless_overridden_or_stop();
    int fake_argc = 1;
    char program[] = "mmdm_gui";
    char *fake_argv[] = {program, nullptr};
    QApplication app(fake_argc, fake_argv);

    mmdm::gui::MainWindow window;
    window.show();
    app.processEvents();

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(stderr,
                     "[FAIL] gui --python: the shell smoke test went red first, so the script did not run (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    std::printf(
        "[INFO] gui shell came up headless (%d key widgets all present by objectName); running the script now: %s\n",
        static_cast<int>(mmdm::gui::key_widgets().size()), script.c_str());
    std::fflush(stdout);
    mmdm::SessionAccess *binding = window.console_binding();
    mmdm::set_session_access(binding);
    const unsigned the_scope = binding != nullptr ? binding->begin_a_scope(false) : 0;
    const int code = mmdm::run_python_script(script, script_args);
    if (binding != nullptr)
        binding->end_a_scope(the_scope, false);
    mmdm::clear_session_access();
    return code;
}

int settle_layout(QApplication &app, QWidget &window) {
    const int max_rounds = 8;
    QSize previous;
    for (int round = 1; round <= max_rounds; ++round) {
        app.processEvents(QEventLoop::AllEvents);
        const QSize current = window.size();
        if (current == previous && !current.isEmpty())
            return round;
        previous = current;
    }
    return max_rounds;
}

int runScreenshot(const mmdm::gui::ScreenshotRequest &request, int argc, char **argv) {
    use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    window.resize(request.width, request.height);
    window.show();
    const int rounds = settle_layout(app, window);

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(
            stderr,
            "[FAIL] gui --screenshot: the shell smoke test went red first, so the screenshot means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }

    const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
    if (!shot.ok) {
        std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
        std::fprintf(
            stderr, "[FAIL] gui --screenshot: no product landed (rc=1; the kind of failure is in the previous line)\n");
        std::fflush(stderr);
        return 1;
    }

    std::printf("[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, "
                "key widgets=%d/%d (size + visibility checked on %d of them), menus=%s, top-level widgets=%d\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window.width(),
                window.height(), static_cast<int>(mmdm::gui::key_widgets().size()),
                static_cast<int>(mmdm::gui::key_widgets().size()), count_size_checked(),
                qPrintable(mmdm::gui::menu_titles(window)), static_cast<int>(QApplication::topLevelWidgets().size()));
    std::printf("%s\n", qPrintable(shot.line));
    std::printf(
        "[INFO] this is not acceptance (acceptance = --smoke-test): this PNG is only for checking that it looks right;"
        " %d event rounds were pumped while the layout settled. The pixels differ from machine to machine anyway - nothing is compared and there is no baseline.\n",
        rounds);
    std::fflush(stdout);
    return 0;
}
}
}
}
