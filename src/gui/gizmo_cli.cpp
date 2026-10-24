#include "gui/gizmo_cli.h"
#include "core/env.h"

#include "gui/platform_plugin.h"
#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/viewport_rhi.h"
#include "io/json_writer.h"
#include "session/digest_sources.h"
#include "operators/registry.h"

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
        line += " edit[operator=" + result.edit.operator_name + " found=" + (result.edit.operator_found ? "1" : "0") +
                " status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + "]";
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
    if (left.kind != right.kind)
        return differ("kind", left.kind, right.kind);
    if (left.ok != right.ok)
        return differ("ok", left.ok ? "1" : "0", right.ok ? "1" : "0");
    if (left.picked != right.picked)
        return differ("picked", left.picked ? "1" : "0", right.picked ? "1" : "0");
    if (left.bone != right.bone)
        return differ("bone", std::to_string(left.bone), std::to_string(right.bone));
    if (left.source != right.source)
        return differ("source", left.source, right.source);
    if (left.t != right.t)
        return differ("t", json::number(left.t), json::number(right.t));
    if (left.transform_sha256 != right.transform_sha256)
        return differ("transform_sha256", left.transform_sha256, right.transform_sha256);
    if (left.edit.status != right.edit.status)
        return differ("edit.status", left.edit.status, right.edit.status);
    if (left.edit.operator_found != right.edit.operator_found)
        return differ("edit.operator_found", left.edit.operator_found ? "1" : "0",
                      right.edit.operator_found ? "1" : "0");
    if (left.edit.wrote_edit != right.edit.wrote_edit)
        return differ("edit.wrote_edit", left.edit.wrote_edit ? "1" : "0", right.edit.wrote_edit ? "1" : "0");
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
        if (current == previous && !current.isEmpty())
            return;
        previous = current;
    }
}

}

namespace {

bool gizmo_mode_for(const std::string &name, GizmoMode *mode) {
    if (name == "gizmo_probe") {
        *mode = GizmoMode::Probe;
        return true;
    }
    if (name == "gizmo_window") {
        *mode = GizmoMode::Window;
        return true;
    }
    return false;
}

bool is_data_path_op(const GizmoOp &op) {
    return op.kind == GizmoOp::Kind::Scrub || op.kind == GizmoOp::Kind::SetKey || op.kind == GizmoOp::Kind::DeleteKey ||
           op.kind == GizmoOp::Kind::KeyPose || op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo;
}

}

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
    std::vector<std::string> op_texts;

    for (const auto &given : args.params) {
        const std::string &name = given.first;
        const std::string &text = given.second;
        if (name == "op") {
            GizmoOp op;
            std::string why;
            if (!parse_gizmo_op(text, &op, &why)) {
                return refuse("--op " + text + ": " + why + " (syntax: " + gizmo_op_syntax_text() + ")");
            }
            op_texts.push_back(text);
            out->session.ops.push_back(op);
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
            WorldStartPoint point = WorldStartPoint::StartFrame;
            if (!world_start_point_for(text, &point)) {
                return refuse("needs --preview " + std::string(kPreviewExport) + " or " +
                              std::string(kPreviewRealTime) + " (the two starting points of the world), got '" + text +
                              "'");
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
            if (name == "start")
                out->session.start_frame = static_cast<int>(number);
            if (name == "end")
                out->session.end_frame = static_cast<int>(number);
            if (name == "frame") {
                out->session.frame = static_cast<int>(number);
                frame_given = true;
            }
            if (name == "substeps")
                out->session.substeps = static_cast<int>(number);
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
        return refuse("has no implementation for its own parameter --" + name);
    }

    if (!frame_given)
        out->session.frame = out->session.start_frame;
    if (out->session.start_frame < 0) {
        return refuse("--start must not be negative (frames are integers, got " +
                      std::to_string(out->session.start_frame) + ")");
    }
    for (std::size_t i = 0; i < out->session.ops.size(); i++) {
        if (!is_data_path_op(out->session.ops[i]))
            continue;
        return refuse("refuses the data-path operator " + op_texts[i] +
                      ": this entry drives the gizmo with the mouse (press, move, release), "
                      "while the data-path operators (scrub / setkey / delkey / keypose / "
                      "undo / redo) are session-level and have no mouse path; run that "
                      "operator with 'gizmo_dump' (the command line's operator; syntax: " +
                      gizmo_op_syntax_text() + ")");
    }
    return true;
}

namespace {

void print_op_results(const std::string &tag, const std::vector<GizmoOpResult> &results) {
    for (const GizmoOpResult &result : results) {
        std::printf("[OK] %s\n", op_result_line(result.index, result, tag).c_str());
    }
}

}

namespace {

constexpr int kWindowWaitMillis = 20000;
constexpr int kWindowFrames = 1;

bool wait_for_upload(Viewport *viewport, std::size_t want, QApplication &app, int timeout_ms) {
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        app.processEvents(QEventLoop::AllEvents, 50);
        if (viewport->uploads().size() >= want)
            return true;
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
        if (viewport->report().attempted && viewport->report().frames >= kWindowFrames)
            return true;
        viewport->update();
        QThread::msleep(5);
    }
    return false;
}

std::string window_op_line(const GizmoOpResult &result) {
    std::string line = op_result_line(result.index, result, "gizmo window | ");
    if (result.handle_hit.attempted) {
        line +=
            " handle_hit[mode=" + result.handle_hit.mode_name +
            " hit=" + std::string(result.handle_hit.hit ? "1" : "0") +
            " handle=" + (result.handle_hit.hit ? result.handle_hit.handle_name : std::string("-")) + " distance=" +
            ((result.handle_hit.distance >= 0.0f) ? json::number(result.handle_hit.distance) : std::string("null")) +
            " pixels/tolerance " + json::number(result.handle_hit.tolerance_pixels) + "]";
    }
    if (result.upload_after.attempted && result.edit.wrote_edit) {
        line += " upload " + result.upload_before.digest + " -> " + result.upload_after.digest +
                " changed=" + std::string(result.upload_changed ? "true" : "false");
    }
    if (result.pose_changed)
        line += " visible=true";
    return line;
}

int run_gizmo_window_mode(const GizmoArgs &args, int argc, char **argv) {
    mmdm::gui::use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);
    MainWindow window;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gizmo window: the skeleton has no viewport widget (MainWindow::viewport() in shell.h)\n");
        return 1;
    }
    const char *env_rhi = mmdm::environment("MMDM_RHI_BACKEND");
    const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
    const RhiArgs resolved = resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
    if (!resolved.ok) {
        std::fprintf(stderr, "%s\n", resolved.error.c_str());
        std::fputs(entry_help_text(*find_entry("gizmo_window")).c_str(), stderr);
        return exit_code_refused();
    }
    RhiRequest rhi_request = resolved.request;
    if (env_rhi != nullptr)
        rhi_request.explicit_request = true;
    viewport->set_rhi_policy(rhi_request, true);
    viewport->setFixedSize(args.session.width, args.session.height);

    GizmoSessionRequest request = args.session;
    request.width = args.session.width;
    request.height = args.session.height;
    request.upload_evidence = true;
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
        std::fprintf(
            stderr,
            "[FAIL] gizmo window: the geometry of the viewport widget cannot be pinned (required %dx%d, actual %dx%d):"
            " the session, the data path and the visible picture must speak of one and the same set of pixels\n",
            args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }
    window.resize(args.session.width, args.session.height);

    const bool drew = rhi_can_arrive() && wait_for_frames(viewport, app, kWindowWaitMillis);
    if (!drew || !viewport->report().ok) {
        const Viewport::Report &report = viewport->report();
        const std::string failure =
            (report.attempted || !report.failure.empty())
                ? report.failure
                : std::string(
                      "[FAIL] gizmo window: initialize() was never called before the timeout - the top-level window of platform ") +
                      QGuiApplication::platformName().toStdString() +
                      " has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like)."
                      " requested backend " +
                      rhi_request.name + " (source " + rhi_request.source + "). " + rhi_environment_report();
        std::fprintf(stderr, "%s", failure.c_str());
        if (!failure.empty() && failure.back() != '\n')
            std::fprintf(stderr, "\n");
        std::fprintf(
            stderr,
            "[FAIL] gizmo window: the backend assertion did not hold => the viewport drew NOT ONE PIXEL and there was no upload at all"
            " (rc=1; requested %s, source %s)\n",
            rhi_request.name.c_str(), rhi_request.source.c_str());
        return 1;
    }

    std::printf("%s\n", viewport->report().line.c_str());
    std::printf(
        "[INFO] gizmo window: platform=%s window=%dx%d viewport=%dx%d (the widget's own pixels; the session,"
        " the data path and the picture all use these two numbers) delivery=QtEvent (QApplication::sendEvent)\n",
        qPrintable(QGuiApplication::platformName()), window.width(), window.height(), request.width, request.height);
    std::printf("[INFO] gizmo window: preview=%s world_start=%s (this run's own cell: what was asked for and"
                " what the seam answered - read from the session's own readings, not worked out here)\n",
                session.meta().preview.c_str(), session.meta().world_start.c_str());
    std::printf(
        "[INFO] gizmo window: upload #%zu identity=%s frame=%d instances=%zu vertices %zu bytes + indices %zu bytes"
        " (the IDENTITY of that batch - frame / start frame / preview / session sequence / edit version / counts; NOT a content"
        " digest: the assembly feeds nothing to sha256)\n",
        viewport->uploads().size(), viewport->uploads().back().identity.c_str(), viewport->uploads().back().frame,
        viewport->uploads().back().instances, viewport->uploads().back().vertex_bytes,
        viewport->uploads().back().index_bytes);

    if (!args.shot_before_path.isEmpty()) {
        const FramebufferShot shot =
            save_framebuffer_png(viewport->grabFramebuffer(), args.shot_before_path, QString::fromUtf8("shot-before"));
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
            std::fprintf(stderr, "[FAIL] gizmo window: after op %zu the batch of bytes to upload cannot be assembled\n",
                         i);
            failed = true;
            continue;
        }
        if (next.identity == viewport->scene().identity)
            continue;
        viewport->set_scene(next);
        if (!wait_for_upload(viewport, uploads_before + 1, app, kWindowWaitMillis)) {
            std::fprintf(stderr,
                         "[FAIL] gizmo window: after op %zu the widget did NOT hand over a new batch of bytes"
                         " (the upload count stayed at %zu) - that-the-picture-follows is broken (rc=1)\n",
                         i, viewport->uploads().size());
            failed = true;
            continue;
        }
        std::printf(
            "[INFO] gizmo window: after op %zu reassembled and re-uploaded: upload #%zu identity=%s -> upload #%zu identity=%s"
            " (changed=%s; the same frame, the batch after the session was re-evaluated)\n",
            i, uploads_before, viewport->uploads()[uploads_before - 1].identity.c_str(), viewport->uploads().size(),
            viewport->uploads().back().identity.c_str(),
            (viewport->uploads()[uploads_before - 1].identity != viewport->uploads().back().identity) ? "true"
                                                                                                      : "false");
    }

    if (viewport->gizmo_events().delivery_failures != 0) {
        std::fprintf(stderr, "%s\n", viewport->delivery_failure().c_str());
        failed = true;
    }

    if (!args.shot_path.isEmpty()) {
        const FramebufferShot shot =
            save_framebuffer_png(viewport->grabFramebuffer(), args.shot_path, QString::fromUtf8("shot"));
        if (!shot.ok) {
            std::fprintf(stderr, "%s\n", shot.failure.toStdString().c_str());
            std::fprintf(stderr, "[FAIL] gizmo window: the image after the run was not written (rc=1)\n");
            return 1;
        }
        std::printf("%s\n", shot.line.toStdString().c_str());
    }

    std::string identities;
    for (const Viewport::UploadRecord &record : viewport->uploads()) {
        if (!identities.empty())
            identities += " -> ";
        identities += record.identity;
    }
    std::printf(
        "[OK] gui gizmo window: platform=%s viewport=%dx%d uploaded %zu times (identity %s; changed=%s)"
        " ops=%zu delivery failures=%d frames=%d submitted=%d\n",
        qPrintable(QGuiApplication::platformName()), request.width, request.height, viewport->uploads().size(),
        identities.c_str(),
        (viewport->uploads().size() >= 2 && viewport->uploads().front().identity != viewport->uploads().back().identity)
            ? "true"
            : "false",
        request.ops.size(), viewport->gizmo_events().delivery_failures, viewport->report().frames,
        viewport->report().frames);
    std::printf(
        "[INFO] gui gizmo window: the mouse events are delivered by Qt itself (sendEvent -> notify -> override);"
        " the batch of bytes uploaded after each edit comes from the evaluation of the session's CURRENT frame"
        " (build_viewport_scene_from_session in session/viewport_scene.h, the same assembly as --viewport-dump).\n");
    std::fflush(stdout);
    std::fflush(stderr);
    if (failed) {
        std::fprintf(stderr, "[FAIL] gizmo window: one of the ones named above did not hold (rc=1)\n");
        return 1;
    }
    return 0;
}

}

int run_gizmo_mode(const GizmoArgs &args, int argc, char **argv) {
    if (args.mode == GizmoMode::Window)
        return run_gizmo_window_mode(args, argc, argv);
    mmdm::gui::use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);
    MainWindow window;
    window.show();
    settle_layout(app, window);
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gizmo probe: the skeleton has no viewport widget (MainWindow::viewport() in shell.h)\n");
        return 1;
    }

    viewport->setFixedSize(args.session.width, args.session.height);
    settle_layout(app, window);
    if (viewport->width() != args.session.width || viewport->height() != args.session.height) {
        std::fprintf(
            stderr,
            "[FAIL] gizmo probe: the geometry of the viewport widget cannot be pinned (required %dx%d, actual %dx%d):"
            " the GUI path and the headless twin would be fed different pixels and this reconciliation would be meaningless\n",
            args.session.width, args.session.height, viewport->width(), viewport->height());
        return 1;
    }

    GizmoSessionRequest request = args.session;
    request.width = viewport->width();
    request.height = viewport->height();
    request.upload_evidence = true;
    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
        std::fprintf(stderr, "[FAIL] gizmo probe: %s\n", error.c_str());
        return 1;
    }
    viewport->set_gizmo_session(&session);
    std::vector<GizmoOpResult> widget_results;
    std::string widget_digest = std::string();
    std::string widget_digest_problem;
    if (!named_edit_data_digest(timeline, &widget_digest, &widget_digest_problem)) {
        std::fprintf(
            stderr,
            "[FAIL] gizmo probe: the edit-data digest this probe names before the widget ops cannot be computed: %s\n",
            widget_digest_problem.c_str());
        return 1;
    }
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOp &op = request.ops[i];
        const std::vector<GizmoOpResult> one = viewport->run_gizmo_ops(std::vector<GizmoOp>{op});
        for (GizmoOpResult result : one) {
            result.index = static_cast<int>(i);
            std::string now;
            std::string why;
            if (!named_edit_data_digest(timeline, &now, &why)) {
                std::fprintf(
                    stderr,
                    "[FAIL] gizmo probe: the edit-data digest this probe names after op %d cannot be computed: %s\n",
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
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(), request.width,
                request.height, viewport->gizmo_events().events);
    const Viewport::GizmoEvents &events = viewport->gizmo_events();
    std::printf(
        "[INFO] gizmo probe: the event evidence left by the widget (three results of the most recent mouse event):"
        " press(ok=%d picked=%d bone=%d) move(ok=%d) release(ok=%d) events=%d\n",
        events.press.ok ? 1 : 0, events.press.picked ? 1 : 0, events.press.bone, events.move.ok ? 1 : 0,
        events.release.ok ? 1 : 0, events.events);
    std::printf("[INFO] gizmo probe: - the widget path (deliver_gizmo_mouse -> mousePressEvent/Move/Release) -\n");
    print_op_results("gizmo probe widget | ", widget_results);
    std::printf(
        "[INFO] gizmo probe: - the headless twin (the same GizmoSession implementation, the same set of pixels) -\n");
    print_op_results("gizmo probe twin   | ", twin.results);

    std::printf("[INFO] gizmo probe: preview=%s world_start=%s (the widget path and the twin read the same"
                " session source, so they are the same two cells - taken from the session's own readings)\n",
                session.meta().preview.c_str(), session.meta().world_start.c_str());
    const std::size_t count = widget_results.size() < twin.results.size() ? widget_results.size() : twin.results.size();
    if (widget_results.size() != twin.results.size()) {
        std::fprintf(stderr,
                     "[FAIL] gizmo probe: the two paths have a different number of ops (widget %d / headless %d)\n",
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
            std::fprintf(stderr, "[FAIL] gizmo probe: the %d-th op on the widget path failed on its own: %s\n",
                         result.index, result.error.c_str());
            return 1;
        }
    }
    std::printf(
        "[OK] gui gizmo probe: headless == GUI (the transform digests + verdicts + write-back conclusions of %d ops are bit-for-bit identical;"
        " the widget path really was fed %d mouse events) same=true\n",
        static_cast<int>(count), viewport->gizmo_events().events);
    std::fflush(stdout);
    return 0;
}

}
}
