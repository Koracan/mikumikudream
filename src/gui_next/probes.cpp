#include "gui_next/probes.h"

#include "gui_next/language.h"
#include "gui_next/platform.h"

#include "operators/answer.h"

#include <QtCore/QString>
#include <QtCore/QUrl>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtQml/QQmlApplicationEngine>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>
#include <QtQuickControls2/QQuickStyle>

#include <cstdio>

namespace mmdm {
namespace gui {
namespace {

const char *const kTheSelfTestScene = R"(
import QtQuick
import QtQuick.Controls

ApplicationWindow {
    objectName: "mmdm_gui_selftest_window"
    visible: true
    width: 320
    height: 200
    Label {
        objectName: "mmdm_gui_selftest_label"
        anchors.centerIn: parent
        text: "mmdm_gui_next self-test"
    }
}
)";

}

int the_self_test(int argc, char **argv) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    QGuiApplication app(argc, argv);
    QQuickStyle::setStyle("Fusion");

    QQmlApplicationEngine engine;
    engine.loadData(QByteArray(kTheSelfTestScene), QUrl(QStringLiteral("qrc:/selftest.qml")));
    if (engine.rootObjects().isEmpty()) {
        std::fprintf(stderr, "[FAIL] gui self-test: the one window did not load from the executable's own text\n");
        std::fflush(stderr);
        return operators::kRefused;
    }
    QQuickWindow *window = qobject_cast<QQuickWindow *>(engine.rootObjects().front());
    if (window == nullptr) {
        std::fprintf(stderr, "[FAIL] gui self-test: the scene's root is not a window\n");
        std::fflush(stderr);
        return operators::kRefused;
    }
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();

    const QQuickItem *label = window->findChild<QQuickItem *>(QString::fromUtf8("mmdm_gui_selftest_label"));
    if (label == nullptr) {
        std::fprintf(stderr, "[FAIL] gui self-test: the one label is not in the window\n");
        std::fflush(stderr);
        return operators::kRefused;
    }
    std::printf("[OK] gui self-test: Qt build %s / runtime %s, platform=%s, window=%dx%d, label(visible=%d)=%dx%d,"
                " top-level windows=%lld\n",
                QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window->width(),
                window->height(), label->isVisible() ? 1 : 0, static_cast<int>(label->width()),
                static_cast<int>(label->height()), static_cast<long long>(QGuiApplication::topLevelWindows().size()));
    std::fflush(stdout);
    return operators::kJudgedYes;
}

}
}
