#include "gui_next/probes.h"

#include "gui_next/language.h"
#include "gui_next/platform.h"
#include "gui_next/window.h"

#include "operators/answer.h"
#include "operators/operator.h"

#include <QtCore/QString>
#include <QtCore/QUrl>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtQml/QQmlApplicationEngine>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>
#include <QtQuickControls2/QQuickStyle>

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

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

//   The judge the old full rewrite left behind: after every call the whole projection is recomputed and compared with the
//   one the window published, so a cell that differs is a cell nobody told the scene about.
std::string a_leak_after(MainWindow &window, const std::string &what) {
    const std::vector<std::string> cells = window.the_unpublished_cells();
    if (cells.empty())
        return std::string();
    std::string names;
    for (const std::string &one : cells)
        names += (names.empty() ? "" : ", ") + one;
    return "[FAIL] gui self-test: after " + what + " this window holds a projection nobody published (" + names +
           "); a cell of the projection has no row in the publish table, or its row never says so";
}

std::string a_call_of_the_walk(MainWindow &window, const char *name, const operators::Params &params) {
    operators::OperatorResult answer;
    (void)window.call(name, params, answer);
    return a_leak_after(window, std::string("the call '") + name + "'");
}

long long the_median_of_the_last(const MainWindow &window, int how_many) {
    std::vector<long long> samples = window.the_publish_samples_us();
    if (static_cast<int>(samples.size()) > how_many)
        samples.erase(samples.begin(), samples.end() - how_many);
    if (samples.empty())
        return 0;
    std::sort(samples.begin(), samples.end());
    return samples[samples.size() / 2];
}

//   The walk: one call at a time through the cells a publish has a row for, and one call that lands nothing the projection
//   holds (the keyboard moving is the scene's own state).
struct WalkStep {
    const char *name;
    operators::Params params;
};

//   The ten calls one scope stands on when the publish is measured: four display switches, four panel switches, the
//   physics switch and one selection, so the one publish that closes the scope has several cells to tell.
const std::vector<WalkStep> &the_ten_cell_scope() {
    static const std::vector<WalkStep> walk = {
        {"render_display", {{"grid", "on"}}},
        {"render_display", {{"axes", "on"}}},
        {"render_display", {{"gizmo", "on"}}},
        {"render_display", {{"overlay", "on"}}},
        {"switch_panel", {{"panel", "console"}, {"on", "on"}}},
        {"switch_panel", {{"panel", "console"}, {"on", "off"}}},
        {"switch_panel", {{"panel", "properties"}, {"on", "off"}}},
        {"switch_panel", {{"panel", "properties"}, {"on", "on"}}},
        {"switch_physics", {{"on", "off"}}},
        {"select_row", {{"row", "camera:0"}, {"mode", "replace"}}},
    };
    return walk;
}

int the_publish_self_test(MainWindow &window) {
    std::string report;
    const long long publishes_at_the_start = window.the_publish_timing().publishes;

    const std::vector<WalkStep> walk = {
        {"refresh_widgets", {}},
        {"select_row", {{"row", "camera:0"}, {"mode", "replace"}}},
        {"set_frame", {{"frame", "0"}}},
        {"render_display", {{"grid", "off"}}},
        {"switch_panel", {{"panel", "console"}, {"on", "on"}}},
        {"switch_panel", {{"panel", "console"}, {"on", "off"}}},
        {"undo", {}},
        {"window_focus", {{"widget", "mmdm_time_view_frame"}}},
    };
    for (const WalkStep &step : walk) {
        const std::string leak = a_call_of_the_walk(window, step.name, step.params);
        if (!leak.empty())
            report += (report.empty() ? "" : "\n") + leak;
    }

    //   One script scope of five calls closes once, so exactly one publish belongs to it.
    const long long before_the_scope = window.the_publish_timing().publishes;
    {
        const operators::OperatorDoor::ScriptScope the_scope = window.host().open_a_script_scope();
        const std::vector<WalkStep> &inside = the_ten_cell_scope();
        for (std::size_t at = 0; at < 5; ++at) {
            operators::OperatorResult answer;
            (void)window.call(inside[at].name, inside[at].params, answer);
        }
    }
    const long long the_scope_published = window.the_publish_timing().publishes - before_the_scope;
    const std::string after_the_scope = a_leak_after(window, "one script scope of five calls");
    if (!after_the_scope.empty())
        report += (report.empty() ? "" : "\n") + after_the_scope;
    if (the_scope_published != 1)
        report += "\n[FAIL] gui self-test: one script scope of five calls published " +
                  std::to_string(the_scope_published) + " times, and one scope closes with exactly one publish";

    //   The clock pushes the world one beat and publishes nothing: three beats must leave the publish count where it was,
    //   and the playhead they moved must already be the published one.
    const long long before_the_beats = window.the_publish_timing().publishes;
    window.beat_once();
    window.beat_once();
    window.beat_once();
    const long long the_beats_published = window.the_publish_timing().publishes - before_the_beats;
    if (the_beats_published != 0)
        report += "\n[FAIL] gui self-test: three beats of the clock published " + std::to_string(the_beats_published) +
                  " times, and the clock does not publish";
    const std::string after_the_beats = a_leak_after(window, "three beats of the clock");
    if (!after_the_beats.empty())
        report += (report.empty() ? "" : "\n") + after_the_beats;

    //   A publish with nothing to say says nothing: the forced one moves the count and no cell at all.
    const MainWindow::PublishTiming before_the_quiet = window.the_publish_timing();
    window.catch_up();
    const MainWindow::PublishTiming after_the_quiet = window.the_publish_timing();
    if (after_the_quiet.notifies != before_the_quiet.notifies)
        report += "\n[FAIL] gui self-test: a publish with nothing to tell told " +
                  std::to_string(after_the_quiet.notifies - before_the_quiet.notifies) + " cells";

    //   What one publish costs, measured three ways: a scope that closes with nothing to say, one that closes with one
    //   cell moved, and one that closes with ten calls' worth of cells behind it. The cost is the cells the projection
    //   holds and the cells that moved, so all three medians are the same order of size.
    for (int turn = 0; turn < 12; ++turn) {
        const operators::OperatorDoor::ScriptScope the_scope = window.host().open_a_script_scope();
    }
    const long long quiet_us = the_median_of_the_last(window, 12);
    for (int turn = 0; turn < 12; ++turn) {
        const operators::OperatorDoor::ScriptScope the_scope = window.host().open_a_script_scope();
        operators::OperatorResult answer;
        operators::Params params;
        params["panel"] = "console";
        params["on"] = turn % 2 == 0 ? "on" : "off";
        (void)window.call("switch_panel", params, answer);
    }
    const long long one_cell_us = the_median_of_the_last(window, 12);
    for (int turn = 0; turn < 12; ++turn) {
        const operators::OperatorDoor::ScriptScope the_scope = window.host().open_a_script_scope();
        for (const WalkStep &step : the_ten_cell_scope()) {
            operators::OperatorResult answer;
            (void)window.call(step.name, step.params, answer);
        }
    }
    const long long ten_cells_us = the_median_of_the_last(window, 12);
    const std::string after_the_phases = a_leak_after(window, "the three measured phases");
    if (!after_the_phases.empty())
        report += (report.empty() ? "" : "\n") + after_the_phases;

    const MainWindow::PublishTiming timing = window.the_publish_timing();
    std::printf("[OK] gui publish: publishes=%lld scopes=%lld notifies=%lld samples=%lld last_us=%lld median_us=%lld"
                " p95_us=%lld (measured as this thread's own CPU time, between the first and the last line of one"
                " publish)\n",
                timing.publishes, timing.scopes, timing.notifies, timing.samples, timing.last_us, timing.median_us,
                timing.p95_us);
    std::printf("[OK] gui publish: quiet_us=%lld one_call_us=%lld ten_calls_us=%lld (a publish costs the cells the"
                " projection holds and the cells that moved, not the number of controls the scene draws)\n",
                quiet_us, one_cell_us, ten_cells_us);
    if (report.empty()) {
        std::printf("[OK] gui self-test: no unpublished difference after %zu calls, one script scope of five calls and"
                    " three beats; a scope closes with one publish and a publish with nothing to say says nothing"
                    " (%lld publishes since this walk began)\n",
                    walk.size(), timing.publishes - publishes_at_the_start);
        std::fflush(stdout);
        return operators::kJudgedYes;
    }
    std::fprintf(stderr, "%s\n", report.c_str());
    std::fflush(stderr);
    return operators::kJudgedNo;
}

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
    //   The second half: the window this front end really draws, one publish at a time, judged by the whole projection.
    int judged = operators::kJudgedYes;
    {
        MainWindow the_window;
        for (int turn = 0; turn < 5; turn++)
            app.processEvents();
        judged = the_publish_self_test(the_window);
    }
    return judged;
}

}
}
