#include "gui_next/smoke.h"

#include "gui_next/api_json.h"
#include "gui_next/key_widgets.h"
#include "gui_next/platform.h"
#include "gui_next/window.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {

int the_smoke_test(int argc, char **argv) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return kRefused;
    }
    QApplication app(argc, argv);

    MainWindow window;
    window.show();
    app.processEvents();

    const std::string report = the_smoke_report(window);
    if (!report.empty()) {
        std::fprintf(stderr, "%s\n", report.c_str());
        std::fprintf(stderr, "[FAIL] gui smoke: see the ones named above, one by one (rc=1)\n");
        std::fflush(stderr);
        return kJudgedNo;
    }
    std::printf(
        "[OK] gui smoke: Qt build %s / runtime %s, platform=%s, window=%dx%d, key widgets=%d/%d (size + visibility"
        " checked on %d of them), menus=%s, top-level widgets=%d\n",
        QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()), window.width(), window.height(),
        static_cast<int>(the_key_widgets().size()), static_cast<int>(the_key_widgets().size()),
        the_size_checked_count(), window.the_menu_titles().c_str(),
        static_cast<int>(QApplication::topLevelWidgets().size()));
    const std::string dump = the_widget_dump(window);
    std::printf("%s\n", dump.c_str());
    std::fflush(stdout);
    return kJudgedYes;
}

}
}
