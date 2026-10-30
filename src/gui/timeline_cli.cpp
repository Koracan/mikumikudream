#include "gui/timeline_cli.h"
#include "core/env.h"

#include "cli/embedded_python.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/time_view.h"
#include "io/json_writer.h"

#include <QtCore/QByteArray>
#include <QtCore/QDir>
#include <QtCore/QEventLoop>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QCheckBox>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QToolButton>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

bool parse_int_arg(const std::string &text, long long *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_float_arg(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

void settle(QApplication &app) {
    for (int round = 0; round < 8; round++)
        app.processEvents(QEventLoop::AllEvents, 50);
}

void print_beat_schedule() {
    constexpr int kOrdinals = 30;
    std::printf("[BEAT] nominal_period_ns=%lld interval_ms=%s ordinals=0..%d anchor_ns=0\n",
                static_cast<long long>(kBeatPeriodNs), nominal_beat_period_ms_text().c_str(), kOrdinals);
    std::string dues;
    for (int ordinal = 0; ordinal <= kOrdinals; ordinal++) {
        if (ordinal != 0)
            dues += ",";
        dues += std::to_string(beat_due_ns(0, ordinal));
    }
    std::printf("[BEAT] due_ns=%s\n", dues.c_str());
}

bool refuse(std::string *message, std::string text) {
    *message = std::move(text);
    return false;
}

}

bool timeline_args_from_entry(const std::string &entry, const EntryArgs &parsed, TimelineArgs *args,
                              std::string *message) {
    if (entry == "timeline_window") {
        args->mode = TimelineMode::Window;
    } else if (entry == "timeline_probe") {
        args->mode = TimelineMode::Probe;
    } else if (entry == "python") {
        //  脚本入口自己由窗口那一份“一份脚本 + 一扇真窗口”的实现跑；这里读的是它带来的会话来源那一组参数。
    } else {
        return refuse(message, "[FAIL] '" + entry + "' is not one of the timeline entries; nothing was done");
    }

    TimelineRequest &request = args->request;

    if (parsed.has("model"))
        args->files.model = parsed.value("model");
    if (parsed.has("motion"))
        args->files.motion = parsed.value("motion");
    if (parsed.has("project-load"))
        request.project_load_path = parsed.value("project-load");
    if (parsed.has("profile"))
        request.profile = parsed.value("profile");
    if (parsed.has("ik-graph"))
        request.ik_graph_path = parsed.value("ik-graph");
    if (parsed.has("no-frame-cache"))
        request.frame_cache = false;
    if (parsed.has("preview")) {
        const std::string text = parsed.value("preview");
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return refuse(message, "[FAIL] entry '" + entry + "' needs --preview " + kPreviewExport + " or " +
                                       kPreviewRealTime + " (the two starting points of the world), got '" + text +
                                       "'; nothing was done");
        }
        request.preview = text;
    } else if (entry == "python") {
        request.preview.clear();
    }

    if (parsed.has("start") || parsed.has("end") || parsed.has("substeps")) {
        for (const char *const name : {"start", "end", "substeps"}) {
            const std::string flag = std::string("--") + name;
            if (!parsed.has(name))
                continue;
            const std::string text = parsed.value(name);
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                return refuse(message, "[FAIL] entry '" + entry + "' needs a decimal integer after " + flag +
                                           ", got '" + text + "'; nothing was done");
            }
            if (flag == "--substeps") {
                if (number < 1 || number > 1024) {
                    return refuse(message, "[FAIL] entry '" + entry + "' needs --substeps in [1, 1024], got '" + text +
                                               "'; nothing was done");
                }
                request.substeps = static_cast<int>(number);
                continue;
            }
            if (number < 0) {
                return refuse(message, "[FAIL] entry '" + entry + "' does not take a negative " + flag +
                                           " (the timeline counts whole frames), got '" + text + "'; nothing was done");
            }
            if (flag == "--start") {
                request.start_frame = static_cast<int>(number);
            } else {
                request.end_frame = static_cast<int>(number);
                //   点了名的末尾是这一份会话的一格事实：装动作不许把它推走。
                request.end_pinned = true;
            }
        }
    }
    if (parsed.has("frame")) {
        const std::string text = parsed.value("frame");
        long long number = 0;
        if (!parse_int_arg(text, &number) || number < 0) {
            return refuse(message, "[FAIL] entry '" + entry +
                                       "' needs --frame as a non-negative decimal integer, got '" + text +
                                       "'; nothing was done");
        }
        args->frame_hint = static_cast<int>(number);
        args->frame_given = true;
    }
    if (parsed.has("camera-aspect")) {
        const std::string text = parsed.value("camera-aspect");
        float aspect = 0.0f;
        if (!parse_float_arg(text, &aspect) || !(aspect > 0.0f)) {
            return refuse(message, "[FAIL] entry '" + entry +
                                       "' needs --camera-aspect as a number > 0 (width over height, for "
                                       "example 1.6), got '" +
                                       text + "': a bad aspect is never clamped silently; nothing was done");
        }
        request.camera_aspect = aspect;
    }

    if (parsed.has("scrub")) {
        const std::string text = parsed.value("scrub");
        std::size_t begin = 0;
        while (begin <= text.size()) {
            const std::size_t comma = text.find(',', begin);
            const std::string piece =
                text.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin);
            long long frame = 0;
            if (!parse_int_arg(piece, &frame) || frame < 0) {
                return refuse(message, "[FAIL] entry '" + entry +
                                           "' needs --scrub as non-negative decimal frames, comma separated "
                                           "(for example 0,1,2,30); got '" +
                                           piece + "'; nothing was done");
            }
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Scrub;
            step.first = static_cast<FrameIndex>(frame);
            step.last = step.first;
            request.steps.push_back(step);
            if (comma == std::string::npos)
                break;
            begin = comma + 1;
        }
    }
    if (parsed.has("shot")) {
        args->shot_path = QString::fromStdString(parsed.value("shot"));
    }

    if (const char *corrupt = mmdm::environment("MMDM_TIMELINE_CACHE_CORRUPT");
        corrupt != nullptr && *corrupt != '\0') {
        request.cache_corrupt = corrupt;
        if (request.cache_corrupt != "off-by-one") {
            return refuse(message, "[FAIL] entry '" + entry + "' cannot read $MMDM_TIMELINE_CACHE_CORRUPT='" +
                                       request.cache_corrupt + "': only 'off-by-one' is known; nothing was done");
        }
    }
    if (const char *base = mmdm::environment("MMDM_TIMELINE_TIME_BASE"); base != nullptr && *base != '\0') {
        request.time_base = base;
        if (request.time_base != kTimeBaseInteger && request.time_base != kTimeBaseFloat) {
            return refuse(message, std::string("[FAIL] entry '") + entry + "' cannot read $MMDM_TIMELINE_TIME_BASE='" +
                                       request.time_base + "': only '" + kTimeBaseInteger + "' and '" + kTimeBaseFloat +
                                       "' are known; nothing was done");
        }
    }
    if (const char *write = mmdm::environment("MMDM_TIMELINE_WRITE_EDIT"); write != nullptr && *write != '\0') {
        long long frame = 0;
        if (!parse_int_arg(write, &frame) || frame < 0) {
            return refuse(message, std::string("[FAIL] entry '") + entry + "' cannot read $MMDM_TIMELINE_WRITE_EDIT='" +
                                       write +
                                       "': it is the frame at which one key gets written, a non-negative "
                                       "integer; nothing was done");
        }
        request.write_edit_frame = static_cast<int>(frame);
    }

    if (!request.project_load_path.empty()) {
        const char *conflict = nullptr;
        if (!args->files.model.empty())
            conflict = "model";
        else if (!args->files.motion.empty())
            conflict = "motion";
        else if (!request.ik_graph_path.empty())
            conflict = "ik-graph";
        else if (parsed.has("start"))
            conflict = "start";
        else if (parsed.has("end"))
            conflict = "end";
        else if (parsed.has("profile"))
            conflict = "profile";
        else if (parsed.has("substeps"))
            conflict = "substeps";
        else if (parsed.has("camera-aspect"))
            conflict = "camera-aspect";
        else if (parsed.has("no-frame-cache"))
            conflict = "no-frame-cache";
        if (conflict != nullptr) {
            return refuse(message, "[FAIL] entry '" + entry + "' cannot take --" + conflict +
                                       " together with --project-load: every session-source parameter (model / "
                                       "motion / profile / substeps / start / end / ik-graph / frame cache / "
                                       "camera aspect) is inside that project file, and two sources would "
                                       "drift; change the project file instead, or open a session from "
                                       "--model; nothing was done");
        }
    }
    if (request.substeps > 0 && request.profile == "none") {
        return refuse(message, "[FAIL] entry '" + entry +
                                   "' cannot take --substeps with --profile none: without a stepper not one "
                                   "substep runs, so the result is bit for bit the same as leaving --substeps "
                                   "out; give --profile <name|path> or drop --substeps; nothing was done");
    }
    return true;
}

namespace {

struct WidgetLine {
    bool ok = false;
    std::string line;
};

WidgetLine find_named(const QMainWindow &window, const char *name, const char *what) {
    WidgetLine out;
    const QString object_name = QString::fromUtf8(name);
    QObject *found = window.findChild<QObject *>(object_name);
    if (found == nullptr) {
        out.line =
            std::string("[FAIL]   ") + name + " [" + what +
            "]: cannot find this widget by objectName (it was deleted / it was renamed / it is not attached to the window tree?)";
        return out;
    }
    QString extra;
    if (QLabel *label = qobject_cast<QLabel *>(found))
        extra = QString::fromUtf8("text='%1'").arg(label->text());
    if (QToolButton *button = qobject_cast<QToolButton *>(found)) {
        extra = QString::fromUtf8("text='%1'").arg(button->text());
    }
    if (QLineEdit *box = qobject_cast<QLineEdit *>(found))
        extra = QString::fromUtf8("text='%1'").arg(box->text());
    if (QCheckBox *box = qobject_cast<QCheckBox *>(found))
        extra = QString::fromUtf8("text='%1' checked=%2").arg(box->text()).arg(box->isChecked() ? 1 : 0);
    out.ok = true;
    out.line = std::string("[OK]   ") + name + " [" + what + "]: found=1 " + extra.toStdString();
    return out;
}

int run_probe(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    app.processEvents(QEventLoop::AllEvents, 50);

    const QString report = smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(
            stderr,
            "[FAIL] gui timeline probe: the shell smoke test went red first, so the probe means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    TimeView *panel = window.time_view();
    if (panel == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gui timeline probe: no widget with objectName=mmdm_time_view in the main window\n");
        return 1;
    }

    std::unique_ptr<TimelineSession> session;
    std::vector<FrameIndex> script;
    for (const TimelineRequestStep &step : args.request.steps)
        script.push_back(step.first);
    if (script.empty())
        script.push_back(static_cast<FrameIndex>(args.request.start_frame));

    if (!args.files.model.empty() || !args.request.project_load_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!open_and_load(*session, args.request, args.files, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr,
                         "[FAIL] gui timeline probe: the session does not come up (see the naming above, rc=1)\n");
            std::fflush(stderr);
            return 1;
        }
        const TimelineRun &meta = session->meta();
        //   探针把面板挂在自己的会话上，而窗口手里也有一份会话（程序一起来就有一份空工程）：
        //   把窗口那一刻的代数写进面板，窗口自己的 sync 就不会把面板抢回它的会话上。
        panel->attach_session(nullptr, session.get(), meta.start_frame, meta.end_frame,
                              static_cast<int>(script.front()), true, window.session().session_generation());
        std::printf("[INFO] gui timeline probe: the session is loaded (instances=%zu frames %d..%d profile=%s "
                    "frame_cache=%s)\n",
                    meta.instances, meta.start_frame, meta.end_frame, meta.profile.c_str(),
                    meta.frame_cache ? "on" : "off");
    } else {
        panel->set_range(args.request.start_frame,
                         args.request.end_frame >= 0 ? args.request.end_frame : args.request.start_frame);
        std::printf(
            "[INFO] gui timeline probe: neither --model nor --project-load => only the widget cursor and the play"
            " logic are judged (the frame number and the time are still real)\n");
    }
    const std::vector<std::pair<std::string, std::string>> widgets = {
        {"mmdm_time_view", "the time view widget (the frame columns, the diamonds and the cursor line)"},
        {TimeView::kPlayName, "the play/pause button"},
        {TimeView::kFrameName, "the frame number box (type a whole frame number and submit it)"},
        {TimeView::kRangeName, "the frame readout (which frame, and the live range)"},
        {TimeView::kTimeName, "the time label (the rational mapping frame number -> seconds)"},
        {TimeView::kFilterName, "the row filter: the 'all rows' button of the three (the 'selected rows' one is"
                                " mmdm_time_view_filter_selected, the 'with keys' one is"
                                " mmdm_time_view_filter_with_keys)"},
        {TimeView::kDataName, "the data line (frame number / cache / the frame's digest and the batch's identity)"},
    };
    int missing = 0;
    for (const auto &entry : widgets) {
        const WidgetLine line = find_named(window, entry.first.c_str(), entry.second.c_str());
        std::printf("%s\n", line.line.c_str());
        if (!line.ok)
            missing++;
    }
    if (missing != 0) {
        std::fprintf(stderr, "[FAIL] gui timeline probe: %d/%zu timeline sub-widgets did not pass (rc=1)\n", missing,
                     widgets.size());
        std::fflush(stderr);
        return 1;
    }

    print_beat_schedule();
    std::printf(
        "[INFO] gui timeline probe: below, step by step, the data ACTUALLY DISPLAYED (each line is what the panel really says"
        " at that step; the expected values are judged by the tests outside, the probe only reports facts)\n");
    std::printf(
        "[STEP] opening (with a session attached the cursor is already scrubbed to the first frame of the script)\n");
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] set_frame(%d)\n", static_cast<int>(script.front()));
    panel->set_frame(static_cast<int>(script.front()));
    std::printf("%s\n", qPrintable(panel->report_line()));
    for (std::size_t i = 1; i < script.size(); i++) {
        std::printf("[STEP] set_frame(%d)\n", static_cast<int>(script[i]));
        panel->set_frame(static_cast<int>(script[i]));
        std::printf("%s\n", qPrintable(panel->report_line()));
    }
    std::printf("[STEP] play()\n");
    panel->play();
    std::printf("%s\n", qPrintable(panel->report_line()));
    for (int tick = 1; tick <= 2; tick++) {
        std::printf("[STEP] tick() #%d\n", tick);
        panel->tick();
        std::printf("%s\n", qPrintable(panel->report_line()));
    }
    std::printf("[STEP] pause()\n");
    panel->pause();
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] tick() (after a pause it must NOT advance)\n");
    panel->tick();
    std::printf("%s\n", qPrintable(panel->report_line()));
    std::printf("[STEP] set_frame(%d) (back to the start)\n", static_cast<int>(script.front()));
    panel->set_frame(static_cast<int>(script.front()));
    std::printf("%s\n", qPrintable(panel->report_line()));

    if (session != nullptr) {
        std::printf("[INFO] gui timeline probe: on the session side evaluation=%lld cache hits=%lld misses=%lld "
                    "rewinds=%lld (the widget only reads the session, it has not a single write path)\n",
                    session->evaluations(), session->cache_hits(), session->cache_misses(), session->rewinds());
    }
    std::printf(
        "[OK] gui timeline probe: the widget half is all present by objectName, cursor / play-pause / scrub have all been exercised (rc=0)\n");
    std::fflush(stdout);
    return 0;
}

int run_window_mode(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    TimeView *panel = window.time_view();
    if (panel == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gui timeline window: no widget with objectName=mmdm_time_view in the main window\n");
        return 1;
    }
    std::unique_ptr<TimelineSession> session;
    if (!args.files.model.empty() || !args.request.project_load_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!open_and_load(*session, args.request, args.files, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr,
                         "[FAIL] gui timeline window: the session does not come up (see the naming above, rc=1)\n");
            std::fflush(stderr);
            return 1;
        }
        for (const std::string &line : session->log())
            std::printf("%s\n", line.c_str());
        const TimelineRun &meta = session->meta();
        const int initial = args.frame_given ? args.frame_hint : meta.start_frame;
        panel->attach_session(nullptr, session.get(), meta.start_frame, meta.end_frame, initial, true,
                              window.session().session_generation());
        std::printf("[INFO] gui timeline window: instances=%zu frames %d..%d profile=%s(%s) substeps=%d\n",
                    meta.instances, meta.start_frame, meta.end_frame, meta.profile.c_str(), meta.profile_origin.c_str(),
                    meta.substeps);
    } else {
        panel->set_range(args.request.start_frame, args.request.start_frame);
        std::printf("[INFO] gui timeline window: neither --model nor --project-load => the cursor only\n");
    }
    window.show();
    settle(app);
    std::printf("%s\n", qPrintable(panel->report_line()));

    if (!args.shot_path.isEmpty()) {
        ScreenshotRequest request;
        request.path = args.shot_path;
        request.width = kDefaultScreenshotWidth;
        request.height = kDefaultScreenshotHeight;
        const ScreenshotOutcome shot = capture_screenshot(window, request);
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
            std::fprintf(
                stderr,
                "[FAIL] gui timeline window: the screenshot failed (the window itself is fine, see the previous line)\n");
            return 1;
        }
        std::printf("%s\n", qPrintable(shot.line));
        std::printf(
            "[INFO] this is not acceptance (acceptance = the timeline_probe entry and the timeline_dump operator): this PNG is only for"
            " checking that the timeline widget looks right.\n");
        std::fflush(stdout);
        return 0;
    }
    std::fflush(stdout);
    return app.exec();
}
}

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv) {
    if (args.mode == TimelineMode::Probe)
        return run_probe(args, argc, argv);
    return run_window_mode(args, argc, argv);
}

}
}
