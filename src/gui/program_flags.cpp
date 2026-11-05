#include <QtCore/QByteArray>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>

#include "gui/i18n.h"
#include "gui/platform_plugin.h"
#include "gui/session_executor.h"
#include "gui/shell.h"

#include "gui/main_internal.h"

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
}
}
}
