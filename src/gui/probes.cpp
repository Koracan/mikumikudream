#include "operators_next/answer.h"
#include "gui/probes.h"

#include "gui/language.h"
#include "gui/platform.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>

namespace mmdm {
namespace gui {

int the_self_test(int argc, char **argv) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    QApplication app(argc, argv);

    QMainWindow window;
    QWidget *central = new QWidget(&window);
    QVBoxLayout *layout = new QVBoxLayout(central);
    QLabel *label = new QLabel(tr("selftest.label"), central);
    label->setObjectName(QString::fromUtf8("mmdm_gui_selftest_label"));
    layout->addWidget(label);
    window.setCentralWidget(central);
    window.setWindowTitle(tr("window.title"));
    window.resize(320, 200);
    window.show();
    app.processEvents();

    std::printf("[OK] gui self-test: Qt build %s / runtime %s, platform=%s, window=%dx%d, label(visible=%d)=%dx%d,"
                " top-level widgets=%lld\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window.width(),
                window.height(), label->isVisible() ? 1 : 0, label->width(), label->height(),
                static_cast<long long>(QApplication::topLevelWidgets().size()));
    std::fflush(stdout);
    return operators::kJudgedYes;
}

}
}
