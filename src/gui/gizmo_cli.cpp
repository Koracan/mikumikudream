#include "gui/gizmo_cli.h"

#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/viewport_rhi.h"
#include "io/json_writer.h"
#include "gui/digest_sources.h"   // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "operators/registry.h"   // exit_code_refused()：拒绝 = 2 只有那一份定义

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QThread>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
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
    std::ofstream out(path.toStdString(), std::ios::binary | std::ios::trunc);
    if (!out) {
        *error = "[FAIL] gizmo: cannot open the output file '" + path.toStdString() + "' (cannot write into it)";
        return false;
    }
    out.write(text.data(), static_cast<std::streamsize>(text.size()));
    out.flush();
    if (!out) {
        *error = "[FAIL] gizmo: writing '" + path.toStdString() + "' failed (disk full / read-only?)";
        return false;
    }
    return true;
}

std::string op_result_line(int index, const GizmoOpResult &result, const std::string &tag) {
    if (!result.ok) {
        return tag + "op " + std::to_string(index) + " " + result.kind + ": " + result.error;
    }
    const std::string pick_text =
        (result.picked && !result.source.empty())
            ? ("bone #" + std::to_string(result.bone) + " '" + result.bone_name + "' via " + result.source +
               " t=" + json::number(result.t))
            : (result.bone >= 0 ? ("bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'")
                                : std::string("miss"));
    std::string line = tag + "op " + std::to_string(index) + " " + result.kind + ": " + pick_text;
    if (!result.transform_sha256.empty()) {
        line += " transform_sha256=" + result.transform_sha256;
    }
    if (result.edit.attempted) {
        line += " edit[operator=" + result.edit.operator_name +
                " found=" + (result.edit.operator_found ? "1" : "0") +
                " status=" + result.edit.status +
                " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + "]";
    }
    return line;
}

struct Comparison {
    bool same = false;
    std::string difference;
};

Comparison compare_op_results(const GizmoOpResult &left, const GizmoOpResult &right) {
    Comparison comparison;
    const auto differ = [&](const std::string &field, const std::string &a, const std::string &b) {
        comparison.difference = field + ": widget=" + a + " headless=" + b;
        return comparison;
    };
    if (left.kind != right.kind) return differ("kind", left.kind, right.kind);
    if (left.ok != right.ok) return differ("ok", left.ok ? "1" : "0", right.ok ? "1" : "0");
    if (left.picked != right.picked) return differ("picked", left.picked ? "1" : "0", right.picked ? "1" : "0");
    if (left.bone != right.bone)
        return differ("bone", std::to_string(left.bone), std::to_string(right.bone));
    if (left.source != right.source) return differ("source", left.source, right.source);
    if (left.t != right.t) return differ("t", json::number(left.t), json::number(right.t));
    if (left.transform_sha256 != right.transform_sha256)
        return differ("transform_sha256", left.transform_sha256, right.transform_sha256);
    if (left.edit.status != right.edit.status)
        return differ("edit.status", left.edit.status, right.edit.status);
    if (left.edit.operator_found != right.edit.operator_found)
        return differ("edit.operator_found", left.edit.operator_found ? "1" : "0",
                      right.edit.operator_found ? "1" : "0");
    if (left.edit.wrote_edit != right.edit.wrote_edit)
        return differ("edit.wrote_edit", left.edit.wrote_edit ? "1" : "0",
                      right.edit.wrote_edit ? "1" : "0");
    if (left.edit.before_sha256 != right.edit.before_sha256)
        return differ("edit.before_sha256", left.edit.before_sha256, right.edit.before_sha256);
    if (left.edit.after_sha256 != right.edit.after_sha256)
        return differ("edit.after_sha256", left.edit.after_sha256, right.edit.after_sha256);
    comparison.same = true;
    return comparison;
}

void settle_layout(QApplication &app, QWidget &window) {
    QSize previous;
    for (int round = 0; round < 8; round++) {
        app.processEvents(QEventLoop::AllEvents);
        const QSize current = window.size();
        if (current == previous && !current.isEmpty()) return;
        previous = current;
    }
}

}  // namespace

namespace {

//   入口名**就是**这一族的形态（不再有"模式开关"那个概念）：三个入口一份声明，形态由名字给定。
bool gizmo_mode_for(const std::string &name, GizmoMode *mode) {
    if (name == "gizmo_dump") { *mode = GizmoMode::Dump; return true; }
    if (name == "gizmo_probe") { *mode = GizmoMode::Probe; return true; }
    if (name == "gizmo_window") { *mode = GizmoMode::Window; return true; }
    return false;
}

//   数据路径那几个 op（会话级、没有鼠标那一路）—— 探针与真窗口两条路都不接它们。
bool is_data_path_op(const GizmoOp &op) {
    return op.kind == GizmoOp::Kind::Scrub || op.kind == GizmoOp::Kind::SetKey ||
           op.kind == GizmoOp::Kind::DeleteKey || op.kind == GizmoOp::Kind::KeyPose ||
           op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo;
}

}  // namespace

bool gizmo_request_from(const Entry &entry, const EntryArgs &args, GizmoArgs *out, std::string *message) {
    *out = GizmoArgs();
    out->requested = true;
    if (!gizmo_mode_for(entry.name, &out->mode)) {
        *message = "[FAIL] entry '" + entry.name + "' is not one of the gizmo entries; nothing was done";
        return false;
    }
    const auto refuse = [&](const std::string &detail) {
        *message = "[FAIL] entry '" + entry.name + "' " + detail + "; nothing was done";
        return false;
    };
    out->session.frame = 0;
    bool frame_given = false;
    std::vector<std::string> op_texts;   // 与 session.ops 同一个下标：点名要念出那一条原文

    for (const auto &given : args.params) {
        const std::string &name = given.first;
        const std::string &text = given.second;
        if (name == "op") {
            GizmoOp op;
            std::string why;
            if (!parse_gizmo_op(text, &op, &why)) {
                //   语法文本不是第二份手抄：报错里印的那一段与入口参数表里的是同一个函数的产物。
                return refuse("--op " + text + ": " + why + " (syntax: " + gizmo_op_syntax_text() + ")");
            }
            op_texts.push_back(text);
            out->session.ops.push_back(op);
            continue;
        }
        if (name == "output") {
            out->dump_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (name == "ik-graph-out") {
            out->ik_graph_out = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (name == "shot") {
            out->shot_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (name == "shot-before") {
            out->shot_before_path = QString::fromLocal8Bit(text.c_str());
            continue;
        }
        if (name == "model") {
            out->session.model_path = text;
            continue;
        }
        if (name == "motion") {
            out->session.motion_path = text;
            continue;
        }
        if (name == "profile") {
            out->session.profile = text;
            continue;
        }
        if (name == "ik-graph") {
            out->session.ik_graph_path = text;
            continue;
        }
        if (name == "preview") {
            //   世界的起点：两个名字由**那一处**判定（gui/timeline.h 的 world_start_point_for），
            //   与时间轴那一族走的是同一个函数、同一句拒绝。不认识的名字**点名拒绝** —— 不退回缺省：
            //   拼错一个字母就静默按导出预览跑，调用方会以为自己跑的是实时预览那一份。
            WorldStartPoint point = WorldStartPoint::StartFrame;
            if (!world_start_point_for(text, &point)) {
                return refuse("needs --preview " + std::string(kPreviewExport) + " or " +
                              std::string(kPreviewRealTime) +
                              " (the two starting points of the world), got '" + text + "'");
            }
            out->session.preview = text;
            continue;
        }
        if (name == "radius") {
            if (!parse_float_arg(text, &out->session.radius) || !(out->session.radius > 0.0f)) {
                return refuse("needs a number above zero after --radius, got '" + text + "'");
            }
            continue;
        }
        if (name == "start" || name == "end" || name == "frame" || name == "substeps") {
            long long number = 0;
            if (!parse_int_arg(text, &number)) {
                return refuse("needs a decimal integer after --" + name + ", got '" + text + "'");
            }
            if (name == "start") out->session.start_frame = static_cast<int>(number);
            if (name == "end") out->session.end_frame = static_cast<int>(number);
            if (name == "frame") {
                out->session.frame = static_cast<int>(number);
                frame_given = true;
            }
            if (name == "substeps") out->session.substeps = static_cast<int>(number);
            continue;
        }
        if (name == "viewport-size") {
            QString why;
            int width = 0;
            int height = 0;
            if (!parse_screenshot_size(QString::fromLocal8Bit(text.c_str()), &width, &height, &why)) {
                return refuse("--viewport-size " + text + ": " + why.toStdString());
            }
            out->session.width = width;
            out->session.height = height;
            continue;
        }
        //   声明里有、这里没有实现的名字：当场点名（绝不静默忽略 —— 那会让"少接了一个参数"
        //   看起来像"跑成功了"）。
        return refuse("has no implementation for its own parameter --" + name);
    }

    if (!frame_given) out->session.frame = out->session.start_frame;
    if (out->session.start_frame < 0) {
        return refuse("--start must not be negative (frames are integers, got " +
                      std::to_string(out->session.start_frame) + ")");
    }
    if (out->mode != GizmoMode::Dump) {
        for (std::size_t i = 0; i < out->session.ops.size(); i++) {
            if (!is_data_path_op(out->session.ops[i])) continue;
            return refuse("refuses the data-path operator " + op_texts[i] +
                          ": this entry drives the gizmo with the mouse (press, move, release), "
                          "while the data-path operators (scrub / setkey / delkey / keypose / "
                          "undo / redo) are session-level and have no mouse path; run that "
                          "operator with entry 'gizmo_dump' (syntax: " + gizmo_op_syntax_text() + ")");
        }
    }
    return true;
}

namespace {

void print_op_results(const std::string &tag, const std::vector<GizmoOpResult> &results) {
    for (const GizmoOpResult &result : results) {
        std::printf("[OK] %s\n", op_result_line(result.index, result, tag).c_str());
    }
}

}  // namespace

namespace {

constexpr int kWindowWaitMillis = 20000;   // 真窗口下 initialize()/帧/上传都是毫秒级；这是上限
constexpr int kWindowFrames = 1;           // 至少画一帧（资源建起来 + 第一次上传）

bool wait_for_upload(Viewport *viewport, std::size_t want, QApplication &app, int timeout_ms) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->uploads().size() >= want) return true;
        viewport->update();
        QThread::msleep(5);
    }
    return false;
}

bool wait_for_frames(Viewport *viewport, QApplication &app, int timeout_ms) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->report().attempted && viewport->report().frames >= kWindowFrames) return true;
        viewport->update();
        QThread::msleep(5);
    }
    return false;
}

std::string window_op_line(const GizmoOpResult &result) {
    std::string line = op_result_line(result.index, result, "gizmo window | ");
    if (result.handle_hit.attempted) {
        line += " handle_hit[mode=" + result.handle_hit.mode_name + " hit=" +
                std::string(result.handle_hit.hit ? "1" : "0") + " handle=" +
                (result.handle_hit.hit ? result.handle_hit.handle_name : std::string("-")) + " distance=" +
                ((result.handle_hit.distance >= 0.0f) ? json::number(result.handle_hit.distance)
                                                      : std::string("null")) +
                " pixels/tolerance " + json::number(result.handle_hit.tolerance_pixels) + "]";
    }
    if (result.upload_after.attempted && result.edit.wrote_edit) {
        line += " upload " + result.upload_before.fingerprint + " -> " + result.upload_after.fingerprint +
                " changed=" + std::string(result.upload_changed ? "true" : "false");
    }
    if (result.pose_changed) line += " visible=true";
    return line;
}

int run_gizmo_window_mode(const GizmoArgs &args, int argc, char **argv) {
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
    QApplication app(argc, argv);
    MainWindow window;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr, "[FAIL] gizmo window: the skeleton has no viewport widget (MainWindow::viewport() in shell.h)\n");
        return 1;
    }
    // 后端策略必须在 show() 之前给 （QRhiWidget 把声明放进控件树，顶层窗口第一次 show 时按它建）。
    const char *env_rhi = std::getenv("MMDM_RHI_BACKEND");
    const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
    const RhiArgs resolved = resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
    if (!resolved.ok) {
        std::fprintf(stderr, "%s\n", resolved.error.c_str());
        //   印的是**这个入口自己**的参数表（声明表渲染的那一份），不是一份手抄的用法段落。
        std::fputs(entry_help_text(*find_entry("gizmo_window")).c_str(), stderr);
        return exit_code_refused();
    }
    RhiRequest rhi_request = resolved.request;
    if (env_rhi != nullptr) rhi_request.explicit_request = true;
    viewport->set_rhi_policy(rhi_request, /*enforce=*/true);
    viewport->setFixedSize(args.session.width, args.session.height);

    GizmoSessionRequest request = args.session;
    request.width = args.session.width;
    request.height = args.session.height;
    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
        std::fprintf(stderr, "[FAIL] gizmo window: %s\n", error.c_str());
        return 1;
    }
    viewport->set_gizmo_session(&session);
    viewport->set_gizmo_mouse_delivery(Viewport::GizmoMouseDelivery::QtEvent);

    std::string scene_error;
    ViewportScene scene = session.assemble_upload_scene(request.frame, request.width, request.height, &scene_error);
    if (!scene.ok) {
        std::fprintf(stderr, "%s\n", scene_error.c_str());
        std::fprintf(stderr, "[FAIL] gizmo window: cannot assemble the batch of bytes to upload (rc=1)\n");
        return 1;
    }
    viewport->set_scene(scene);

    window.show();
    settle_layout(app, window);
    if (viewport->width() != args.session.width || viewport->height() != args.session.height) {
        std::fprintf(stderr,
                     "[FAIL] gizmo window: the geometry of the viewport widget cannot be pinned (required %dx%d, actual %dx%d):"
                     " the session, the data path and the visible picture must speak of one and the same set of pixels\n",
                     args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }
    window.resize(args.session.width, args.session.height);

    //   「RHI 永远不会来」的**前置判断**（rhi_can_arrive）：平台集成自报没有 RhiBasedRendering
    //   能力时 QRhiWidget 的 ensureRhi() 那一关就退回来，Viewport::initialize() 一次都不会跑 ——
    //   kWindowWaitMillis 那笔预算等的是一件**不会发生**的事，所以先问一句再进去。
    //   **kWindowWaitMillis 一个字没动**：自报有能力的平台上一分不少地照等；判否的措辞 / rc=1 /
    //   不留产物全部由下面那一段照旧负责（wait_for_upload 在这一段之后，无头下根本到不了）。
    const bool drew = rhi_can_arrive() && wait_for_frames(viewport, app, kWindowWaitMillis);
    if (!drew || !viewport->report().ok) {
        const Viewport::Report &report = viewport->report();
        const std::string failure =
            (report.attempted || !report.failure.empty())
                ? report.failure
                : std::string("[FAIL] gizmo window: initialize() was never called before the timeout - the top-level window of platform ") +
                      QGuiApplication::platformName().toStdString() +
                      " has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like)."
                      " requested backend " + rhi_request.name + " (source " + rhi_request.source + "). " +
                      rhi_environment_report();
        std::fprintf(stderr, "%s", failure.c_str());
        if (!failure.empty() && failure.back() != '\n') std::fprintf(stderr, "\n");
        std::fprintf(stderr,
                     "[FAIL] gizmo window: the backend assertion did not hold => the viewport drew NOT ONE PIXEL and there was no upload at all"
                     " (rc=1; requested %s, source %s)\n",
                     rhi_request.name.c_str(), rhi_request.source.c_str());
        return 1;
    }

    std::printf("%s\n", viewport->report().line.c_str());
    std::printf("[INFO] gizmo window: platform=%s window=%dx%d viewport=%dx%d (the widget's own pixels; the session,"
                " the data path and the picture all use these two numbers) delivery=QtEvent (QApplication::sendEvent)\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(), request.width,
                request.height);
    std::printf("[INFO] gizmo window: preview=%s world_start=%s (this run's own cell: what was asked for and"
                " what the seam answered - read from the session's own readings, not worked out here)\n",
                session.meta().preview.c_str(), session.meta().world_start.c_str());
    std::printf("[INFO] gizmo window: upload #%zu fingerprint=%s frame=%d instances=%zu vertices %zu bytes + indices %zu bytes"
    " (the sha256 computed over that same batch of bytes AT THE MOMENT OF UPLOAD)\n",
                viewport->uploads().size(), viewport->uploads().back().fingerprint.c_str(),
                viewport->uploads().back().frame, viewport->uploads().back().instances,
                viewport->uploads().back().vertex_bytes, viewport->uploads().back().index_bytes);

    if (!args.shot_before_path.isEmpty()) {
        const FramebufferShot shot = save_framebuffer_png(viewport->grabFramebuffer(), args.shot_before_path,
                                                          QString::fromUtf8("shot-before"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: the image before the edit was not written (rc=1)\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    bool failed = false;
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOp &op = request.ops[i];
        const std::size_t uploads_before = viewport->uploads().size();
        const std::vector<GizmoOpResult> results = viewport->run_gizmo_ops(std::vector<GizmoOp>{op});
        for (const GizmoOpResult &result : results) {
            std::printf("[%s] %s\n", (result.ok ? "OK" : "FAIL"), window_op_line(result).c_str());
        }
        if (results.size() != 1 || !results.front().ok) {
            failed = true;
            continue;
        }
        std::string next_error;
        const ViewportScene next =
            session.assemble_upload_scene(request.frame, request.width, request.height, &next_error);
        if (!next.ok) {
            std::fprintf(stderr, "%s\n", next_error.c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: after op %zu the batch of bytes to upload cannot be assembled\n", i);
            failed = true;
            continue;
        }
        if (next.fingerprint == viewport->scene().fingerprint) continue;   // 这一条没改字节（例如拾取）
        viewport->set_scene(next);
        if (!wait_for_upload(viewport, uploads_before + 1, app, kWindowWaitMillis)) {
            std::fprintf(stderr,
                         "[FAIL] gizmo window: after op %zu the widget did NOT hand over a new batch of bytes"
                         " (the upload count stayed at %zu) - that-the-picture-follows is broken (rc=1)\n",
                         i, viewport->uploads().size());
            failed = true;
            continue;
        }
        std::printf("[INFO] gizmo window: after op %zu reassembled and re-uploaded: upload #%zu fingerprint=%s -> upload #%zu fingerprint=%s"
        " (changed=%s; the same frame, the batch after the session was re-evaluated)\n",
                    i, uploads_before, viewport->uploads()[uploads_before - 1].fingerprint.c_str(),
                    viewport->uploads().size(), viewport->uploads().back().fingerprint.c_str(),
                    (viewport->uploads()[uploads_before - 1].fingerprint != viewport->uploads().back().fingerprint)
                        ? "true"
                        : "false");
    }

    if (!viewport->report().violation.empty()) {
        std::fprintf(stderr, "%s\n", viewport->report().violation.c_str());
        failed = true;
    }
    if (viewport->gizmo_events().delivery_failures != 0) {
        std::fprintf(stderr, "%s\n", viewport->delivery_failure().c_str());
        failed = true;
    }

    if (!args.shot_path.isEmpty()) {
        const FramebufferShot shot = save_framebuffer_png(viewport->grabFramebuffer(), args.shot_path,
                                                          QString::fromUtf8("shot"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: the image after the run was not written (rc=1)\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    std::string fingerprints;
    for (const Viewport::UploadRecord &record : viewport->uploads()) {
        if (!fingerprints.empty()) fingerprints += " -> ";
        fingerprints += record.fingerprint;
    }
    std::printf("[OK] gui gizmo window: platform=%s viewport=%dx%d uploaded %zu times (fingerprint %s; changed=%s)"
    " ops=%zu delivery failures=%d frames=%d submitted=%d\n",
                qPrintable(QGuiApplication::platformName()), request.width, request.height,
                viewport->uploads().size(), fingerprints.c_str(),
                (viewport->uploads().size() >= 2 && viewport->uploads().front().fingerprint !=
                                                        viewport->uploads().back().fingerprint)
                    ? "true"
                    : "false",
                request.ops.size(), viewport->gizmo_events().delivery_failures, viewport->report().frames,
                viewport->report().frames);
    std::printf("[INFO] gui gizmo window: the mouse events are delivered by Qt itself (sendEvent -> notify -> override);"
                " the batch of bytes uploaded after each edit comes from the evaluation of the session's CURRENT frame"
                " (build_viewport_scene_from_session in gui/viewport_scene.h, the same assembly as --viewport-dump).\n");
    std::fflush(stdout);
    std::fflush(stderr);
    if (failed) {
        std::fprintf(stderr, "[FAIL] gizmo window: one of the ones named above did not hold (rc=1)\n");
        return 1;
    }
    return 0;
}

}  // namespace

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv) {
    if (args.mode == GizmoMode::Window) return run_gizmo_window_mode(args, argc, argv);
    if (args.mode == GizmoMode::Dump) {
        const GizmoRun run = run_gizmo_session(args.session);
        std::printf("%s\n", gizmo_run_summary(run).c_str());
        if (!args.dump_path.isEmpty()) {
            std::string error;
            if (!write_text_file(args.dump_path, gizmo_run_json(run), &error)) {
                std::fprintf(stderr, "%s\n", error.c_str());
                return 1;
            }
            std::printf("[INFO] gizmo dump: the JSON landed in '%s' (schema %s)\n",
                        args.dump_path.toStdString().c_str(), kGizmoSchema);
        }
        if (!args.ik_graph_out.isEmpty()) {
            if (run.ik_graph_text.empty()) {
                std::fprintf(stderr, "[FAIL] gizmo dump: --ik-graph-out named that the constraint graph is to be saved, but this session has no graph"
                " (--ik-graph was not given) => not one byte was written\n");
                return 1;
            }
            std::string graph_write_error;
            if (!write_text_file(args.ik_graph_out, run.ik_graph_text, &graph_write_error)) {
                std::fprintf(stderr, "%s\n", graph_write_error.c_str());
                return 1;
            }
            std::printf("[INFO] gizmo dump: the constraint graph of the session (%zu bytes, sha256=%s) landed in '%s'\n",
                        run.ik_graph_text.size(), run.ik_graph_text_sha256.c_str(),
                        args.ik_graph_out.toStdString().c_str());
        }
        if (!run.ok) {
            std::fprintf(stderr, "[FAIL] gizmo dump: %s\n", run.error.c_str());
            std::fprintf(stderr, "[FAIL] gizmo dump: one of the ones named above did not hold (rc=1; the JSON still landed on disk,"
                                 " it is the written evidence of where the red is)\n");
            return 1;
        }
        //   这一跑跑的是哪一份预览由它自己报出来（两格取自会话自己的读数，见 GizmoRun 那一段）：
        //   两种模式各跑一遍同一个脚本时，"这次跑的是哪一份"就在这一行里读，不必从别处推。
        std::printf("[OK] gui gizmo dump: model='%s' frame=%d/%d..%d viewport=%dx%d ops=%d "
                    "write_back_operator=%s preview=%s world_start=%s\n",
                    run.model_name.c_str(), run.frame, run.start_frame, run.end_frame, run.width,
                    run.height, static_cast<int>(run.results.size()), kEditOperatorName,
                    run.preview.c_str(), run.world_start.c_str());
        for (int i = 0; i < 2; i++) {
            std::fflush(i == 0 ? stdout : stderr);
        }
        return 0;
    }

    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
    }
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    settle_layout(app, window);
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr, "[FAIL] gizmo probe: the skeleton has no viewport widget (MainWindow::viewport() in shell.h)\n");
        return 1;
    }

    // dock 的排布（实测自然尺寸是 790x665），拿它当"两条路一致"的前提等于把一个偶然值写进判据。
    // 钉不住就**点名失败** —— 不许拿另一个尺寸悄悄跑。
    viewport->setFixedSize(args.session.width, args.session.height);
    settle_layout(app, window);
    if (viewport->width() != args.session.width || viewport->height() != args.session.height) {
        std::fprintf(stderr,
                     "[FAIL] gizmo probe: the geometry of the viewport widget cannot be pinned (required %dx%d, actual %dx%d):"
                     " the GUI path and the headless twin would be fed different pixels and this reconciliation would be meaningless\n",
                     args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }

    GizmoSessionRequest request = args.session;
    request.width = viewport->width();
    request.height = viewport->height();
    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
        std::fprintf(stderr, "[FAIL] gizmo probe: %s\n", error.c_str());
        return 1;
    }
    viewport->set_gizmo_session(&session);
    //   一次一条 op（与 gizmo_window 那条路同一个形状）：每一条前后各**点名**求一次编辑数据摘要。
    //   这两格缝自己一格都不带了，而"两条路交出来的读数逐位相同"这一条盖的正是它们 —— 所以两边
    //   各自点名求自己那一份（widget 这一份问的是**这个**会话对象，headless 那一边问它自己那一个）。
    std::vector<GizmoOpResult> widget_results;
    std::string widget_digest = std::string();
    std::string widget_digest_problem;
    if (!named_edit_data_digest(timeline, &widget_digest, &widget_digest_problem)) {
        std::fprintf(stderr, "[FAIL] gizmo probe: the edit-data digest this probe names before the widget ops cannot be computed: %s\n",
                     widget_digest_problem.c_str());
        return 1;
    }
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOp &op = request.ops[i];
        const std::vector<GizmoOpResult> one = viewport->run_gizmo_ops(std::vector<GizmoOp>{op});
        for (GizmoOpResult result : one) {
            //   一次一条的走法里那一条的序号是 0；这一串 op 里的位置由这里补上（两者必须对得上：
            //   探针比的正是"逐条逐位相同"）。
            result.index = static_cast<int>(i);
            std::string now;
            std::string why;
            if (!named_edit_data_digest(timeline, &now, &why)) {
                std::fprintf(stderr, "[FAIL] gizmo probe: the edit-data digest this probe names after op %d cannot be computed: %s\n",
                             result.index, why.c_str());
                return 1;
            }
            if (result.edit.attempted) {
                result.edit.before_sha256 = widget_digest;
                result.edit.after_sha256 = now;
            }
            if (result.undo_attempted) {
                result.undo_digest_before = widget_digest;
                result.undo_digest_after = now;
            }
            widget_digest = now;
            widget_results.push_back(result);
        }
    }
    viewport->set_gizmo_session(nullptr);

    const GizmoRun twin = run_gizmo_session(request);
    if (!twin.ok && twin.results.empty()) {
        std::fprintf(stderr, "[FAIL] gizmo probe: the headless twin does not run: %s\n", twin.error.c_str());
        return 1;
    }

    std::printf("[INFO] gizmo probe: platform=%s window=%dx%d viewport=%dx%d (the widget's own pixels;"
                " the session and the twin both use these two numbers) the widget path was fed %d mouse events\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(),
                request.width, request.height, viewport->gizmo_events().events);
    const Viewport::GizmoEvents &events = viewport->gizmo_events();
    std::printf("[INFO] gizmo probe: the event evidence left by the widget (three results of the most recent mouse event):"
                " press(ok=%d picked=%d bone=%d) move(ok=%d) release(ok=%d) events=%d\n",
                events.press.ok ? 1 : 0, events.press.picked ? 1 : 0, events.press.bone,
                events.move.ok ? 1 : 0, events.release.ok ? 1 : 0, events.events);
    std::printf("[INFO] gizmo probe: - the widget path (deliver_gizmo_mouse -> mousePressEvent/Move/Release) -\n");
    print_op_results("gizmo probe widget | ", widget_results);
    std::printf("[INFO] gizmo probe: - the headless twin (the same GizmoSession implementation, the same set of pixels) -\n");
    print_op_results("gizmo probe twin   | ", twin.results);

    std::printf("[INFO] gizmo probe: preview=%s world_start=%s (the widget path and the twin read the same"
                " session source, so they are the same two cells - taken from the session's own readings)\n",
                session.meta().preview.c_str(), session.meta().world_start.c_str());
    const std::size_t count = widget_results.size() < twin.results.size() ? widget_results.size()
                                                                         : twin.results.size();
    if (widget_results.size() != twin.results.size()) {
        std::fprintf(stderr, "[FAIL] gizmo probe: the two paths have a different number of ops (widget %d / headless %d)\n",
                     static_cast<int>(widget_results.size()), static_cast<int>(twin.results.size()));
        return 1;
    }
    for (std::size_t i = 0; i < count; i++) {
        const Comparison comparison = compare_op_results(widget_results[i], twin.results[i]);
        if (!comparison.same) {
            std::fprintf(stderr, "[FAIL] gizmo probe: the %d-th op is NOT the same result on the two paths - %s\n",
                         static_cast<int>(i), comparison.difference.c_str());
            std::fprintf(stderr, "[FAIL] gizmo probe: the widget path print=%s\n",
                         op_result_line(static_cast<int>(i), widget_results[i], "gizmo probe widget | ").c_str());
            std::fprintf(stderr, "[FAIL] gizmo probe: the headless path print=%s\n",
                         op_result_line(static_cast<int>(i), twin.results[i], "gizmo probe twin   | ").c_str());
            return 1;
        }
    }
    for (const GizmoOpResult &result : widget_results) {
        if (!result.ok) {
            std::fprintf(stderr, "[FAIL] gizmo probe: the %d-th op on the widget path failed on its own: %s\n", result.index,
                         result.error.c_str());
            return 1;
        }
    }
    std::printf("[OK] gui gizmo probe: headless == GUI (the transform fingerprints + verdicts + write-back conclusions of %d ops are bit-for-bit identical;"
                " the widget path really was fed %d mouse events) same=true\n",
                static_cast<int>(count), viewport->gizmo_events().events);
    std::fflush(stdout);
    return 0;
}

}  // namespace gui
}  // namespace mmdm
