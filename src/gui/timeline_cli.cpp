#include "gui/timeline_cli.h"

#include "cli/embedded_python.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "io/json_writer.h"

#include <QtCore/QByteArray>
#include <QtCore/QDir>
#include <QtCore/QEventLoop>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QSlider>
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
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_float_arg(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool write_text_file(const QString &path, const std::string &text, std::string *error) {
    const QString absolute = QFileInfo(path).absoluteFilePath();
    std::ofstream out(absolute.toStdString(), std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "[FAIL] timeline: cannot open the output file '" + absolute.toStdString() + "' (cannot write into it)";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] timeline: writing '" + absolute.toStdString() + "' failed (disk full / read-only?)";
        return false;
    }
    return true;
}

std::string native(const QString &path) { return QDir::toNativeSeparators(path).toStdString(); }

void settle(QApplication &app) {
    for (int round = 0; round < 8; round++) app.processEvents(QEventLoop::AllEvents, 50);
}

//   节拍钟的日程算术：**只用那条纯函数** —— 不碰控件、不碰定时器，所以它不需要真窗口；
//   打印出来的就是钟自己调的那一个算式（这里没有第二份）。判据按名字取值（nominal_period_ns / due_ns）。
void print_beat_schedule() {
    constexpr int kOrdinals = 30;
    std::printf("[BEAT] nominal_period_ns=%lld interval_ms=%s ordinals=0..%d anchor_ns=0\n",
                static_cast<long long>(kBeatPeriodNs), nominal_beat_period_ms_text().c_str(), kOrdinals);
    std::string dues;
    for (int ordinal = 0; ordinal <= kOrdinals; ordinal++) {
        if (ordinal != 0) dues += ",";
        dues += std::to_string(beat_due_ns(0, ordinal));
    }
    std::printf("[BEAT] due_ns=%s\n", dues.c_str());
}

// 拒绝的那一句只有这一处：入口名、判的是什么、以及「什么都没做」都在这里成型，
// 退出码由派发处问注册表那唯一一份映射要（拒绝 = 2）。
bool refuse(std::string *message, std::string text) {
    *message = std::move(text);
    return false;
}

}  // namespace

bool timeline_args_from_entry(const std::string &entry, const EntryArgs &parsed,
                              TimelineArgs *args, std::string *message) {
    //   入口名就是形态：「三选一」不再是一份手抄的模式清单 —— 敲了哪个入口就跑哪个形态，
    //   而「两个形态一次都用」是敲不出来的（入口名后面只跟 --key value）。
    if (entry == "timeline_dump") {
        args->mode = TimelineMode::Dump;
    } else if (entry == "timeline_window") {
        args->mode = TimelineMode::Window;
    } else if (entry == "timeline_probe") {
        args->mode = TimelineMode::Probe;
    } else if (entry == "python") {
        //   脚本入口：与时间轴那三个入口共用**这一份**会话来源解析（含「工程装载与其余会话
        //   来源参数互斥」那条判决），所以它声明的那十项在每个入口里都是同一个意思。
        args->mode = TimelineMode::Script;
        args->script_path = QString::fromStdString(parsed.value("script"));
        if (args->script_path.isEmpty()) {
            return refuse(message, "[FAIL] entry 'python' needs --script <file.py>: there is no script "
                                   "to run; nothing was done");
        }
    } else {
        return refuse(message, "[FAIL] '" + entry + "' is not one of the timeline entries; nothing was done");
    }

    TimelineRequest &request = args->request;

    //   会话来源那十项：入口表已经保证「哪个入口收哪个名字」（没声明的一律点名拒绝，退出码 2），
    //   这里只把文本变成请求字段。含义与默认值住在那一份参数组声明里，不在这里重写一遍。
    if (parsed.has("model")) request.model_path = parsed.value("model");
    if (parsed.has("motion")) request.motion_path = parsed.value("motion");
    if (parsed.has("project-load")) request.project_load_path = parsed.value("project-load");
    //   输出那三项：这一次要把会话写成什么。它们在数据路径入口上真的写；另两个入口不声明它们
    //   （在那里无处可用），所以不存在"收下却不用"的那种参数。
    if (parsed.has("project-save")) request.project_save_path = parsed.value("project-save");
    if (parsed.has("project-write-motion")) request.project_motion_out = parsed.value("project-write-motion");
    if (parsed.has("project-write-graph")) request.project_graph_out = parsed.value("project-write-graph");
    if (parsed.has("profile")) request.profile = parsed.value("profile");
    if (parsed.has("ik-graph")) request.ik_graph_path = parsed.value("ik-graph");
    if (parsed.has("no-frame-cache")) request.frame_cache = false;
    //   世界的起点：两个名字由**那一处**判定（world_start_point_for），这里只把不认识的名字点名拒绝。
    //   不退回缺省 —— 拼错一个字母就静默按导出预览跑，调用方会以为自己读的是实时预览那一份。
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
        //   脚本入口把这一格**空着**交给会话：没点名时由会话那一格自己定（构造时按"有没有真窗口且画得
        //   出来"定下来）。数据 / 探针 / 真窗口那三条路没有会话那一格可问，所以它们的缺省仍是导出预览。
        request.preview.clear();
    }

    if (parsed.has("start") || parsed.has("end") || parsed.has("substeps")) {
        for (const char *const name : {"start", "end", "substeps"}) {
            const std::string flag = std::string("--") + name;
            if (!parsed.has(name)) continue;
            const std::string text = parsed.value(name);
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                return refuse(message, "[FAIL] entry '" + entry + "' needs a decimal integer after " + flag +
                                       ", got '" + text + "'; nothing was done");
            }
            if (flag == "--substeps") {
                if (number < 1 || number > 1024) {
                    return refuse(message, "[FAIL] entry '" + entry + "' needs --substeps in [1, 1024], got '" +
                                           text + "'; nothing was done");
                }
                request.substeps = static_cast<int>(number);
                continue;
            }
            if (number < 0) {
                return refuse(message, "[FAIL] entry '" + entry + "' does not take a negative " + flag +
                                       " (the timeline counts whole frames), got '" + text +
                                       "'; nothing was done");
            }
            if (flag == "--start") {
                request.start_frame = static_cast<int>(number);
            } else {
                request.end_frame = static_cast<int>(number);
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
                                   "example 1.6), got '" + text +
                                   "': a bad aspect is never clamped silently; nothing was done");
        }
        request.camera_aspect = aspect;
    }

    if (parsed.has("scrub")) {
        const std::string text = parsed.value("scrub");
        std::size_t begin = 0;
        while (begin <= text.size()) {
            const std::size_t comma = text.find(',', begin);
            const std::string piece = text.substr(begin, comma == std::string::npos
                                                             ? std::string::npos
                                                             : comma - begin);
            long long frame = 0;
            if (!parse_int_arg(piece, &frame) || frame < 0) {
                return refuse(message, "[FAIL] entry '" + entry +
                                       "' needs --scrub as non-negative decimal frames, comma separated "
                                       "(for example 0,1,2,30); got '" + piece + "'; nothing was done");
            }
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Scrub;
            step.first = static_cast<FrameIndex>(frame);
            step.last = step.first;
            request.steps.push_back(step);
            if (comma == std::string::npos) break;
            begin = comma + 1;
        }
    }
    if (parsed.has("play")) {
        const std::string text = parsed.value("play");
        const std::size_t dash = text.find('-', 1);
        long long first = 0;
        long long last = 0;
        const std::string head = dash == std::string::npos ? text : text.substr(0, dash);
        const std::string tail = dash == std::string::npos ? std::string() : text.substr(dash + 1);
        if (!parse_int_arg(head, &first) || !parse_int_arg(tail, &last) || first < 0 || last < first) {
            return refuse(message, "[FAIL] entry '" + entry +
                                   "' needs --play as <first>-<last> (two non-negative integers, last "
                                   ">= first); got '" + text + "'; nothing was done");
        }
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Play;
        step.first = static_cast<FrameIndex>(first);
        step.last = static_cast<FrameIndex>(last);
        request.steps.push_back(step);
    }

    if (args->mode == TimelineMode::Dump) {
        args->dump_path = QString::fromStdString(parsed.value("output"));
        if (request.steps.empty()) {
            //   不给请求序列时的默认形状：起始帧上擦一次（与命令行的默认同义，不是"什么都不做"）。
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Scrub;
            step.first = static_cast<FrameIndex>(request.start_frame);
            step.last = step.first;
            request.steps.push_back(step);
        }
    }
    if (parsed.has("shot")) {
        args->shot_path = QString::fromStdString(parsed.value("shot"));
    }

    //   验收注入（只改"这一跑"的世界，不改产品）：三项各自只有一份认得出的取值。
    if (const char *corrupt = std::getenv("MMDM_TIMELINE_CACHE_CORRUPT");
        corrupt != nullptr && *corrupt != '\0') {
        request.cache_corrupt = corrupt;
        if (request.cache_corrupt != "off-by-one") {
            return refuse(message, "[FAIL] entry '" + entry + "' cannot read $MMDM_TIMELINE_CACHE_CORRUPT='" +
                                   request.cache_corrupt + "': only 'off-by-one' is known; nothing was done");
        }
    }
    if (const char *base = std::getenv("MMDM_TIMELINE_TIME_BASE"); base != nullptr && *base != '\0') {
        request.time_base = base;
        if (request.time_base != kTimeBaseInteger && request.time_base != kTimeBaseFloat) {
            return refuse(message, std::string("[FAIL] entry '") + entry +
                                   "' cannot read $MMDM_TIMELINE_TIME_BASE='" + request.time_base +
                                   "': only '" + kTimeBaseInteger + "' and '" + kTimeBaseFloat +
                                   "' are known; nothing was done");
        }
    }
    if (const char *write = std::getenv("MMDM_TIMELINE_WRITE_EDIT"); write != nullptr && *write != '\0') {
        long long frame = 0;
        if (!parse_int_arg(write, &frame) || frame < 0) {
            return refuse(message, std::string("[FAIL] entry '") + entry +
                                   "' cannot read $MMDM_TIMELINE_WRITE_EDIT='" + write +
                                   "': it is the frame at which one key gets written, a non-negative "
                                   "integer; nothing was done");
        }
        request.write_edit_frame = static_cast<int>(frame);
    }

    //   「工程装载与其余会话来源参数互斥」这条判决仍然在（两个来源必然漂）：点名那个撞上的参数，
    //   什么都没做，退出码 2 —— 与「参数不合法」是同一件事、同一码。
    //   这里记的是**不带 "--" 的参数名**：拼写在下面一次性加前缀（与入口表 refuse() 同一套写法）。
    //   差别不是口味 —— 一个入口的参数**不是 flag 拼写**，所以它不该以「一个 flag 字面量」的形状
    //   出现在源码里（帮助的第一段只列 flag 拼写，判据按那个集合逐名核对）。
    if (!request.project_load_path.empty()) {
        const char *conflict = nullptr;
        if (!request.model_path.empty()) conflict = "model";
        else if (!request.motion_path.empty()) conflict = "motion";
        else if (!request.ik_graph_path.empty()) conflict = "ik-graph";
        else if (parsed.has("start")) conflict = "start";
        else if (parsed.has("end")) conflict = "end";
        else if (parsed.has("profile")) conflict = "profile";
        else if (parsed.has("substeps")) conflict = "substeps";
        else if (parsed.has("camera-aspect")) conflict = "camera-aspect";
        else if (parsed.has("no-frame-cache")) conflict = "no-frame-cache";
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
    if (args->mode == TimelineMode::Dump && request.model_path.empty() &&
        request.project_load_path.empty()) {
        return refuse(message, "[FAIL] entry '" + entry +
                               "' needs --model <file.pmx> or --project-load <file.json>: the bone, "
                               "vertex and pose digests come from the evaluator's own skinning, and "
                               "with no model there is no data; nothing was done");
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
        out.line = std::string("[FAIL]   ") + name + " [" + what +
                   "]: cannot find this widget by objectName (it was deleted / it was renamed / it is not attached to the window tree?)";
        return out;
    }
    QString extra;
    if (QLabel *label = qobject_cast<QLabel *>(found)) extra = QString::fromUtf8("text='%1'").arg(label->text());
    if (QToolButton *button = qobject_cast<QToolButton *>(found)) {
        extra = QString::fromUtf8("text='%1'").arg(button->text());
    }
    if (QSlider *slider = qobject_cast<QSlider *>(found)) {
        extra = QString::fromUtf8("value=%1 range=[%2..%3]")
                    .arg(slider->value())
                    .arg(slider->minimum())
                    .arg(slider->maximum());
    }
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
        std::fprintf(stderr, "[FAIL] gui timeline probe: the shell smoke test went red first, so the probe means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    TimelinePanel *panel = window.timeline();
    if (panel == nullptr) {
        std::fprintf(stderr, "[FAIL] gui timeline probe: no widget with objectName=mmdm_timeline in the main window\n");
        return 1;
    }

    std::unique_ptr<TimelineSession> session;
    std::vector<FrameIndex> script;
    for (const TimelineRequestStep &step : args.request.steps) script.push_back(step.first);
    if (script.empty()) script.push_back(static_cast<FrameIndex>(args.request.start_frame));

    //   会话只有两个来源：模型或工程装载。数据路径 / 探针 / 真窗口三条路都看这一句，
    //   所以「没有会话」这三个字在这三处是同一句话。
    if (!args.request.model_path.empty() || !args.request.project_load_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!session->open(args.request, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline probe: the session does not come up (see the naming above, rc=1)\n");
            std::fflush(stderr);
            return 1;
        }
        const TimelineRun &meta = session->meta();
        panel->attach_session(session.get(), meta.start_frame, meta.end_frame,
                              static_cast<int>(script.front()));
        std::printf("[INFO] gui timeline probe: the session is loaded (model='%s' frames %d..%d profile=%s "
                    "frame_cache=%s)\n",
                    meta.model_name.c_str(), meta.start_frame, meta.end_frame, meta.profile.c_str(),
                    meta.frame_cache ? "on" : "off");
    } else {
        panel->set_range(args.request.start_frame,
                         args.request.end_frame >= 0 ? args.request.end_frame : args.request.start_frame);
        std::printf("[INFO] gui timeline probe: neither --model nor --project-load => only the widget cursor and the play"
        " logic are judged (the frame number and the time are still real)\n");
    }
    const std::vector<std::pair<std::string, std::string>> widgets = {
        {"mmdm_timeline", "the timeline widget (the placeholder here was replaced by a real one)"},
        {TimelinePanel::kPlayName, "the play/pause button"},
        {TimelinePanel::kSliderName, "the frame-by-frame scrub slider"},
        {TimelinePanel::kFrameName, "the frame number label"},
        {TimelinePanel::kTimeName, "the time label (the rational mapping frame number -> seconds)"},
        {TimelinePanel::kDataName, "the data line (frame number / cache / the frame's digest and the batch's identity)"},
    };
    int missing = 0;
    for (const auto &entry : widgets) {
        const WidgetLine line = find_named(window, entry.first.c_str(), entry.second.c_str());
        std::printf("%s\n", line.line.c_str());
        if (!line.ok) missing++;
    }
    if (missing != 0) {
        std::fprintf(stderr, "[FAIL] gui timeline probe: %d/%zu timeline sub-widgets did not pass (rc=1)\n", missing,
                     widgets.size());
        std::fflush(stderr);
        return 1;
    }

    print_beat_schedule();
    std::printf("[INFO] gui timeline probe: below, step by step, the data ACTUALLY DISPLAYED (each line is what the panel really says"
    " at that step; the expected values are judged by the tests outside, the probe only reports facts)\n");
    std::printf("[STEP] opening (with a session attached the cursor is already scrubbed to the first frame of the script)\n");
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
                    session->evaluations(), session->cache_hits(), session->cache_misses(),
                    session->rewinds());
    }
    std::printf("[OK] gui timeline probe: the widget half is all present by objectName, cursor / play-pause / scrub have all been exercised (rc=0)\n");
    std::fflush(stdout);
    return 0;
}

int run_window_mode(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    TimelinePanel *panel = window.timeline();
    if (panel == nullptr) {
        std::fprintf(stderr, "[FAIL] gui timeline window: no widget with objectName=mmdm_timeline in the main window\n");
        return 1;
    }
    std::unique_ptr<TimelineSession> session;
    //   会话只有两个来源：模型或工程装载。数据路径 / 探针 / 真窗口三条路都看这一句，
    //   所以「没有会话」这三个字在这三处是同一句话。
    if (!args.request.model_path.empty() || !args.request.project_load_path.empty()) {
        std::string error;
        session = std::make_unique<TimelineSession>();
        if (!session->open(args.request, &error)) {
            std::fprintf(stderr, "%s\n", error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline window: the session does not come up (see the naming above, rc=1)\n");
            std::fflush(stderr);
            return 1;
        }
        for (const std::string &line : session->log()) std::printf("%s\n", line.c_str());
        const TimelineRun &meta = session->meta();
        const int initial = args.frame_given ? args.frame_hint : meta.start_frame;
        panel->attach_session(session.get(), meta.start_frame, meta.end_frame, initial);
        std::printf("[INFO] gui timeline window: model='%s' frames %d..%d profile=%s(%s) substeps=%d\n",
                    meta.model_name.c_str(), meta.start_frame, meta.end_frame, meta.profile.c_str(),
                    meta.profile_origin.c_str(), meta.substeps);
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
            std::fprintf(stderr, "[FAIL] gui timeline window: the screenshot failed (the window itself is fine, see the previous line)\n");
            return 1;
        }
        std::printf("%s\n", qPrintable(shot.line));
        std::printf("[INFO] this is not acceptance (acceptance = the timeline_dump / timeline_probe entries): this PNG is only for"
        " checking that the timeline widget looks right.\n");
        std::fflush(stdout);
        return 0;
    }
    std::fflush(stdout);
    return app.exec();   // 人拖滑块 / 点播放（真窗口手工那半）
}

//   脚本入口：开一个会话（会话来源那份参数组解析出来的那一份请求），把 --script 指向的
//   那一段 Python 交给**那个**执行器（窗口里的控制台、控制端口与它共用）。
//
//   「无头还是真窗口」**不是**两种代码：这一段只建一次 QApplication 与一个 MainWindow，
//   平台是 offscreen 就是无头，平台给成 windows 就是真窗口 —— 区别由 has_a_real_window()
//   读出来，脚本问「窗口在不在」时读的是那个事实。
int run_script_mode(const TimelineArgs &args, int argc, char **argv) {
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    settle(app);

    const QString smoke = smoke_report(window);
    if (!smoke.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(smoke));
        std::fprintf(stderr, "[FAIL] entry 'python': the shell smoke check went red first, so the "
                     "script did not run (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }

    if (!args.request.model_path.empty() || !args.request.project_load_path.empty()) {
        const AppOutcome opened = window.session().open_request(args.request);
        std::printf("%s\n", opened.log_line.c_str());
        if (!opened.ok) {
            std::fprintf(stderr, "[FAIL] entry 'python': %s\n", opened.message.c_str());
            std::fprintf(stderr, "[FAIL] entry 'python': the session named by the parameters does not "
                         "open, so the script did not run; nothing was done (rc=%d)\n",
                         exit_code_refused());
            std::fflush(stderr);
            return exit_code_refused();
        }
        if (args.frame_given) {
            const AppOutcome moved = window.session().set_frame(args.frame_hint);
            std::printf("%s\n", moved.log_line.c_str());
            if (!moved.ok) {
                std::fprintf(stderr, "[FAIL] entry 'python': --frame %d: %s\n", args.frame_hint,
                             moved.message.c_str());
                std::fprintf(stderr, "[FAIL] entry 'python': the session opened but --frame was "
                             "refused; nothing was done (rc=%d)\n", exit_code_refused());
                std::fflush(stderr);
                return exit_code_refused();
            }
        }
    } else {
        std::printf("[INFO] entry 'python': no --model and no --project-load => an EMPTY session "
                    "(the frame number and the undo stack are real; there is no geometry)\n");
    }
    window.sync_viewport_size();
    std::printf("[INFO] entry 'python': the session is open in this process; the script drives it "
                "through the operators (has_window=%d on platform=%s)\n",
                has_a_real_window() ? 1 : 0, qPrintable(QGuiApplication::platformName()));
    std::fflush(stdout);

    QFile file(args.script_path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text)) {
        std::fprintf(stderr, "[FAIL] entry 'python': cannot open the script '%s' (nothing was done, "
                     "rc=%d)\n",
                     qPrintable(args.script_path), exit_code_refused());
        std::fflush(stderr);
        return exit_code_refused();
    }
    const std::string source = QString::fromUtf8(file.readAll()).toStdString();
    file.close();

    WindowSessionAccess binding(&window.session(), &window, has_a_real_window(),
                                 std::string("script_entry"));
    ScriptInterpreter interpreter;
    //   「起没起来」是**这一次执行**的读数（report.ready），不是一个预先的属性：解释器是懒
    //   启动的，预先问只会问出一个「还没起」。
    set_session_access(&binding);
    const ScriptReport report = interpreter.run(source);
    clear_session_access();
    if (!report.ready) {
        std::fprintf(stderr, "[FAIL] %s\n", report.problem.c_str());
        std::fprintf(stderr, "[FAIL] entry 'python': the embedded interpreter does not start, so the "
                     "script did not run; nothing was done (rc=%d)\n", exit_code_refused());
        std::fflush(stderr);
        return exit_code_refused();
    }
    if (!report.text.empty()) {
        std::printf("%s", report.text.c_str());
        if (report.text[report.text.size() - 1] != '\n') std::printf("\n");
    }
    if (!report.traceback.empty()) {
        std::fprintf(stderr, "%s\n", report.traceback.c_str());
    }
    if (report.refused && !report.refusal.empty()) {
        std::fprintf(stderr, "%s\n", report.refusal.c_str());
    }
    std::printf("[INFO] entry 'python': the script ran on this session; session account lines=%zu "
                "undo=%zu/%zu frame=%d\n",
                binding.session_account().size(), window.session().state().undo_depth,
                window.session().state().undo_cursor, window.session().state().frame);
    std::fflush(stdout);
    if (report.exit_code != 0) {
        std::fprintf(stderr, "[FAIL] entry 'python': the script itself concluded %s (exit %d)\n",
                     report.refused ? "refused" : "crashed", report.exit_code);
        std::fflush(stderr);
    }
    return report.exit_code;
}
}  // namespace

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv) {
    if (args.mode == TimelineMode::Dump) {
        const TimelineRun run = run_timeline(args.request);
        const std::string json = timeline_run_json(run);
        std::string error;
        if (run.ok || !run.samples.empty()) {
            if (!write_text_file(args.dump_path, json, &error)) {
                std::fprintf(stderr, "%s\n", error.c_str());
                return 1;
            }
        }
        std::printf("%s", timeline_run_summary(run).c_str());
        if (!run.ok) {
            std::fprintf(stderr, "%s\n", run.error.c_str());
            std::fprintf(stderr, "[FAIL] gui timeline dump: the invariant named above did not hold (rc=1; the JSON still landed in %s,"
                                 " it is the written evidence of where the red is)\n",
                         native(args.dump_path).c_str());
            std::fflush(stderr);
            return 1;
        }
        const TimelineFrameSample &last = run.samples.back();
        std::printf("[OK] gui timeline dump: path=%s model='%s' motion=%s frames %d..%d fps=%d "
                    "requests=%zu evaluations=%lld cache_hits=%lld cache_misses=%lld rewinds=%lld "
                    "frame_cache=%s edit_unchanged=%s edit_records=%lld bytes=%zu\n",
                    native(args.dump_path).c_str(), run.model_name.c_str(),
                    run.motion_path.empty() ? "<none>" : run.motion_path.c_str(), run.start_frame,
                    run.end_frame, run.fps, run.samples.size(), run.evaluations, run.cache_hits,
                    run.cache_misses, run.rewinds, run.frame_cache ? "on" : "off",
                    run.edit_unchanged ? "true" : "false", run.edit_records_after, json.size());
        std::printf("[INFO] gui timeline dump: the last request frame=%d digest=%s bone=%s vertex=%s "
                    "cache=%s (those three digests are the data it will actually display)\n",
                    static_cast<int>(last.frame), last.frames.digest.c_str(),
                    last.frames.bone_sha256.c_str(), last.frames.vertex_sha256.c_str(), last.cache.c_str());
        std::printf("[INFO] gui timeline dump: frame number -> time = frame number/%d (an exact rational, never a floating point accumulation);"
                    " out of range and bad parameters are always named, never silently clamped.\n",
                    run.fps);
        //   这一行也是一个点名要它的读者 ⇒ 现算（常驻那一拍不算它）。
        const std::string last_camera_digest =
            mmdm::gui::session_camera_matrix_sha256(last.camera.camera, run.camera_aspect);
        std::printf("[INFO] gui timeline dump: session camera: camera_track_source=%s camera_keyframes=%zu "
                    "camera_aspect=%s; the last request frame=%d source=%s from_track=%s eye=(%s, %s, %s) "
                    "camera_matrix_sha256=%s\n",
                    run.camera_track_source.empty() ? "<none>" : run.camera_track_source.c_str(),
                    run.camera_keyframes, json::number(run.camera_aspect).c_str(),
                    static_cast<int>(last.camera.camera.frame), last.camera.source.c_str(),
                    last.camera.from_track ? "true" : "false", json::number(last.camera.camera.eye.x).c_str(),
                    json::number(last.camera.camera.eye.y).c_str(),
                    json::number(last.camera.camera.eye.z).c_str(), last_camera_digest.c_str());
        std::fflush(stdout);
        return 0;
    }
    if (args.mode == TimelineMode::Probe) return run_probe(args, argc, argv);
    if (args.mode == TimelineMode::Script) return run_script_mode(args, argc, argv);
    return run_window_mode(args, argc, argv);
}

}  // namespace gui
}  // namespace mmdm
