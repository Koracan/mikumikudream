#include "gui_next/smoke.h"

#include "gui_next/catalog_check.h"
#include "gui_next/key_widgets.h"
#include "gui_next/platform.h"
#include "gui_next/window.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {

int the_smoke_test(int argc, char **argv) {
    start_on_the_offscreen_platform_unless_one_was_named();
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    QGuiApplication app(argc, argv);

    MainWindow window;
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();
    //   One beat of this window: the clock's own call runs, so a build that cannot reach its device says so here
    //   instead of promising a picture it never drew.
    window.beat_once();
    for (int turn = 0; turn < 5; turn++)
        app.processEvents();

    const CatalogCheck catalog = check_the_catalog();
    std::string report = the_smoke_report(window);
    const std::string catalog_failures = the_catalog_failures(catalog);
    if (!catalog_failures.empty())
        report += (report.empty() ? "" : "\n") + catalog_failures;
    if (!report.empty()) {
        std::fprintf(stderr, "%s\n", report.c_str());
        std::fprintf(stderr, "[FAIL] gui smoke: see the ones named above, one by one (rc=1)\n");
        std::fflush(stderr);
        return operators::kJudgedNo;
    }
    std::printf(
        "[OK] gui smoke: Qt build %s / runtime %s, platform=%s, key widgets=%d/%d (found by name, visible, placed;"
        " size>0 on %d of them), menus=%d (entry counts checked), top-level windows=%d, %s\n",
        QT_VERSION_STR, qVersion(), qPrintable(QGuiApplication::platformName()),
        static_cast<int>(the_key_widgets().size()), static_cast<int>(the_key_widgets().size()),
        the_size_checked_count(), static_cast<int>(the_menus().size()),
        static_cast<int>(QGuiApplication::topLevelWindows().size()), the_catalog_counts(catalog).c_str());
    const std::string dump = the_widget_dump(window);
    std::printf("%s\n", dump.c_str());
    std::fflush(stdout);
    return operators::kJudgedYes;
}

}
}
