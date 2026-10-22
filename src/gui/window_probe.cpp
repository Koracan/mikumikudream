#include <QtCore/QByteArray>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QPoint>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "gui/interface_layer_operators.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/platform_plugin.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace mmdm {
namespace gui {
namespace main_detail {
namespace {

//  只收文件：一个读不到的路径是具名拒绝，而且那句话要说清"什么都没有跑"（一个 [STEP] 都不印、一扇窗都不建）。
bool read_the_script_file(const std::string &path, std::string *source, std::string *why) {
    if (path.empty()) {
        *why = "--script needs a value: the path of one Python file (--script <file.py>)";
        return false;
    }
    const QFileInfo info(QString::fromStdString(path));
    if (!info.exists()) {
        *why = "--script " + path + ": no file is there at this path";
        return false;
    }
    if (!info.isFile()) {
        *why = "--script " + path + ": this path is not a file (" +
               (info.isDir() ? std::string("it is a directory") : std::string("it is not a regular file")) +
               "), and a script is read out of one file";
        return false;
    }
    QFile file(QString::fromStdString(path));
    if (!file.open(QIODevice::ReadOnly)) {
        *why = "--script " + path + ": this file cannot be read (the run stops here, before anything was done)";
        return false;
    }
    const QByteArray bytes = file.readAll();
    file.close();
    *source = bytes.toStdString();
    return true;
}

}

bool window_probe_request_from(const mmdm::gui::EntryArgs &args, WindowProbeRequest *request, std::string *message) {
    if (args.has("script")) {
        const std::string path = args.value("script");
        std::string why;
        if (!read_the_script_file(path, &request->script_source, &why)) {
            *message = "[FAIL] entry 'window_probe': nothing was done; " + why +
                       " (this entry runs a script taken from ONE FILE and takes no inline source; a run with no "
                       "script and no --op starts nothing: not one [STEP] line is printed, not one window is built)";
            return false;
        }
        request->script_given = true;
        request->script_path = path;
    }
    if (!request->script_given && args.values("op").empty()) {
        *message = "[FAIL] entry 'window_probe': nothing was done; it runs one list of window operations or one "
                   "Python file, and neither --op nor --script was given: give at least one of them (--op <operation> "
                   "once per operation, or --script <file.py>)";
        return false;
    }
    for (const std::string &text : args.values("op")) {
        mmdm::gui::WindowOp op;
        std::string why;
        if (!mmdm::gui::parse_window_op(text, &op, &why)) {
            *message = "[FAIL] entry 'window_probe': nothing was done; " + why;
            return false;
        }
        request->ops.push_back(op);
    }
    if (args.has("profile")) {
        const std::string profile = args.value("profile");
        if (profile.empty()) {
            *message = "[FAIL] entry 'window_probe': nothing was done; --profile needs a value: one "
                       "profile name (such as stable) or one .json path (none = plain FK/IK)";
            return false;
        }
        if (profile != "none") {
            const mmdm::PhysicsProfileLoad loaded = mmdm::resolve_physics_profile(profile);
            if (!loaded.ok()) {
                std::string joined;
                for (const std::string &line : loaded.errors) {
                    if (!joined.empty())
                        joined += " | ";
                    joined += line;
                }
                *message = "[FAIL] entry 'window_probe': nothing was done; --profile " + profile +
                           ": this profile cannot be installed:" + joined +
                           " (not a single session was created; fix the path, or give a named profile)";
                return false;
            }
            if (!loaded.profile.is_named_file() && !mmdm::is_documented_builtin_profile_name(profile)) {
                *message = "[FAIL] entry 'window_probe': nothing was done; --profile " + profile +
                           ": no profile file with this name was found (looked for: $MMDM_PROFILES_DIR/<name>.json and "
                           "<mmdm_gui.exe>/../profiles/<name>.json) - "
                           "a mistyped name must NOT silently fall back to the built-in default (that would make "
                           "not-found look like it-ran-successfully)."
                           " the documented names are only stable / builtin / builtin-mmd (the last one allows the "
                           "built-in equivalent plus "
                           "one [WARN]), or give the path of an existing .json; for pure FK/IK give none.";
                return false;
            }
        }
        request->profile_given = true;
        request->profile = profile;
    }
    if (args.has("shot")) {
        const std::string path = args.value("shot");
        if (path.empty()) {
            *message = "[FAIL] entry 'window_probe': nothing was done; --shot needs a PNG "
                       "path (--shot <path.png>)";
            return false;
        }
        request->shot_requested = true;
        request->shot_path = path;
    }
    return true;
}
}
}
}

namespace {
struct OpCheck {
    bool ok = false;
    std::string failure;
};

OpCheck check_window_op(const mmdm::gui::MainWindow &window, const mmdm::gui::WindowOp &op, std::size_t account_before,
                        std::size_t account_after, std::size_t record_before, std::size_t record_after,
                        const std::string &conclusion_upload_sha256, const std::string &widget_upload_sha256) {
    OpCheck check;
    const long long account = static_cast<long long>(account_after) - static_cast<long long>(account_before);
    const long long record = static_cast<long long>(record_after) - static_cast<long long>(record_before);
    const mmdm::gui::AppOutcome &outcome = window.last_outcome();
    if (op.kind == mmdm::gui::WindowOpKind::Trigger && mmdm::gui::find_panel_toggle(op.name) != nullptr) {
        if (account != 0 || record != 1) {
            check.failure = "op '" + op.text + "' made the session account grow by " + std::to_string(account) +
                            " lines and the front-end record by " + std::to_string(record) +
                            " lines (expected 0 and 1: a panel toggle is one way of looking, so its one line"
                            " belongs in the front-end record and the session account does not move)";
            return check;
        }
        check.ok = true;
        return check;
    }
    if (op.kind == mmdm::gui::WindowOpKind::GizmoMouse && op.view_mouse.phase == mmdm::gui::ViewPointerPhase::Press &&
        window.viewport() != nullptr && window.viewport()->gizmo_session() == nullptr) {
        check.failure = "op '" + op.text +
                        "' reached a viewport widget that holds no gizmo session"
                        " (Viewport::set_gizmo_session is what attaches one) - the pointer could neither pick a"
                        " bone nor drag a handle";
        return check;
    }
    if (op.kind == mmdm::gui::WindowOpKind::Console) {
        if (record < 1) {
            check.failure = "op '" + op.text + "' made the front-end record grow by " + std::to_string(record) +
                            " lines (expected at least 1: that one is the executor's own ledger; the session"
                            " account may stay at 0 when the code ran no session action)";
            return check;
        }
        check.ok = true;
        return check;
    }
    //   这一条只读产品自己那份判词：账与算子声明对不上时是产品把这一次调用拒了（the_one_line_verdict 的
    //   "does not say it ran"），探针不再自己数一遍该几行 —— 判词只有产品那一份。
    if (outcome.message.find("does not say it ran") != std::string::npos) {
        const mmdm::Operator *declared = mmdm::Registry::instance().find(outcome.command);
        check.failure = "op '" + op.text +
                        "' was refused by the product's own one-line verdict for the"
                        " operator '" +
                        (declared != nullptr ? declared->name : outcome.command) + "': " + outcome.message;
        return check;
    }
    (void)account;
    (void)record;
    if (op.kind == mmdm::gui::WindowOpKind::Trigger) {
        const mmdm::gui::AppAction *spec = mmdm::gui::find_app_action(op.name);
        if (spec == nullptr) {
            check.failure = "the action '" + op.name + "' is not in the action list (app_actions())";
            return check;
        }
        if (outcome.action != op.name) {
            check.failure = "triggering '" + op.name + "' yields a verdict that belongs to '" + outcome.action +
                            "' - that QAction is not wired up (or the objectName has drifted from the action list)";
            return check;
        }
        if (spec->ticket != 0) {
            const std::string expected = mmdm::gui::not_implemented_text(*spec);
            if (outcome.ok || outcome.message.find(expected) == std::string::npos) {
                check.failure = "the action '" + op.name + "' is one of the NOT IMPLEMENTED ones in the list (ticket " +
                                std::to_string(spec->ticket) + "), so it must give ok=false and name " + expected +
                                "; the actual ok=" + (outcome.ok ? "1" : "0") + " message='" + outcome.message + "'";
                return check;
            }
        }
    }
    if (outcome.upload_ok && window.viewport() != nullptr) {
        if (widget_upload_sha256 != conclusion_upload_sha256) {
            check.failure = "the bytes to upload in the widget (sha256 " + widget_upload_sha256 +
                            ") and the ones in the verdict (sha256 " + conclusion_upload_sha256 +
                            ") are not the same batch - the widget and the probe must read the SAME verdict"
                            " (these are the two content digests of those two batches)";
            return check;
        }
    }
    if (!outcome.help_payload.empty()) {
        const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
        if (!report.attempted || report.display.empty() || report.reason.empty()) {
            check.failure = "the payload of Help never reached the display-decision step (display='" + report.display +
                            "' reason='" + report.reason + "') - was the pure function never called?";
            return check;
        }
        if (report.headless && (report.display != "log-only" || report.shown != 0 || report.panel_visible)) {
            check.failure = "under a headless (offscreen) platform the display verdict of Help must be log-only and "
                            "NOT ONE panel may be shown,"
                            " the actual display='" +
                            report.display + "' shown=" + std::to_string(report.shown) +
                            " panel_visible=" + (report.panel_visible ? "1" : "0") +
                            " - a modal exec() under a headless platform would wait forever";
            return check;
        }
        if (outcome.help_kind == "usage" && outcome.help_payload != mmdm::gui::usage_text()) {
            check.failure = "the payload of Help -> Usage is NOT usage_text() (mmdm_gui --help prints exactly that) - "
                            "did the window side hand-copy a second usage text? payload " +
                            std::to_string(outcome.help_payload.size()) + " bytes vs usage_text() " +
                            std::to_string(mmdm::gui::usage_text().size()) + " bytes";
            return check;
        }
        const std::string panel_text = window.help_panel_text().toStdString();
        if (panel_text != outcome.help_payload) {
            check.failure =
                "the live widget text in the help panel and the payload in the verdict are not the same one (panel " +
                std::to_string(panel_text.size()) + " bytes vs payload " + std::to_string(outcome.help_payload.size()) +
                " bytes) - the widget and the probe must read the SAME verdict";
            return check;
        }
        QStatusBar *bar = window.findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
        const std::string held = bar != nullptr ? bar->currentMessage().toStdString() : std::string();
        const std::string folded = mmdm::gui::one_line(outcome.help_payload);
        const bool has = !folded.empty() && held.size() >= folded.size() &&
                         held.compare(held.size() - folded.size(), folded.size(), folded) == 0;
        if (!has) {
            check.failure = "the payload of Help cannot be read in the status bar line (the root cause: the verdict "
                            "only reached the log and the probe) - "
                            "the status bar currently holds " +
                            std::to_string(held.size()) + " bytes, the payload folded onto one line is " +
                            std::to_string(folded.size()) + " bytes";
            return check;
        }
    }
    check.ok = true;
    return check;
}

std::string viewport_identity(const mmdm::gui::MainWindow &window) {
    if (window.viewport() == nullptr)
        return std::string();
    return window.viewport()->scene().identity;
}

std::string number_text(double value);

bool probe_is_headless() { return QGuiApplication::platformName() == QString::fromUtf8("offscreen"); }

void print_viewport_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome,
                             bool headless, bool flushed, const std::string &conclusion_batch_sha256) {
    mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
    const int width = viewport != nullptr ? viewport->width() : 0;
    const int height = viewport != nullptr ? viewport->height() : 0;
    const int scene_frame = viewport != nullptr ? viewport->scene().frame : -1;
    const std::string scene_upload =
        viewport != nullptr && !viewport->scene().identity.empty() ? viewport->scene().identity : std::string();
    const std::string aspect =
        outcome.upload_scene.aspect > 0.0f ? number_text(outcome.upload_scene.aspect) : std::string();
    const std::string camera = outcome.upload_scene.camera_matrix_sha256;
    //   视口在整窗那张图里的位置：整窗成图带面板，读视口那一片像素要先知道它落在哪。
    const QPoint in_the_window = viewport != nullptr ? viewport->mapTo(&window, QPoint(0, 0)) : QPoint(0, 0);
    std::printf(
        "[VIEWPORT] window op %d viewport=%dx%d viewport_at=%d,%d session_frame=%d scene_frame=%d scene_upload=%s "
        "conclusion_frame=%d conclusion_upload=%s conclusion_batch_sha256=%s aspect=%s camera=%s uploads=%zu "
        "upload_identity=%s upload_frame=%d upload_vertex_bytes=%zu dirty=%d ledger=%s flushed=%d\n",
        static_cast<int>(index), width, height, in_the_window.x(), in_the_window.y(), window.session().state().frame,
        scene_frame, scene_upload.empty() ? "-" : scene_upload.c_str(), outcome.upload_frame,
        outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(),
        conclusion_batch_sha256.empty() ? "-" : conclusion_batch_sha256.c_str(), aspect.empty() ? "-" : aspect.c_str(),
        camera.empty() ? "-" : camera.c_str(), ledger.uploads,
        ledger.last_identity.empty() ? "-" : ledger.last_identity.c_str(), ledger.last_scene_frame,
        ledger.last_vertex_bytes, viewport != nullptr && viewport->scene_dirty() ? 1 : 0,
        headless ? "unavailable(offscreen)" : "real", flushed ? 1 : 0);
}

QString live_label_text(const mmdm::gui::MainWindow &window, const char *object_name) {
    QLabel *label = window.findChild<QLabel *>(QString::fromUtf8(object_name));
    if (label == nullptr)
        return QString();
    QString text = label->text();
    text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
    return text;
}

void print_timeline_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::TimelinePanel *panel = window.timeline();
    const mmdm::gui::AppState state = window.session().state();
    const int session_frame = state.frame;
    const mmdm::gui::TimelinePanel::Report report =
        panel != nullptr ? panel->report() : mmdm::gui::TimelinePanel::Report{};
    const int panel_frame = panel != nullptr ? panel->frame() : -1;
    const bool live_says_no_session = live_label_text(window, mmdm::gui::TimelinePanel::kFrameName) ==
                                      mmdm::gui::i18n::tr("timeline.no_session_short");
    const bool matched =
        panel != nullptr && (report.has_session ? (panel_frame == session_frame)
                                                : (!state.has_session && !report.has_session && panel_frame == 0 &&
                                                   report.slider_value == 0 && report.start_frame == 0 &&
                                                   report.end_frame == 0 && live_says_no_session));
    std::printf("[TIMELINE] window op %d slider=%d frame=%d session_frame=%d matched=%d start=%d end=%d "
                "load_end=%d playing=%d has_session=%d cache=%s error=%s\n",
                static_cast<int>(index), report.slider_value, panel_frame, session_frame, matched ? 1 : 0,
                report.start_frame, report.end_frame, report.load_end_frame, report.playing ? 1 : 0,
                report.has_session ? 1 : 0, report.cache.c_str(), report.error.empty() ? "-" : report.error.c_str());
}

void print_timeline_live_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::TimelinePanel *panel = window.timeline();
    const mmdm::gui::TimelinePanel::Report report =
        panel != nullptr ? panel->report() : mmdm::gui::TimelinePanel::Report{};
    const QString frame_label = live_label_text(window, mmdm::gui::TimelinePanel::kFrameName);
    const QString time_label = live_label_text(window, mmdm::gui::TimelinePanel::kTimeName);
    const QString data_label = live_label_text(window, mmdm::gui::TimelinePanel::kDataName);
    const bool says_no_session = frame_label == mmdm::gui::i18n::tr("timeline.no_session_short");
    const bool no_session = says_no_session && !report.has_session;
    std::printf("[TIMELINE-LIVE] window op %d no_session=%d frame_label=%s time_label=%s data_label=%s "
                "slider=%d range=%d..%d\n",
                static_cast<int>(index), no_session ? 1 : 0, qPrintable(frame_label), qPrintable(time_label),
                qPrintable(data_label), report.slider_value, report.start_frame, report.end_frame);
}

void print_pixels_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome) {
    const mmdm::gui::Viewport *viewport = window.viewport();
    const int widget_width = viewport != nullptr ? viewport->width() : 0;
    const int widget_height = viewport != nullptr ? viewport->height() : 0;
    const mmdm::gui::AppSession &session = window.session();
    const int assembly_width = outcome.viewport_width;
    const int assembly_height = outcome.viewport_height;
    const int picking_width = session.gizmo().viewport_width();
    const int picking_height = session.gizmo().viewport_height();
    const bool matched = widget_width > 0 && widget_height > 0 && assembly_width == widget_width &&
                         assembly_height == widget_height && picking_width == widget_width &&
                         picking_height == widget_height;
    const std::string assembly_aspect =
        outcome.upload_scene.aspect > 0.0f ? number_text(outcome.upload_scene.aspect) : std::string("-");
    const std::string picking_aspect =
        picking_width > 0 && picking_height > 0
            ? number_text(static_cast<double>(picking_width) / static_cast<double>(picking_height))
            : std::string("-");
    std::printf("[PIXELS] window op %d widget=%dx%d assembly=%dx%d picking=%dx%d matched=%d "
                "assembly_aspect=%s picking_aspect=%s\n",
                static_cast<int>(index), widget_width, widget_height, assembly_width, assembly_height, picking_width,
                picking_height, matched ? 1 : 0, assembly_aspect.c_str(), picking_aspect.c_str());
}

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

bool same_as_displayed(double a, double b) {
    char left[64];
    char right[64];
    std::snprintf(left, sizeof(left), "%.6f", a);
    std::snprintf(right, sizeof(right), "%.6f", b);
    return std::strcmp(left, right) == 0;
}

std::string fields_text(const std::vector<std::pair<std::string, double>> &fields) {
    std::string text;
    for (const auto &field : fields) {
        if (!text.empty())
            text += ",";
        text += field.first + ":" + number_text(field.second);
    }
    return text;
}

void print_panel_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome) {
    const mmdm::gui::PropertiesPanel *panel = window.properties();
    mmdm::gui::PropertiesPanel::LiveFields live;
    if (panel != nullptr)
        live = panel->live_fields();
    const std::vector<std::pair<std::string, double>> conclusion = outcome.pose.components();
    bool matched = (live.bone == outcome.pose.bone) && (live.bone_name == outcome.pose.bone_name) &&
                   (live.frame == outcome.pose.frame);
    if (live.has_bone != outcome.pose.ok)
        matched = false;
    const std::vector<std::pair<std::string, double>> &live_values = live.values;
    if (live_values.size() != conclusion.size())
        matched = false;
    for (std::size_t k = 0; matched && k < conclusion.size(); k++) {
        if (live_values[k].first != conclusion[k].first) {
            matched = false;
            break;
        }
        if (!outcome.pose.ok)
            continue;
        if (!same_as_displayed(live_values[k].second, conclusion[k].second))
            matched = false;
    }
    std::printf("[PROPS] window op %zu bone=%d name='%s' frame=%d has_bone=%d fields=%zu matched=%d "
                "live=[%s] conclusion=[%s] pose_line=%s\n",
                index, outcome.pose.bone, outcome.pose.bone_name.c_str(), outcome.pose.frame, live.has_bone ? 1 : 0,
                live.fields, matched ? 1 : 0, fields_text(live_values).c_str(), fields_text(conclusion).c_str(),
                outcome.pose.problem.empty() ? live.pose_line.c_str() : outcome.pose.problem.c_str());
}

void print_outline_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome) {
    const mmdm::gui::OutlinerPanel *panel = window.outliner();
    const mmdm::gui::AppState state = window.session().state();
    const int rows = panel != nullptr ? panel->rows_in_widget() : 0;
    const int selected_row = panel != nullptr ? panel->selected_row() : -1;
    const int row_bone = panel != nullptr ? panel->selected_bone() : -2;
    const std::string name = panel != nullptr ? panel->selected_name() : std::string();
    const bool rows_matched = rows == static_cast<int>(state.bones) + 1;
    const bool matched = row_bone == state.selected_bone;
    std::printf("[OUTLINE] window op %zu rows=%d session_bones=%zu rows_matched=%d selected_row=%d "
                "row_bone=%d conclusion_bone=%d selected_name='%s' matched=%d\n",
                index, rows, state.bones, rows_matched ? 1 : 0, selected_row, row_bone, state.selected_bone,
                name.c_str(), matched ? 1 : 0);
}

void print_gizmo_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome,
                          const std::string &conclusion_upload_sha256) {
    mmdm::gui::AppSession &session = window.session();
    mmdm::gui::GizmoSession &gizmo = session.gizmo();
    std::string gizmo_digest;
    std::string gizmo_digest_problem;
    if (gizmo.has_session()) {
        mmdm::gui::named_edit_data_digest(gizmo.timeline(), &gizmo_digest, &gizmo_digest_problem);
    }
    const int frame = session.state().frame >= 0 ? session.state().frame : 0;
    std::string gizmo_upload;
    if (gizmo.has_session() && session.state().has_model) {
        const mmdm::gui::GizmoUploadEvidence evidence =
            gizmo.upload_evidence(frame, gizmo.viewport_width(), gizmo.viewport_height());
        if (evidence.ok)
            gizmo_upload = evidence.digest;
    }
    std::string named_digest;
    std::string named_problem;
    if (session.timeline_session() != nullptr) {
        mmdm::gui::named_edit_data_digest(*session.timeline_session(), &named_digest, &named_problem);
    }
    const bool digest_same = !gizmo_digest.empty() && gizmo_digest == named_digest;
    const bool upload_same =
        !gizmo_upload.empty() && !conclusion_upload_sha256.empty() && gizmo_upload == conclusion_upload_sha256;
    std::printf("[GIZMO] window op %zu gizmo_digest=%s conclusion_digest=%s digest_same=%d "
                "gizmo_upload=%s conclusion_upload=%s upload_same=%d edit_attempted=%d edit_wrote=%d "
                "edit_bypassed=%d edit_operator=%s edit_translation=%d edit_rotation=%d\n",
                index, gizmo_digest.empty() ? "-" : gizmo_digest.c_str(),
                named_digest.empty() ? "-" : named_digest.c_str(), digest_same ? 1 : 0,
                gizmo_upload.empty() ? "-" : gizmo_upload.c_str(),
                outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(), upload_same ? 1 : 0,
                outcome.edit_attempted ? 1 : 0, outcome.edit_wrote ? 1 : 0, outcome.edit_bypassed ? 1 : 0,
                outcome.edit_operator.empty() ? "-" : outcome.edit_operator.c_str(),
                outcome.edit_has_translation ? 1 : 0, outcome.edit_has_rotation ? 1 : 0);
}

void print_physics_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::AppPhysics physical = window.session().physics();
    std::printf("[PHYSICS] window op %zu has_session=%d profile=%s origin=%s substeps=%d step_seconds=%s "
                "stepper=%d advanced=%d frame=%d bones=%zu world_sha256=%s bone_sha256=%s pose_sha256=%s "
                "vertex_sha256=%s\n",
                index, physical.has_session ? 1 : 0, physical.profile.empty() ? "-" : physical.profile.c_str(),
                physical.profile_origin.empty() ? "-" : physical.profile_origin.c_str(), physical.substeps,
                number_text(physical.step_seconds).c_str(), physical.stepper ? 1 : 0, physical.advanced ? 1 : 0,
                physical.frame, physical.bones, physical.world_sha256.empty() ? "-" : physical.world_sha256.c_str(),
                physical.bone_sha256.empty() ? "-" : physical.bone_sha256.c_str(),
                physical.pose_sha256.empty() ? "-" : physical.pose_sha256.c_str(),
                physical.vertex_sha256.empty() ? "-" : physical.vertex_sha256.c_str());
}
std::string vector3_text(const mmdm::Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

void print_navigation_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome,
                               const mmdm::gui::Viewport::ViewNavigationEvents &nav_before) {
    const mmdm::gui::AppViewCamera view = window.session().view_camera();
    const mmdm::gui::AppState state = window.session().state();
    std::string named_digest;
    std::string named_problem;
    if (window.session().timeline_session() != nullptr) {
        mmdm::gui::named_edit_data_digest(*window.session().timeline_session(), &named_digest, &named_problem);
    }
    const mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::Viewport::ViewNavigationEvents nav =
        viewport != nullptr ? viewport->view_navigation_events() : mmdm::gui::Viewport::ViewNavigationEvents{};
    const std::string widget_camera = viewport != nullptr && !viewport->scene().camera_matrix_sha256.empty()
                                          ? viewport->scene().camera_matrix_sha256
                                          : std::string();
    const mmdm::gui::AppView &step = outcome.view_nav;
    std::printf(
        "[NAV] window op %zu has_session=%d active=%d source=%s session_source=%s frame=%d "
        "pivot=(%s) yaw=%s pitch=%s distance=%s "
        "gesture=%s phase=%s button=%s dx=%s dy=%s steps=%d clamped=%d clamp=%s "
        "assembly=%s picking=%s session=%s cameras_matched=%d upload=%s widget_camera=%s "
        "nav_events=%d handled=%d fell_through=%d delivery_failures=%d "
        "undo_depth=%zu undo_cursor=%zu digest=%s\n",
        index, view.has_session ? 1 : 0, view.editor_camera ? 1 : 0,
        view.camera_source.empty() ? "-" : view.camera_source.c_str(),
        view.session_camera_source.empty() ? "-" : view.session_camera_source.c_str(), view.frame,
        vector3_text(view.pivot).c_str(), number_text(view.yaw).c_str(), number_text(view.pitch).c_str(),
        number_text(view.distance).c_str(), step.gesture.empty() ? "-" : step.gesture.c_str(),
        step.phase.empty() ? "-" : step.phase.c_str(), step.button.empty() ? "-" : step.button.c_str(),
        number_text(step.dx).c_str(), number_text(step.dy).c_str(), step.steps, step.clamped ? 1 : 0,
        step.clamp.empty() ? "-" : step.clamp.c_str(),
        view.assembly_camera_sha256.empty() ? "-" : view.assembly_camera_sha256.c_str(),
        view.picking_camera_sha256.empty() ? "-" : view.picking_camera_sha256.c_str(),
        view.session_camera_sha256.empty() ? "-" : view.session_camera_sha256.c_str(), view.cameras_matched ? 1 : 0,
        outcome.upload_scene.camera_matrix_sha256.empty() ? "-" : outcome.upload_scene.camera_matrix_sha256.c_str(),
        widget_camera.empty() ? "-" : widget_camera.c_str(), nav.events - nav_before.events,
        nav.handled - nav_before.handled, nav.fell_through - nav_before.fell_through, nav.delivery_failures,
        state.undo_depth, state.undo_cursor, named_digest.empty() ? "-" : named_digest.c_str());
}

void print_bone_pixel_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome) {
    const mmdm::gui::GizmoSession::BonePixelProjection &p = outcome.bone_pixel;
    if (!p.ok && p.error.empty())
        return;
    std::string view_text;
    std::string projection_text;
    if (p.ok) {
        for (int i = 0; i < 16; ++i) {
            if (i != 0) {
                view_text += ",";
                projection_text += ",";
            }
            view_text += number_text(p.matrices.view.m[i]);
            projection_text += number_text(p.matrices.projection.m[i]);
        }
    }
    std::printf("[PIXEL-OF] window op %zu ok=%d bone=%d name='%s' frame=%d size=%dx%d world=(%s) "
                "pixel=(%s) look_at=(%s) look_at_pixel=(%s) camera=%s view=[%s] projection=[%s] error=%s\n",
                index, p.ok ? 1 : 0, p.bone, p.bone_name.c_str(), p.frame, p.width, p.height,
                vector3_text(p.world).c_str(), (number_text(p.pixel.x) + "," + number_text(p.pixel.y)).c_str(),
                vector3_text(p.look_at).c_str(),
                (number_text(p.look_at_pixel.x) + "," + number_text(p.look_at_pixel.y)).c_str(),
                p.camera_matrix_sha256.empty() ? "-" : p.camera_matrix_sha256.c_str(), p.ok ? view_text.c_str() : "-",
                p.ok ? projection_text.c_str() : "-", p.error.empty() ? "-" : p.error.c_str());
}

void print_console_evidence(const mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::ConsolePanel *console = window.console();
    if (console == nullptr) {
        std::printf("[CONSOLE] window op %d found=0\n", static_cast<int>(index));
        return;
    }
    QString text = console->panel_text();
    text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" | "));
    std::printf("[CONSOLE] window op %d found=1 visible=%d executions=%lld text=%s\n", static_cast<int>(index),
                console->visible() ? 1 : 0, console->executions(), qPrintable(text));
}

void print_help_evidence(const mmdm::gui::MainWindow &window, std::size_t index, const mmdm::gui::AppOutcome &outcome) {
    if (outcome.help_payload.empty())
        return;
    const mmdm::gui::MainWindow::HelpDisplayReport report = window.help_display_report();
    const std::string payload = outcome.help_payload;
    const std::string payload_sha256 = mmdm::sha256_of_text(payload);
    const QString panel = window.help_panel_text();
    const std::string panel_text = panel.toStdString();
    const std::string panel_text_sha256 = mmdm::sha256_of_text(panel_text);
    QStatusBar *bar = window.findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
    const QString held = bar != nullptr ? bar->currentMessage() : QString();
    const std::string statusbar = held.toStdString();
    const std::string folded = mmdm::gui::one_line(payload);
    const bool statusbar_has_payload = !folded.empty() && statusbar.size() >= folded.size() &&
                                       statusbar.compare(statusbar.size() - folded.size(), folded.size(), folded) == 0;
    std::size_t lines = 0;
    for (const char ch : payload) {
        if (ch == '\n')
            ++lines;
    }
    const mmdm::gui::HelpDisplayDecision arm_headless = mmdm::gui::help_display_decision(true, true);
    const mmdm::gui::HelpDisplayDecision arm_hidden = mmdm::gui::help_display_decision(false, false);
    const mmdm::gui::HelpDisplayDecision arm_window = mmdm::gui::help_display_decision(false, true);
    std::printf("[HELP] window op %d kind=%s platform=%s headless=%d interactive=%d display=%s "
                "reason='%s' display_calls=%zu shown=%zu panel_found=%d panel_visible=%d "
                "payload_bytes=%zu payload_lines=%zu payload_sha256=%s panel_text_bytes=%zu "
                "panel_text_sha256=%s panel_text_matches_payload=%d statusbar_has_payload=%d "
                "truth_table=headless:%s,hidden:%s,window:%s\n",
                static_cast<int>(index), outcome.help_kind.c_str(), qPrintable(QGuiApplication::platformName()),
                report.headless ? 1 : 0, report.interactive ? 1 : 0, report.display.c_str(), report.reason.c_str(),
                report.display_calls, report.shown, report.panel_found ? 1 : 0, report.panel_visible ? 1 : 0,
                payload.size(), lines, payload_sha256.c_str(), panel_text.size(), panel_text_sha256.c_str(),
                panel_text == payload ? 1 : 0, statusbar_has_payload ? 1 : 0, arm_headless.name.c_str(),
                arm_hidden.name.c_str(), arm_window.name.c_str());
    std::printf("[HELP-PAYLOAD] window op %d kind=%s begin bytes=%zu lines=%zu sha256=%s\n", static_cast<int>(index),
                outcome.help_kind.c_str(), payload.size(), lines, payload_sha256.c_str());
    std::fputs(payload.c_str(), stdout);
    if (payload.empty() || payload.back() != '\n')
        std::fputc('\n', stdout);
    std::printf("[HELP-PAYLOAD] window op %d kind=%s end\n", static_cast<int>(index), outcome.help_kind.c_str());
}
}

namespace {
struct ProgressInstrument {
    long long ticks = 0;
    QTimer timer;
    QElapsedTimer clock;
    std::vector<mmdm::gui::AppExportProgress> events;
    long long first_event_ms = 0;
    long long last_event_ms = 0;
    bool widget_seen = false;
    bool widget_visible_during = false;
    int widget_value = 0;
    int widget_max = 0;
    int widget_low = 0;
    int widget_high = 0;
    long long widget_ahead_max = 0;
    long long widget_behind_max = 0;
    std::string widget_text;
    long long frames = 0;
    long long frame_first = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    bool per_frame = true;
    bool monotone = true;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    std::vector<long long> sequence;

    void reset() {
        ticks = 0;
        events.clear();
        first_event_ms = 0;
        last_event_ms = 0;
        widget_seen = false;
        widget_visible_during = false;
        widget_value = 0;
        widget_max = 0;
        widget_low = 0;
        widget_high = 0;
        widget_ahead_max = 0;
        widget_behind_max = 0;
        widget_text.clear();
        frames = 0;
        frame_first = 0;
        frame_last = 0;
        frame_total = 0;
        per_frame = true;
        monotone = true;
        stages = 0;
        stage.clear();
        stage_step = 0;
        stage_steps = 0;
        sequence.clear();
    }
    void arm() {
        clock.start();
        timer.start();
    }
    void disarm() { timer.stop(); }
    long long op_ms() const { return clock.elapsed(); }
    void observe(const mmdm::gui::AppExportProgress &event, const mmdm::gui::MainWindow &window) {
        if (events.empty())
            first_event_ms = clock.elapsed();
        last_event_ms = clock.elapsed();
        events.push_back(event);
        if (event.frame_kind) {
            if (frames == 0)
                frame_first = event.done;
            else {
                if (event.done < frame_last)
                    monotone = false;
                if (event.done != frame_last + 1)
                    per_frame = false;
            }
            ++frames;
            frame_last = event.done;
            frame_total = event.total;
            sequence.push_back(event.done);
        } else {
            ++stages;
            stage = event.stage;
            stage_step = event.step;
            stage_steps = event.steps;
        }
        const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
        if (feedback.widget_writes > 0) {
            if (!widget_seen)
                widget_low = feedback.widget_value;
            widget_seen = true;
            widget_value = feedback.widget_value;
            widget_max = feedback.widget_max;
            widget_text = feedback.widget_text.toStdString();
            widget_visible_during = widget_visible_during || feedback.widget_visible;
            if (event.frame_kind) {
                const long long ahead = static_cast<long long>(feedback.widget_value) - event.done;
                const long long behind = event.done - static_cast<long long>(feedback.widget_value);
                if (ahead > widget_ahead_max)
                    widget_ahead_max = ahead;
                if (behind > widget_behind_max)
                    widget_behind_max = behind;
                if (feedback.widget_value < widget_low)
                    widget_low = feedback.widget_value;
                if (feedback.widget_value > widget_high)
                    widget_high = feedback.widget_value;
            }
        }
    }
};

void print_progress_evidence(const mmdm::gui::MainWindow &window, const mmdm::gui::AppOutcome &outcome,
                             std::size_t index, long long op_ms, const ProgressInstrument &instrument) {
    const std::vector<long long> &sequence = instrument.sequence;
    std::string seq_text;
    const std::size_t n = sequence.size();
    for (std::size_t k = 0; k < n; ++k) {
        bool take = n <= 64;
        if (!take) {
            const std::size_t stride = n / 8 == 0 ? 1 : n / 8;
            take = k < 4 || k + 4 >= n || (stride != 0 && k % stride == 0);
        }
        if (!take)
            continue;
        if (!seq_text.empty())
            seq_text += ",";
        seq_text += std::to_string(sequence[k]);
    }
    if (!n)
        seq_text = "-";
    if (n > 64)
        seq_text = seq_text + ",…(" + std::to_string(n) + " lines)";

    const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
    const std::string live_widget_text = feedback.widget_text.toStdString();
    const mmdm::gui::AppExportProgressReport &report = outcome.export_progress;
    std::printf(
        "[PROGRESS] window op %d ticks=%lld op_ms=%lld events=%zu frames=%lld frame_first=%lld "
        "frame_last=%lld frame_total=%lld per_frame=%d monotone=%d stages=%lld stage=%s "
        "stage_step=%lld/%lld first_event_ms=%lld last_event_ms=%lld seq=%s "
        "widget_seen=%d widget_visible_during=%d widget_ahead_max=%lld widget_behind_max=%lld "
        "widget_low=%d widget_high=%d widget_during_value=%d "
        "widget_during_max=%d widget_during_text='%s' widget_found=%d widget_value=%d "
        "widget_max=%d widget_visible=%d widget_text='%s' feedback_wired=%d feedback_mode=%s "
        "feedback_callbacks=%lld feedback_widget_writes=%lld feedback_thrown=%lld "
        "session_frames=%lld session_first=%lld session_last=%lld session_total=%lld "
        "session_per_frame=%d session_monotone=%d session_stages=%lld session_stage=%s "
        "session_pumps=%lld session_callback_errors=%lld session_callback_error='%s'\n",
        static_cast<int>(index), instrument.ticks, op_ms, instrument.events.size(), instrument.frames,
        instrument.frame_first, instrument.frame_last, instrument.frame_total, instrument.per_frame ? 1 : 0,
        instrument.monotone ? 1 : 0, instrument.stages, instrument.stage.empty() ? "-" : instrument.stage.c_str(),
        instrument.stage_step, instrument.stage_steps, instrument.first_event_ms, instrument.last_event_ms,
        seq_text.c_str(), instrument.widget_seen ? 1 : 0, instrument.widget_visible_during ? 1 : 0,
        instrument.widget_ahead_max, instrument.widget_behind_max, instrument.widget_low, instrument.widget_high,
        instrument.widget_value, instrument.widget_max, instrument.widget_text.c_str(), feedback.widget_found ? 1 : 0,
        feedback.widget_value, feedback.widget_max, feedback.widget_visible ? 1 : 0, live_widget_text.c_str(),
        feedback.wired ? 1 : 0, feedback.mode.c_str(), feedback.callbacks, feedback.widget_writes, feedback.thrown,
        report.frame_events, report.frame_first, report.frame_done, report.frame_total, report.frame_per_frame ? 1 : 0,
        report.frame_monotone ? 1 : 0, report.stage_events, report.stage.empty() ? "-" : report.stage.c_str(),
        report.pumps, report.callback_errors, report.callback_error.empty() ? "-" : report.callback_error.c_str());
}

constexpr int kWindowProbeWaitMillis = 20000;

mmdm::gui::Viewport::ViewNavigationEvents the_navigation_events(mmdm::gui::MainWindow &window) {
    return window.viewport() != nullptr ? window.viewport()->view_navigation_events()
                                        : mmdm::gui::Viewport::ViewNavigationEvents{};
}

struct StepCounts {
    long long account_delta = 0;
    std::size_t account_lines = 0;
    long long record_delta = 0;
    std::size_t record_lines = 0;
};

StepCounts the_counts_of_one_call(std::size_t account_before, std::size_t account_after, std::size_t record_before,
                                  std::size_t record_after) {
    StepCounts counts;
    counts.account_delta = static_cast<long long>(account_after) - static_cast<long long>(account_before);
    counts.account_lines = account_after;
    counts.record_delta = static_cast<long long>(record_after) - static_cast<long long>(record_before);
    counts.record_lines = record_after;
    return counts;
}

//  这一步的标签说的是"怎么写的"，不是"做了什么"：--op 那条路交出它自己那份动词串，脚本那条路交出算子名加参数。
std::string the_label_of_a_call(const std::string &operator_name, const mmdm::Params &params) {
    std::string label = operator_name;
    for (const auto &param : params)
        label += " " + param.first + "=" + param.second;
    return label;
}

struct StepReport {
    std::string conclusion_upload_sha256;
    bool failed = false;
};

//  一条输入的那一步，事实行只有这一份：--op 与 --script 两条输入都从这里印，所以"两边的输出逐字节相同"不是
//  靠两份照着写的代码维持的。
StepReport print_the_facts_of_one_step(mmdm::gui::MainWindow &window, std::size_t index, const std::string &label,
                                       const mmdm::gui::AppOutcome &outcome, const StepCounts &counts, long long op_ms,
                                       const ProgressInstrument &instrument,
                                       const mmdm::gui::Viewport::ViewNavigationEvents &nav_before, bool headless) {
    StepReport report;
    for (const std::string &note : outcome.notes)
        std::printf("%s\n", note.c_str());
    std::printf("[STEP] window op %d %s ok=%d status=%s action=%s command=%s account_delta=%lld "
                "account_lines=%zu record_delta=%lld record_lines=%zu upload=%s viewport=%s "
                "upload_vertices=%zu upload_indices=%zu "
                "upload_frame=%d state=%s upload_error=%s message=%s\n",
                static_cast<int>(index), label.c_str(), outcome.ok ? 1 : 0, outcome.status.c_str(),
                outcome.action.c_str(), outcome.command.c_str(), counts.account_delta, counts.account_lines,
                counts.record_delta, counts.record_lines,
                outcome.upload_identity.empty() ? "-" : outcome.upload_identity.c_str(),
                viewport_identity(window).empty() ? "-" : viewport_identity(window).c_str(), outcome.upload_vertices,
                outcome.upload_indices, outcome.upload_frame, window.session().state_text().c_str(),
                outcome.upload_error.empty() ? "-" : outcome.upload_error.c_str(), outcome.message.c_str());
    print_progress_evidence(window, outcome, index, op_ms, instrument);
    {
        QStatusBar *bar = window.findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
        QString held = bar != nullptr ? bar->currentMessage() : QString();
        held.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
        std::printf("[STATUS] window op %d path=%s from_queue=%d statusbar=%s\n", static_cast<int>(index),
                    outcome.file_path.empty() ? "-" : outcome.file_path.c_str(), outcome.file_from_queue ? 1 : 0,
                    qPrintable(held));
    }
    print_console_evidence(window, index);
    print_help_evidence(window, index, outcome);
    print_physics_evidence(window, index);
    print_panel_evidence(window, index, outcome);
    print_outline_evidence(window, index, outcome);
    report.conclusion_upload_sha256 =
        outcome.upload_scene.ok ? viewport_scene_digest(outcome.upload_scene) : std::string();
    print_gizmo_evidence(window, index, outcome, report.conclusion_upload_sha256);
    bool flushed = false;
    if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
        flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
    }
    print_viewport_evidence(window, index, outcome, headless, flushed, report.conclusion_upload_sha256);
    print_timeline_evidence(window, index);
    print_timeline_live_evidence(window, index);
    print_pixels_evidence(window, index, outcome);
    print_navigation_evidence(window, index, outcome, nav_before);
    print_bone_pixel_evidence(window, index, outcome);
    if (window.viewport() != nullptr &&
        window.viewport()->view_navigation_events().delivery_failures > nav_before.delivery_failures) {
        std::fprintf(stderr, "[FAIL] window op %d %s: %s\n", static_cast<int>(index), label.c_str(),
                     window.viewport()->view_navigation_events().last_failure.c_str());
        report.failed = true;
    }
    if (!headless && !flushed && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
        std::fprintf(
            stderr,
            "[FAIL] window op %d %s: the widget did NOT hand over a new batch of bytes (the scene stayed dirty,"
            " uploads stayed at %zu) - that-the-picture-follows is broken at the real upload layer (rc=1)\n",
            static_cast<int>(index), label.c_str(), window.viewport_ledger().uploads);
        report.failed = true;
    }
    return report;
}

struct ScriptArmReport {
    bool failed = false;
    std::size_t calls = 0;
    std::size_t refused = 0;
    int exit_code = 0;
    std::string conclusion;
};

//  脚本的一次调用没有外层的 run_the_operator_call 替它把这一次调用留下的两份记录抄进答案里，探针就照那一处
//  的规矩在这里补：世代号变了才抄。不补，"两条输入读的是同一批格"这句话就不成立（[STATUS] 的 path 那格、
//  [NAV] 那一步、[GIZMO] 的 edit_* 都取自这两份记录）。
void copy_the_records_the_call_left(mmdm::gui::AppSession &session, const mmdm::gui::WindowCallObservation &call,
                                    mmdm::gui::AppOutcome *outcome) {
    const mmdm::gui::AppCarriedEvidence &carried = session.carried_evidence();
    if (carried.generation != call.carried_generation_before) {
        outcome->view_nav = carried.view_nav;
        outcome->file_path = carried.file_path;
        outcome->file_source = carried.file_source;
        outcome->file_from_queue = carried.file_from_queue;
        outcome->notes.insert(outcome->notes.end(), carried.notes.begin(), carried.notes.end());
        outcome->product_summary = carried.product_summary;
        outcome->export_progress = carried.export_progress;
        outcome->log_line = carried.log_line;
        outcome->status = carried.status;
    }
    const mmdm::gui::AppWriteBack &write_back = session.last_write_back();
    if (write_back.generation != call.write_back_generation_before) {
        outcome->edit_attempted = write_back.attempted;
        outcome->edit_wrote = write_back.wrote;
        outcome->edit_bypassed = write_back.bypassed;
        outcome->edit_operator = write_back.operator_name;
        outcome->edit_has_translation = write_back.has_translation;
        outcome->edit_has_rotation = write_back.has_rotation;
    }
}

//  --op 那条输入：一个字节都不变。方言解析、每一拍的事实行与探针自己的两条判词都在这里。
bool run_the_operations_through_the_window(mmdm::gui::MainWindow &window, const WindowProbeRequest &args, bool headless,
                                           ProgressInstrument &instrument) {
    bool failed = false;
    std::printf("[INFO] gui window probe: below are the RAW verdicts of every --op"
                " (the probe only reports facts; the expected values are judged by the tests outside - only "
                "one-line-per-trigger"
                " and a not-implemented item must name its ticket number are verdicts of the probe itself)\n");
    for (std::size_t i = 0; i < args.ops.size(); ++i) {
        const mmdm::gui::WindowOp &op = args.ops[i];
        const std::size_t account_before = window.session().session_account().size();
        const std::size_t record_before = window.session().front_end_record().size();
        instrument.reset();
        instrument.arm();
        const mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
        const mmdm::gui::AppOutcome &outcome = window.run_window_op(op);
        const std::string widget_upload_sha256 = outcome.upload_ok && window.viewport() != nullptr
                                                     ? viewport_scene_digest(window.viewport()->scene())
                                                     : std::string();
        instrument.disarm();
        const long long op_ms = instrument.op_ms();
        const std::size_t account_after = window.session().session_account().size();
        const std::size_t record_after = window.session().front_end_record().size();
        const StepCounts counts = the_counts_of_one_call(account_before, account_after, record_before, record_after);
        const StepReport facts =
            print_the_facts_of_one_step(window, i, op.text, outcome, counts, op_ms, instrument, nav_before, headless);
        if (facts.failed)
            failed = true;
        const OpCheck check = check_window_op(window, op, account_before, account_after, record_before, record_after,
                                              facts.conclusion_upload_sha256, widget_upload_sha256);
        if (!check.ok) {
            std::fprintf(stderr, "[FAIL] window op %d %s: %s\n", static_cast<int>(i), op.text.c_str(),
                         check.failure.c_str());
            failed = true;
            continue;
        }
        if (!outcome.ok) {
            const mmdm::gui::AppAction *spec =
                op.kind == mmdm::gui::WindowOpKind::Trigger ? mmdm::gui::find_app_action(op.name) : nullptr;
            const bool designed_refusal = spec != nullptr && spec->ticket != 0;
            if (!designed_refusal) {
                std::fprintf(stderr, "[FAIL] window op %d %s: the command named a refusal (rc=1): %s\n",
                             static_cast<int>(i), op.text.c_str(), outcome.message.c_str());
                failed = true;
            }
        }
    }
    return failed;
}

//  脚本那条输入：窗口那一条 Python 出口原样复用（binding 就是这扇窗口的 WindowSessionAccess），观测口只有一个，
//  接在最外层、判词与同步缝之后 —— 所以脚本里每一条最外层调用都印出与 --op 同一套事实行。
bool run_the_script_through_the_window(mmdm::gui::MainWindow &window, const WindowProbeRequest &args, bool headless,
                                       ProgressInstrument &instrument, std::size_t first_index,
                                       std::size_t *calls_made) {
    ScriptArmReport report;
    mmdm::gui::WindowSessionAccess binding(&window.session(), &window, mmdm::gui::has_a_real_window(),
                                           std::string("window_probe"));
    window.sync_viewport_size();
    std::printf("[INFO] gui window probe: the input of this run is one Python FILE (--script %s), run on this "
                "window through the same python exit the window has; the probe observes every OUTERMOST operator"
                " call it makes and prints the facts of that call (the probe only reports facts; the expected"
                " values are judged by the tests outside)\n",
                args.script_path.c_str());
    std::fflush(stdout);
    std::size_t index = first_index;
    mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
    instrument.reset();
    instrument.arm();
    //  进度那几格（first_event_ms / last_event_ms）要量的是"这一次调用期间"，与观察口那只表的零点同源：
    //  所以最外层调用一开始就重起那只表，收尾时停表。--op 那条路每一格都是这么量的。
    binding.set_call_prepare([&instrument](const std::string &) {
        instrument.reset();
        instrument.arm();
    });
    binding.set_call_observer([&](const mmdm::gui::WindowCallObservation &call) {
        instrument.disarm();
        //  这一步的答案照菜单行那一处收尾：判据那几族事实行读的是"窗口站在哪"那一份答案，而脚本的一次
        //  调用没有外层的 run_the_operator_call 替它把答案交给窗口 —— 不交，两条输入说的就是两扇不同的窗口。
        mmdm::gui::AppOutcome folded = mmdm::gui::fold_the_answer(
            window.session(), call.operator_name, call.operator_name, call.status, call.result, call.problem);
        if (call.status == mmdm::CallStatus::Ran)
            copy_the_records_the_call_left(window.session(), call, &folded);
        //  组合型算子已经把内层那条命令的答案交出来了：读那一份。自己再 fold 一份把它盖掉， --op 那条路的 action= / command= 就与这一条不同了。
        const bool read_the_inner = call.status == mmdm::CallStatus::Ran && call.the_inner_answer_landed &&
                                    !binding.the_answer_was_the_one_line_verdict();
        mmdm::gui::AppOutcome folded_here = std::move(folded);
        //  pixel_of 那一行 [PIXEL-OF] 读的是算子刚刚算出来的那份投影：两条输入都从同一处取，谁都不重算。
        if (call.operator_name == mmdm::gui::kPixelOfOperatorName && call.status == mmdm::CallStatus::Ran)
            folded_here.bone_pixel = window.the_bone_pixel();
        const mmdm::gui::AppOutcome &outcome =
            read_the_inner ? window.the_answer_in_hand() : window.land_the_inner_answer(std::move(folded_here));
        const StepCounts counts =
            the_counts_of_one_call(call.account_before, window.session().session_account().size(), call.record_before,
                                   window.session().front_end_record().size());
        const std::string label = the_label_of_a_call(call.operator_name, call.params);
        const StepReport facts = print_the_facts_of_one_step(window, index, label, outcome, counts, call.op_ms,
                                                             instrument, nav_before, headless);
        if (facts.failed)
            report.failed = true;
        if (call.status != mmdm::CallStatus::Ran || !outcome.ok) {
            ++report.refused;
            std::fprintf(stderr,
                         "[FAIL] window op %d %s: the script's call to the operator '%s' did not run (rc=1): %s\n",
                         static_cast<int>(index), label.c_str(), call.operator_name.c_str(), outcome.message.c_str());
            report.failed = true;
        }
        ++index;
        ++report.calls;
        nav_before = the_navigation_events(window);
    });
    mmdm::set_session_access(&binding);
    const mmdm::ScriptReport script = binding.script_interpreter().run(args.script_source);
    mmdm::clear_session_access();
    binding.set_call_observer(mmdm::gui::WindowCallObserver());
    instrument.disarm();
    std::fflush(stdout);
    report.exit_code = script.exit_code;
    if (!script.ready) {
        std::fprintf(stderr, "[FAIL] %s\n", script.problem.c_str());
        std::fprintf(stderr,
                     "[FAIL] gui window probe: the embedded interpreter does not start, so the script did not run;"
                     " nothing was done (rc=%d)\n",
                     mmdm::exit_code_refused());
        report.failed = true;
        report.conclusion = "the embedded interpreter does not start";
        return report.failed;
    }
    if (!script.text.empty()) {
        std::printf("%s", script.text.c_str());
        if (script.text[script.text.size() - 1] != '\n')
            std::printf("\n");
    }
    if (!script.traceback.empty())
        std::fprintf(stderr, "%s\n", script.traceback.c_str());
    if (script.refused && !script.refusal.empty())
        std::fprintf(stderr, "%s\n", script.refusal.c_str());
    if (script.exit_code != 0) {
        report.conclusion = script.refused ? "the script itself concluded refused" : "the script crashed";
        std::fprintf(stderr,
                     "[FAIL] gui window probe: the script itself concluded %s (exit %d); what follows is still"
                     " printed and this run is not green\n",
                     script.refused ? "refused" : "crashed", script.exit_code);
        report.failed = true;
    }
    std::string conclusion;
    if (!report.conclusion.empty())
        conclusion = " (" + report.conclusion + ")";
    std::printf("[INFO] gui window probe: the script (%s) drove this window: %zu outermost call(s), %zu of them"
                " refused, the script's own exit %d%s\n",
                args.script_path.c_str(), report.calls, report.refused, report.exit_code, conclusion.c_str());
    std::fflush(stdout);
    std::fflush(stderr);
    if (calls_made != nullptr)
        *calls_made = report.calls;
    return report.failed;
}

}

namespace mmdm {
namespace gui {
namespace main_detail {
int runWindowProbe(const WindowProbeRequest &args, int argc, char **argv) {
    use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    if (args.profile_given)
        window.session().set_profile(args.profile);
    const bool headless = probe_is_headless();
    if (!headless) {
        const char *env_rhi = std::getenv("MMDM_RHI_BACKEND");
        const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
        const mmdm::gui::RhiArgs resolved =
            mmdm::gui::resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
        if (!resolved.ok) {
            std::fprintf(stderr, "%s\n", resolved.error.c_str());
            std::fprintf(stderr,
                         "[FAIL] window_probe: the backend request of the real-window path is not recognised (rc=2)\n");
            return 2;
        }
        mmdm::gui::RhiRequest rhi_request = resolved.request;
        if (env_rhi != nullptr)
            rhi_request.explicit_request = true;
        if (window.viewport() != nullptr) {
            window.viewport()->set_rhi_policy(rhi_request, true);
        }
    }
    window.show();
    settle_layout(app, window);

    const QString report = mmdm::gui::smoke_report(window);
    if (!report.isEmpty()) {
        std::fprintf(stderr, "%s\n", qPrintable(report));
        std::fprintf(
            stderr,
            "[FAIL] gui window probe: the shell smoke test went red first, so the wiring probe means nothing (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }

    std::printf("[INFO] gui window probe: platform=%s window=%dx%d viewport=%dx%d key widgets=%d/%d menus=%s\n",
                qPrintable(QGuiApplication::platformName()), window.width(), window.height(),
                window.viewport() != nullptr ? window.viewport()->width() : 0,
                window.viewport() != nullptr ? window.viewport()->height() : 0,
                static_cast<int>(mmdm::gui::key_widgets().size()), static_cast<int>(mmdm::gui::key_widgets().size()),
                qPrintable(mmdm::gui::menu_titles(window)));

    std::printf("[INFO] gui window probe: the session profile selection is '%s' (--profile was given=%d; not given = "
                "the default '%s' -"
                " the window default really advances physics. The physics preview item (View menu) can switch it in "
                "the session; the state is in the"
                " [PHYSICS] line of every op and in the profile= / physics= cells of state=)\n",
                window.session().profile_choice().c_str(), args.profile_given ? 1 : 0,
                mmdm::gui::kAppSessionProfileDefault);

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n"))));
    std::fflush(stdout);

    const int clicks = language_clicks();
    for (int i = 0; i < clicks; ++i) {
        QToolButton *cell = window.findChild<QToolButton *>(QString::fromUtf8("mmdm_statusbar_language"));
        if (cell == nullptr) {
            std::fprintf(stderr,
                         "[FAIL] $MMDM_UI_LANG_CLICKS=%d: the language button cannot be found on the status bar"
                         " (mmdm_statusbar_language is not in the tree, rc=2)\n",
                         clicks);
            std::fflush(stderr);
            return 2;
        }
        cell->click();
        app.processEvents(QEventLoop::AllEvents);
    }
    if (clicks > 0) {
        const QString clicked = QString::fromUtf8("window i18n after-clicks clicks=%1").arg(clicks);
        std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, clicked)));
        std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, clicked)));
    }
    std::fflush(stdout);

    if (!headless) {
        const bool drew = window.wait_for_viewport_frames(kWindowProbeWaitMillis);
        const mmdm::gui::Viewport::Report &viewport_report =
            window.viewport() != nullptr ? window.viewport()->report() : mmdm::gui::Viewport::Report{};
        if (!drew || !viewport_report.ok) {
            const std::string failure =
                (viewport_report.attempted || !viewport_report.failure.empty())
                    ? viewport_report.failure
                    : std::string("[FAIL] gui window probe: initialize() was never called before the timeout - the "
                                  "top-level window of platform ") +
                          QGuiApplication::platformName().toStdString() +
                          " has no RHI at all. The requested backend is in $MMDM_RHI_BACKEND (default d3d11). " +
                          mmdm::gui::rhi_environment_report();
            std::fprintf(stderr, "%s", failure.c_str());
            if (!failure.empty() && failure.back() != '\n')
                std::fprintf(stderr, "\n");
            std::fprintf(stderr, "[FAIL] gui window probe: the backend assertion of the real-window path did not hold "
                                 "=> the viewport drew NOT ONE PIXEL and"
                                 " there was no upload at all (rc=1): that is the premise of the path that needs a "
                                 "real upload ledger\n");
            std::fflush(stderr);
            return 1;
        }
        std::printf("%s\n", viewport_report.line.c_str());
    }

    {
        QLabel *properties = window.findChild<QLabel *>(QString::fromUtf8("mmdm_properties_state"));
        QString properties_text;
        if (properties != nullptr) {
            properties_text = properties->text();
            properties_text.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
        }
        std::printf("[PANEL] window properties objectName=mmdm_properties_state found=%d text=%s\n",
                    properties != nullptr ? 1 : 0, qPrintable(properties_text));
    }

    const mmdm::gui::ActionReport actions = mmdm::gui::action_report(window);
    std::printf("%s\n", actions.lines.c_str());
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window)));
    std::fflush(stdout);
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n"))));
    bool failed = false;
    if (!actions.ok) {
        std::fprintf(
            stderr,
            "[FAIL] gui window probe: %zu menu actions did not pass (see the ones named above, one by one; rc=1)\n",
            actions.missing);
        failed = true;
    }

    ProgressInstrument instrument;
    instrument.timer.setInterval(1);
    QObject::connect(&instrument.timer, &QTimer::timeout, [&instrument]() { ++instrument.ticks; });
    window.set_export_progress_observer(
        [&instrument, &window](const mmdm::gui::AppExportProgress &event) { instrument.observe(event, window); });

    if (!args.ops.empty())
        failed = run_the_operations_through_the_window(window, args, headless, instrument) || failed;
    std::size_t script_calls = 0;
    if (args.script_given)
        failed =
            run_the_script_through_the_window(window, args, headless, instrument, args.ops.size(), &script_calls) ||
            failed;

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window, QString::fromUtf8("after-ops"))));
    std::fflush(stdout);

    const std::string final_upload = viewport_identity(window);
    std::printf("[STATE] window app-session %s upload=%s\n", window.session().state_text().c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

    if (args.shot_requested) {
        const int shot_vw = window.session().viewport_width();
        const int shot_vh = window.session().viewport_height();
        std::string refusal;
        if (headless) {
            refusal = "--shot needs a REAL WINDOW: this is HEADLESS (platform=" +
                      QGuiApplication::platformName().toStdString() +
                      ") - the offscreen platform plugin has no RhiBasedRendering capability => the viewport drew not "
                      "one pixel,"
                      " so what is captured is an empty shell. For a picture: set QT_QPA_PLATFORM=windows and run the "
                      "same window_probe again.";
        } else if (shot_vw <= 0 || shot_vh <= 0) {
            refusal = "--shot: the real widget pixels of the viewport are " + std::to_string(shot_vw) + "x" +
                      std::to_string(shot_vh) +
                      " (size zero) - the widget has not been laid out yet => this picture means nothing."
                      " (assembly and picking use the same pair; 0x0 is always a named refusal and a constant is never "
                      "substituted.)";
        } else if (!window.session().has_session()) {
            refusal = "--shot: there is NO SESSION yet (first File -> New Project / Import PMX . VMD,"
                      " or --op open-model:<pmx> --op open-motion:<vmd>) - "
                      "the gap registered in item 7 is exactly that there is no picture of a real window WITH a model "
                      "loaded.";
        }
        if (!refusal.empty()) {
            std::fprintf(stderr, "[FAIL] %s\n", refusal.c_str());
            std::fflush(stderr);
            failed = true;
        } else {
            mmdm::gui::ScreenshotRequest request;
            request.path = QString::fromUtf8(args.shot_path.c_str());
            request.width = window.width();
            request.height = window.height();
            std::printf("[SHOT] --shot %s: the line below is the PRODUCT ITSELF (* not a verdict *: the pixels are not "
                        "compared,"
                        " no baseline is stored, it does not enter the tools\\test.bat judgement - it is only for "
                        "checking that it looks right)\n",
                        args.shot_path.c_str());
            const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
            if (!shot.ok) {
                std::fprintf(stderr, "%s\n", qPrintable(shot.failure));
                std::fprintf(stderr,
                             "[FAIL] --shot: no product landed (rc=1; the kind of failure is in the previous line)\n");
                std::fflush(stderr);
                failed = true;
            } else {
                std::printf("%s\n", qPrintable(shot.line));
                std::printf("[INFO] --shot is not a verdict (acceptance = smoke_test):"
                            " this PNG is only for checking that it looks right; the pixels differ from machine to "
                            "machine anyway -"
                            " nothing is compared and there is no baseline.\n");
            }
            std::fflush(stdout);
        }
    }
    if (failed) {
        std::fprintf(stderr, "[FAIL] gui window probe: one of the ones named above did not hold (rc=1)\n");
        std::fflush(stderr);
        return 1;
    }
    const mmdm::gui::MainWindow::ViewportLedger final_ledger = window.viewport_ledger();
    std::printf(
        "[OK] gui window probe: actions=%zu ops=%zu account_lines=%zu record_lines=%zu viewport=%dx%d uploads=%zu "
        "ledger=%s (exactly one line per trigger, in the session's own account when the action really acted and in the "
        "front-end record otherwise; the session state, the sha256 of the bytes to upload and the real upload ledger "
        "are above)\n",
        mmdm::gui::app_actions().size(), args.ops.size() + script_calls, window.session().session_account().size(),
        window.session().front_end_record().size(), window.viewport() != nullptr ? window.viewport()->width() : 0,
        window.viewport() != nullptr ? window.viewport()->height() : 0, final_ledger.uploads,
        headless ? "unavailable(offscreen)" : "real");
    if (headless) {
        std::printf(
            "[INFO] gui window probe: headless (offscreen) gets no RHI => the upload ledger is EMPTY (ledger="
            " unavailable); what is judged here is the sha256 of the bytes to upload (the same assembly implementation "
            "that set_scene()"
            " hands over in a real window). To read the real ledger: set QT_QPA_PLATFORM=windows and run the same "
            "command again"
            " (after every op the probe waits for a REAL upload, then prints a [VIEWPORT] line + the ledger op).\n");
    } else {
        std::printf(
            "[INFO] gui window probe: real window (platform=%s) - uploads=%zu, first identity %s,"
            " last identity %s (identities changed=%s). The ledger comes from Viewport::uploads(): every record names"
            " the batch the window handed over (its identity string, the instance count and the bytes that"
            " batch carried), taken AT THE MOMENT OF UPLOAD. An empty identity is the empty scene the widget"
            " uploads when it comes up, and that one carries no bytes.\n",
            qPrintable(QGuiApplication::platformName()), final_ledger.uploads,
            final_ledger.first_identity.empty() ? "-" : final_ledger.first_identity.c_str(),
            final_ledger.last_identity.empty() ? "-" : final_ledger.last_identity.c_str(),
            (!final_ledger.first_identity.empty() && final_ledger.first_identity != final_ledger.last_identity)
                ? "true"
                : "false");
    }
    std::fflush(stdout);
    return 0;
}
}
}
}
