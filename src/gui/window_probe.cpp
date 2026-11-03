#include "core/env.h"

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
#include "gui/time_view.h"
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
        *why = "--script " + path + ": cannot open the script: no file is there at this path";
        return false;
    }
    if (!info.isFile()) {
        *why = "--script " + path + ": cannot open the script: this path is not a file (" +
               (info.isDir() ? std::string("it is a directory") : std::string("it is not a regular file")) +
               "), and a script is read out of one file";
        return false;
    }
    QFile file(QString::fromStdString(path));
    if (!file.open(QIODevice::ReadOnly)) {
        *why = "--script " + path +
               ": cannot open the script: this file cannot be read (the run stops here, "
               "before anything was done)";
        return false;
    }
    const QByteArray bytes = file.readAll();
    file.close();
    *source = bytes.toStdString();
    return true;
}

}

namespace {

float the_number_in(const std::string &text) { return static_cast<float>(std::strtod(text.c_str(), nullptr)); }

//  --pointer 的一格：press:349.1:474.2:left:shift
//  相位 / 像素 / 按钮 / 修饰键（修饰键可以省）。认不出的那一格按名字拒绝，不猜一个默认值替它。
bool the_pointer_request(const std::string &text, ThePointerRequest *out, std::string *why) {
    std::vector<std::string> cells;
    std::string cell;
    for (const char character : text) {
        if (character == ':') {
            cells.push_back(cell);
            cell.clear();
            continue;
        }
        cell.push_back(character);
    }
    cells.push_back(cell);
    if (cells.size() < 3 || cells.size() > 5) {
        *why = "it is written phase:x:y[:button[:shift|ctrl]] (for example press:349.1:474.2:left:shift), and this one"
               " has " +
               std::to_string(cells.size()) + " cell(s)";
        return false;
    }
    ThePointerRequest request;
    if (cells[0] == "press")
        request.phase = mmdm::session::ViewPointerPhase::Press;
    else if (cells[0] == "move")
        request.phase = mmdm::session::ViewPointerPhase::Drag;
    else if (cells[0] == "release")
        request.phase = mmdm::session::ViewPointerPhase::Release;
    else {
        *why = "its phase is '" + cells[0] + "' and the ones the product knows are press / move / release";
        return false;
    }
    for (const std::size_t at : {std::size_t(1), std::size_t(2)}) {
        char *end = nullptr;
        (void)std::strtod(cells[at].c_str(), &end);
        if (cells[at].empty() || end == nullptr || *end != '\0') {
            *why = "its " + std::string(at == 1 ? "x" : "y") + " is '" + cells[at] +
                   "' and a pixel is one number (349.1, or 20)";
            return false;
        }
    }
    request.x = the_number_in(cells[1]);
    request.y = the_number_in(cells[2]);
    if (cells.size() >= 4 && !cells[3].empty()) {
        if (cells[3] == "left")
            request.button = mmdm::session::ViewPointerButton::Left;
        else if (cells[3] == "middle")
            request.button = mmdm::session::ViewPointerButton::Middle;
        else if (cells[3] == "right")
            request.button = mmdm::session::ViewPointerButton::Right;
        else {
            *why = "its button is '" + cells[3] + "' and the ones this window knows are left / middle / right";
            return false;
        }
    }
    if (cells.size() == 5 && !cells[4].empty()) {
        if (cells[4] == "shift")
            request.shift = true;
        else if (cells[4] == "ctrl")
            request.ctrl = true;
        else {
            *why = "its modifier is '" + cells[4] + "' and the ones this window knows are shift / ctrl";
            return false;
        }
    }
    request.text = text;
    *out = request;
    return true;
}

} // namespace

bool window_script_request_from(const std::string &entry_name, const mmdm::gui::EntryArgs &args,
                                WindowScriptRequest *request, std::string *message) {
    if (args.has("script")) {
        const std::string path = args.value("script");
        std::string why;
        if (!read_the_script_file(path, &request->script_source, &why)) {
            *message = "[FAIL] entry '" + entry_name + "': nothing was done; " + why +
                       " (this entry runs a script taken from ONE FILE and takes no inline source; a run with no "
                       "script starts nothing: not one [STEP] line is printed, not one window is built)";
            return false;
        }
        request->script_given = true;
        request->script_path = path;
    }
    if (!request->script_given) {
        *message = "[FAIL] entry '" + entry_name +
                   "': nothing was done; this entry has one input and it is --script "
                   "(one Python file), and not one input was given: not one [STEP] line is printed, not one "
                   "window is built";
        return false;
    }
    if (args.has("profile")) {
        const std::string profile = args.value("profile");
        if (profile.empty()) {
            *message = "[FAIL] entry '" + entry_name +
                       "': nothing was done; --profile needs a value: one "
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
                *message = "[FAIL] entry '" + entry_name + "': nothing was done; --profile " + profile +
                           ": this profile cannot be installed:" + joined +
                           " (not a single session was created; fix the path, or give a named profile)";
                return false;
            }
            if (!loaded.profile.is_named_file() && !mmdm::is_documented_builtin_profile_name(profile)) {
                *message = "[FAIL] entry '" + entry_name + "': nothing was done; --profile " + profile +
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
    if (args.has("pointer")) {
        for (const std::string &text : args.values("pointer")) {
            ThePointerRequest pointer;
            std::string why;
            if (!the_pointer_request(text, &pointer, &why)) {
                *message = "[FAIL] entry '" + entry_name + "': nothing was done; --pointer " + text + ": " + why +
                           " (not one [POINTER] line is printed, not one window is built)";
                return false;
            }
            request->pointers.push_back(pointer);
        }
    }
    if (args.has("shot")) {
        const std::string path = args.value("shot");
        if (path.empty()) {
            *message = "[FAIL] entry '" + entry_name +
                       "': nothing was done; --shot needs a PNG "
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
std::string viewport_identity(const mmdm::gui::MainWindow &window) {
    if (window.viewport() == nullptr)
        return std::string();
    return window.viewport()->scene().identity;
}

std::string number_text(double value);

bool probe_is_headless() { return QGuiApplication::platformName() == QString::fromUtf8("offscreen"); }

void print_viewport_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::session::AppOutcome &outcome,
                             bool headless, bool flushed, const std::string &conclusion_batch_sha256) {
    mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
    const mmdm::session::AppViewport &held = window.session().the_view();
    const int width = viewport != nullptr ? viewport->width() : 0;
    const int height = viewport != nullptr ? viewport->height() : 0;
    const int scene_frame = viewport != nullptr ? viewport->scene().frame : -1;
    const std::string scene_upload =
        viewport != nullptr && !viewport->scene().identity.empty() ? viewport->scene().identity : std::string();
    const std::string aspect = held.scene.aspect > 0.0f ? number_text(held.scene.aspect) : std::string();
    const std::string camera = held.scene.camera_matrix_sha256;
    //   视口在整窗那张图里的位置：整窗成图带面板，读视口那一片像素要先知道它落在哪。
    const QPoint in_the_window = viewport != nullptr ? viewport->mapTo(&window, QPoint(0, 0)) : QPoint(0, 0);
    std::printf(
        "[VIEWPORT] window op %d viewport=%dx%d viewport_at=%d,%d session_frame=%d scene_frame=%d scene_upload=%s "
        "conclusion_frame=%d conclusion_upload=%s conclusion_batch_sha256=%s aspect=%s camera=%s uploads=%zu "
        "upload_identity=%s upload_frame=%d upload_vertex_bytes=%zu upload_bone_matrix_bytes=%zu"
        " upload_bone_matrix_rows=%zu upload_morph_weight_bytes=%zu dirty=%d ledger=%s flushed=%d\n",
        static_cast<int>(index), width, height, in_the_window.x(), in_the_window.y(), window.session().state().frame,
        scene_frame, scene_upload.empty() ? "-" : scene_upload.c_str(), held.frame,
        held.scene.identity.empty() ? "-" : held.scene.identity.c_str(),
        conclusion_batch_sha256.empty() ? "-" : conclusion_batch_sha256.c_str(), aspect.empty() ? "-" : aspect.c_str(),
        camera.empty() ? "-" : camera.c_str(), ledger.uploads,
        ledger.last_identity.empty() ? "-" : ledger.last_identity.c_str(), ledger.last_scene_frame,
        ledger.last_vertex_bytes, ledger.last_bone_matrix_bytes, ledger.last_bone_matrix_rows,
        ledger.last_morph_weight_bytes, viewport != nullptr && viewport->scene_dirty() ? 1 : 0,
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

void print_time_view_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::TimeView *view = window.time_view();
    const mmdm::session::AppState state = window.session().state();
    const int session_frame = state.frame;
    const mmdm::gui::TimeView::Report report = view != nullptr ? view->report() : mmdm::gui::TimeView::Report{};
    const int cursor = view != nullptr ? view->frame() : -1;
    const bool live_says_no_session =
        live_label_text(window, mmdm::gui::TimeView::kRangeName) == mmdm::gui::i18n::tr("time_view.no_session_short");
    const bool matched =
        view != nullptr &&
        (report.has_session ? (cursor == session_frame)
                            : (!state.has_session && !report.has_session && cursor == 0 && report.rows == 0 &&
                               report.start_frame == 0 && report.end_frame == 0 && live_says_no_session));
    std::printf("[TIME-VIEW] window op %d cursor=%d frame=%d session_frame=%d matched=%d start=%d end=%d "
                "load_end=%d playing=%d has_session=%d rows=%d zoom=%d scroll=%d filter_all=%d line_x=%d cache=%s "
                "error=%s\n",
                static_cast<int>(index), cursor, report.frame, session_frame, matched ? 1 : 0, report.start_frame,
                report.end_frame, report.load_end_frame, report.playing ? 1 : 0, report.has_session ? 1 : 0,
                report.rows, report.zoom, report.scroll_frame, report.filter_all ? 1 : 0, report.line_x,
                report.cache.c_str(), report.error.empty() ? "-" : report.error.c_str());
}

void print_time_view_live_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::TimeView *view = window.time_view();
    const mmdm::gui::TimeView::Report report = view != nullptr ? view->report() : mmdm::gui::TimeView::Report{};
    const QString range_label = live_label_text(window, mmdm::gui::TimeView::kRangeName);
    const QString time_label = live_label_text(window, mmdm::gui::TimeView::kTimeName);
    const QString data_label = live_label_text(window, mmdm::gui::TimeView::kDataName);
    const bool says_no_session = range_label == mmdm::gui::i18n::tr("time_view.no_session_short");
    const bool no_session = says_no_session && !report.has_session;
    std::printf("[TIME-VIEW-LIVE] window op %d no_session=%d range_label=%s time_label=%s data_label=%s "
                "cursor=%d range=%d..%d\n",
                static_cast<int>(index), no_session ? 1 : 0, qPrintable(range_label), qPrintable(time_label),
                qPrintable(data_label), report.frame, report.start_frame, report.end_frame);
}

void print_pixels_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::session::AppOutcome &outcome) {
    (void)outcome;
    const mmdm::gui::Viewport *viewport = window.viewport();
    const int widget_width = viewport != nullptr ? viewport->width() : 0;
    const int widget_height = viewport != nullptr ? viewport->height() : 0;
    //  装配自己记下它按哪一对算出来的；拾取没有第二份可对 —— 它按次拿控件自己那一对。
    const mmdm::session::AppViewport &held = window.session().the_view();
    const bool matched =
        widget_width > 0 && widget_height > 0 && held.width == widget_width && held.height == widget_height;
    const std::string assembly_aspect = held.scene.aspect > 0.0f ? number_text(held.scene.aspect) : std::string("-");
    std::printf("[PIXELS] window op %d widget=%dx%d assembly=%dx%d matched=%d assembly_aspect=%s\n",
                static_cast<int>(index), widget_width, widget_height, held.width, held.height, matched ? 1 : 0,
                assembly_aspect.c_str());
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

void print_panel_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::session::AppOutcome &outcome) {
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

void print_structure_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    mmdm::gui::StructureView *view = window.structure();
    mmdm::gui::StructureView::LiveReading reading;
    if (view != nullptr)
        reading = view->live_reading(window.session());
    std::printf("[STRUCTURE] window op %zu rows=%zu row_model_rows=%zu identities_match=%d has_selection=%d "
                "selected_identity='%s' session_identity='%s' selection_matches=%d\n",
                index, reading.rows, reading.row_model_rows, reading.identities_match_the_row_model ? 1 : 0,
                reading.has_selection ? 1 : 0, reading.selected_identity.c_str(),
                reading.session_selected_identity.c_str(), reading.selection_matches_the_session ? 1 : 0);
}

//  编辑数据那一份摘要：探针是口的监听者，而监听者里不能再进一次口（那是一次点名的拒绝），所以这里读会话
//  自己记下的那一份 —— 与内容摘要算子同一个来源、同一个值。
void the_edit_digest_of(mmdm::session::TimelineSession &session, std::string *hex, std::string *problem) {
    *hex = session.edit_digest_now();
    if (hex->empty())
        *problem = "this session has no edit-data digest to report";
}

void print_gizmo_evidence(mmdm::gui::MainWindow &window, std::size_t index, const mmdm::session::AppOutcome &outcome,
                          const std::string &conclusion_upload_sha256) {
    mmdm::session::AppSession &session = window.session();
    const mmdm::session::AppViewport &held = session.the_view();
    mmdm::session::GizmoSession &gizmo = session.gizmo();
    std::string gizmo_digest;
    std::string gizmo_digest_problem;
    if (gizmo.has_session()) {
        the_edit_digest_of(gizmo.timeline(), &gizmo_digest, &gizmo_digest_problem);
    }
    const int frame = session.state().frame >= 0 ? session.state().frame : 0;
    std::string gizmo_upload;
    if (gizmo.has_session() && session.state().has_model) {
        const mmdm::ViewportSite site = window.the_viewport_site();
        const mmdm::session::GizmoUploadEvidence evidence = gizmo.upload_evidence(frame, site.width, site.height);
        if (evidence.ok)
            gizmo_upload = evidence.digest;
    }
    std::string named_digest;
    std::string named_problem;
    if (session.timeline_session() != nullptr) {
        the_edit_digest_of(*session.timeline_session(), &named_digest, &named_problem);
    }
    const bool digest_same = !gizmo_digest.empty() && gizmo_digest == named_digest;
    const bool upload_same =
        !gizmo_upload.empty() && !conclusion_upload_sha256.empty() && gizmo_upload == conclusion_upload_sha256;
    //  画出来的手柄跟着选择里真正做得到的事：这一格是那一处决定自己报的，与画那一处同一个来源。
    const mmdm::session::GizmoHandleDrawing handles =
        gizmo.has_session() ? gizmo.drawn_handles(window.the_viewport_site()) : mmdm::session::GizmoHandleDrawing{};
    //  数值输入投影那几格读的是这次写回自己记下的那一份：没有写回的拍上（打字那一下）没有它，答案是那一拍
    //  自己的那句话。
    const mmdm::session::FixedAxisProjection projection =
        outcome.edit_attempted ? session.last_write_back().projection : mmdm::session::FixedAxisProjection{};
    int translate_handles = 0;
    int rotate_handles = 0;
    for (const mmdm::session::GizmoHitCandidate &candidate : handles.translate.candidates)
        translate_handles += candidate.degenerate ? 0 : 1;
    for (const mmdm::session::GizmoHitCandidate &candidate : handles.rotate.candidates)
        rotate_handles += candidate.degenerate ? 0 : 1;
    std::printf(
        "[GIZMO] window op %zu gizmo_digest=%s conclusion_digest=%s digest_same=%d "
        "gizmo_upload=%s conclusion_upload=%s upload_same=%d edit_attempted=%d edit_wrote=%d "
        "edit_operator=%s edit_translation=%d edit_rotation=%d "
        "handles_selected=%d handles_can_translate=%d handles_can_rotate=%d handles_families_drawn=%d "
        "handles_translate_drawn=%d handles_rotate_drawn=%d handles_translate_count=%d"
        " handles_rotate_count=%d edit_projection=%d edit_fixed_axis=%s edit_kept_degrees=%s"
        " edit_dropped_degrees=%s\n",
        index, gizmo_digest.empty() ? "-" : gizmo_digest.c_str(), named_digest.empty() ? "-" : named_digest.c_str(),
        digest_same ? 1 : 0, gizmo_upload.empty() ? "-" : gizmo_upload.c_str(),
        held.scene.identity.empty() ? "-" : held.scene.identity.c_str(), upload_same ? 1 : 0,
        outcome.edit_attempted ? 1 : 0, outcome.edit_wrote ? 1 : 0,
        outcome.edit_operator.empty() ? "-" : outcome.edit_operator.c_str(), outcome.edit_has_translation ? 1 : 0,
        outcome.edit_has_rotation ? 1 : 0, handles.reading.selected, handles.reading.can_translate,
        handles.reading.can_rotate, handles.reading.families_drawn, handles.reading.translate_drawn ? 1 : 0,
        handles.reading.rotate_drawn ? 1 : 0, translate_handles, rotate_handles, projection.applied ? 1 : 0,
        (number_text(projection.axis.x) + "," + number_text(projection.axis.y) + "," + number_text(projection.axis.z))
            .c_str(),
        number_text(projection.kept_degrees).c_str(), number_text(projection.dropped_degrees).c_str());
}

void print_physics_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::session::AppPhysics physical = window.session().physics();
    std::printf("[PHYSICS] window op %zu has_session=%d profile=%s origin=%s substeps=%d step_seconds=%s "
                "stepper=%d advanced=%d frame=%d bones=%zu pose=%s\n",
                index, physical.has_session ? 1 : 0, physical.profile.empty() ? "-" : physical.profile.c_str(),
                physical.profile_origin.empty() ? "-" : physical.profile_origin.c_str(), physical.substeps,
                number_text(physical.step_seconds).c_str(), physical.stepper ? 1 : 0, physical.advanced ? 1 : 0,
                physical.frame, physical.bones, physical.pose_sha256.empty() ? "-" : physical.pose_sha256.c_str());
}
std::string vector3_text(const mmdm::Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

void print_navigation_evidence(mmdm::gui::MainWindow &window, std::size_t index,
                               const mmdm::session::AppOutcome &outcome,
                               const mmdm::gui::Viewport::ViewNavigationEvents &nav_before) {
    const mmdm::session::AppViewCamera view = window.session().view_camera(window.the_viewport_site());
    const mmdm::session::AppViewport &held = window.session().the_view();
    const mmdm::session::AppState state = window.session().state();
    std::string named_digest;
    std::string named_problem;
    if (window.session().timeline_session() != nullptr) {
        the_edit_digest_of(*window.session().timeline_session(), &named_digest, &named_problem);
    }
    const mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::Viewport::ViewNavigationEvents nav =
        viewport != nullptr ? viewport->view_navigation_events() : mmdm::gui::Viewport::ViewNavigationEvents{};
    const std::string widget_camera = viewport != nullptr && !viewport->scene().camera_matrix_sha256.empty()
                                          ? viewport->scene().camera_matrix_sha256
                                          : std::string();
    const mmdm::session::AppView &step = outcome.view_nav;
    std::printf("[NAV] window op %zu has_session=%d active=%d attached=%d source=%s scene_source=%s frame=%d "
                "pivot=(%s) yaw=%s pitch=%s distance=%s "
                "gesture=%s phase=%s button=%s dx=%s dy=%s steps=%d clamped=%d clamp=%s "
                "assembly=%s picking=%s scene=%s cameras_matched=%d upload=%s widget_camera=%s "
                "nav_events=%d handled=%d fell_through=%d delivery_failures=%d "
                "undo_depth=%zu undo_cursor=%zu digest=%s\n",
                index, view.has_session ? 1 : 0, view.editor_camera ? 1 : 0, view.view_attached ? 1 : 0,
                view.camera_source.empty() ? "-" : view.camera_source.c_str(),
                view.scene_camera_source.empty() ? "-" : view.scene_camera_source.c_str(), view.frame,
                vector3_text(view.pivot).c_str(), number_text(view.yaw).c_str(), number_text(view.pitch).c_str(),
                number_text(view.distance).c_str(), step.gesture.empty() ? "-" : step.gesture.c_str(),
                step.phase.empty() ? "-" : step.phase.c_str(), step.button.empty() ? "-" : step.button.c_str(),
                number_text(step.dx).c_str(), number_text(step.dy).c_str(), step.steps, step.clamped ? 1 : 0,
                step.clamp.empty() ? "-" : step.clamp.c_str(),
                view.assembly_camera_sha256.empty() ? "-" : view.assembly_camera_sha256.c_str(),
                view.picking_camera_sha256.empty() ? "-" : view.picking_camera_sha256.c_str(),
                view.scene_camera_sha256.empty() ? "-" : view.scene_camera_sha256.c_str(), view.cameras_matched ? 1 : 0,
                held.scene.camera_matrix_sha256.empty() ? "-" : held.scene.camera_matrix_sha256.c_str(),
                widget_camera.empty() ? "-" : widget_camera.c_str(), nav.events - nav_before.events,
                nav.handled - nav_before.handled, nav.fell_through - nav_before.fell_through, nav.delivery_failures,
                state.undo_depth, state.undo_cursor, named_digest.empty() ? "-" : named_digest.c_str());
}

//  相机图形那一条：这一帧画不画、选中没有、注视点落在哪个像素、圆点画多大，以及属性面板那一页读到的
//  五个数（面板的读法：角度换成度、距离换成正的）。画它、点它、读它读的是同两条事实。
void print_camera_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::session::AppCameraGizmo gizmo = window.session().camera_gizmo(window.the_viewport_site());
    const mmdm::session::AppCameraFraming framing = window.session().camera_framing();
    const mmdm::gui::PropertiesPanel *panel = window.properties();
    mmdm::gui::PropertiesPanel::LiveFields live;
    if (panel != nullptr)
        live = panel->live_fields();
    std::printf("[CAMERA] window op %zu selected=%d has_camera=%d drawn=%d frame=%d source=%s look_at=(%s) "
                "angle=(%s) distance=%s fov=%s perspective=%d pixel=(%s) radius=%s has_error=%d\n",
                index, gizmo.selected ? 1 : 0, live.has_camera ? 1 : 0, gizmo.drawn ? 1 : 0, gizmo.frame,
                gizmo.camera_source.empty() ? "-" : gizmo.camera_source.c_str(), vector3_text(framing.look_at).c_str(),
                vector3_text(framing.angle).c_str(), number_text(framing.distance).c_str(),
                number_text(framing.fov_degrees).c_str(), framing.perspective ? 1 : 0,
                (number_text(gizmo.pixel.x) + "," + number_text(gizmo.pixel.y)).c_str(),
                number_text(gizmo.radius).c_str(), gizmo.ok ? 0 : 1);
}

void print_bone_pixel_evidence(mmdm::gui::MainWindow &window, std::size_t index,
                               const mmdm::session::AppOutcome &outcome) {
    const mmdm::session::GizmoSession::BonePixelProjection &p = outcome.bone_pixel;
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

void print_help_evidence(const mmdm::gui::MainWindow &window, std::size_t index,
                         const mmdm::session::AppOutcome &outcome) {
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
    std::vector<mmdm::session::AppExportProgress> events;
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
    void observe(const mmdm::session::AppExportProgress &event, const mmdm::gui::MainWindow &window) {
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

void print_progress_evidence(const mmdm::gui::MainWindow &window, const mmdm::session::AppOutcome &outcome,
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
    const mmdm::session::AppExportProgressReport &report = outcome.export_progress;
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

//  这一步的标签说的是"怎么写的"，不是"做了什么"：脚本里那一行写成算子名加参数。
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

//  一步的事实行只有这一份：脚本里每一条最外层调用都从这里印。
StepReport print_the_facts_of_one_step(mmdm::gui::MainWindow &window, std::size_t index, const std::string &label,
                                       const mmdm::session::AppOutcome &outcome, long long op_ms,
                                       const ProgressInstrument &instrument,
                                       const mmdm::gui::Viewport::ViewNavigationEvents &nav_before, bool headless) {
    StepReport report;
    //  这一批的那几格读会话手里那一张画面（答案里不再夹带它）：探针与窗口交出去的是同一份。
    const mmdm::session::AppViewport &picture = window.session().the_view();
    const std::size_t vertices = picture.scene.instances.empty() ? 0 : picture.scene.instances[0].vertex_count;
    const std::size_t indices = picture.scene.instances.empty() ? 0 : picture.scene.instances[0].still.indices.size();
    const std::string upload_error = picture.attempted && !picture.ok ? picture.problem : std::string();
    for (const std::string &note : outcome.notes)
        std::printf("%s\n", note.c_str());
    std::printf("[STEP] window op %d %s ok=%d status=%s action=%s command=%s upload=%s viewport=%s "
                "upload_vertices=%zu upload_indices=%zu "
                "upload_frame=%d state=%s upload_error=%s message=%s\n",
                static_cast<int>(index), label.c_str(), outcome.ok ? 1 : 0, outcome.status.c_str(),
                outcome.action.c_str(), outcome.command.c_str(),
                picture.scene.identity.empty() ? "-" : picture.scene.identity.c_str(),
                viewport_identity(window).empty() ? "-" : viewport_identity(window).c_str(), vertices, indices,
                picture.frame, window.session().state_text().c_str(), upload_error.empty() ? "-" : upload_error.c_str(),
                outcome.message.c_str());
    print_progress_evidence(window, outcome, index, op_ms, instrument);
    {
        QStatusBar *bar = window.findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
        QString held = bar != nullptr ? bar->currentMessage() : QString();
        held.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
        std::printf("[STATUS] window op %d path=%s from_queue=%d statusbar=%s\n", static_cast<int>(index),
                    outcome.file_path.empty() ? "-" : outcome.file_path.c_str(), outcome.file_from_queue ? 1 : 0,
                    qPrintable(held));
    }
    {
        QString title = window.windowTitle();
        title.replace(QString::fromUtf8("\n"), QString::fromUtf8(" / "));
        title.replace(QString::fromUtf8("'"), QString::fromUtf8("\\'"));
        std::printf("[TITLE] window op %d title='%s'\n", static_cast<int>(index), qPrintable(title));
    }
    print_console_evidence(window, index);
    print_help_evidence(window, index, outcome);
    print_physics_evidence(window, index);
    print_panel_evidence(window, index, outcome);
    print_structure_evidence(window, index);
    report.conclusion_upload_sha256 = picture.ok ? mmdm::session::viewport_scene_digest(picture.scene) : std::string();
    print_gizmo_evidence(window, index, outcome, report.conclusion_upload_sha256);
    bool flushed = false;
    if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
        flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
    }
    print_viewport_evidence(window, index, outcome, headless, flushed, report.conclusion_upload_sha256);
    print_time_view_evidence(window, index);
    print_time_view_live_evidence(window, index);
    print_pixels_evidence(window, index, outcome);
    print_navigation_evidence(window, index, outcome, nav_before);
    print_bone_pixel_evidence(window, index, outcome);
    print_camera_evidence(window, index);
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
        //   为什么没交出去：控件自己那一格写着理由（喂给"画面对不上"这一句，否则只剩一个数字）。
        if (!window.viewport()->report().failure.empty())
            std::fprintf(stderr, "%s", window.viewport()->report().failure.c_str());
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
//  的规矩在这里补：记录属于这一次调用的作用域才抄。不补，"两条输入读的是同一批格"这句话就不成立（[STATUS] 的
//  path 那格、[NAV] 那一步、[GIZMO] 的 edit_* 都取自这两份记录）。
void copy_the_records_the_call_left(mmdm::session::AppSession &session, mmdm::session::AppOutcome *outcome) {
    const long long the_scope = mmdm::OperatorDoor::instance().the_scope_of_this_call();
    const mmdm::session::AppCarriedEvidence &carried = session.carried_evidence();
    if (carried.door_scope == the_scope && the_scope != 0) {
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
    const mmdm::session::AppWriteBack &write_back = session.last_write_back();
    if (write_back.door_scope == the_scope && the_scope != 0) {
        outcome->edit_attempted = write_back.attempted;
        outcome->edit_wrote = write_back.wrote;
        outcome->edit_operator = write_back.operator_name;
        outcome->edit_has_translation = write_back.has_translation;
        outcome->edit_has_rotation = write_back.has_rotation;
    }
}

//  脚本那条输入：窗口那一条 Python 出口原样复用（binding 就是这扇窗口的 WindowSessionAccess），观测口只有一个，
//  接在最外层、判词与同步缝之后 —— 所以脚本里每一条最外层调用都印出同一套事实行。
bool run_the_script_through_the_window(mmdm::gui::MainWindow &window, const WindowScriptRequest &args, bool headless,
                                       ProgressInstrument &instrument, std::size_t *calls_made, ScriptArmReport *arm) {
    ScriptArmReport report;
    mmdm::gui::WindowSessionAccess binding(window.session(), &window, mmdm::gui::has_a_real_window(),
                                           std::string("script_entry"));
    std::printf("[INFO] gui window probe: the input of this run is one Python FILE (--script %s), run on this "
                "window through the same python exit the window has; the probe observes every OUTERMOST operator"
                " call it makes and prints the facts of that call (the probe only reports facts; the expected"
                " values are judged by the tests outside)\n",
                args.script_path.c_str());
    std::fflush(stdout);
    std::size_t index = 0;
    mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
    instrument.reset();
    instrument.arm();
    //  观察口就是口上的一个监听者：脚本里每一条最外层调用都从这里印出同一套事实行（内层那几条由最外层一起收）。
    struct TheScriptArm final : mmdm::OperatorCallListener {
        mmdm::gui::MainWindow &window;
        ProgressInstrument &instrument;
        mmdm::gui::Viewport::ViewNavigationEvents &nav_before;
        std::size_t &index;
        ScriptArmReport &report;
        bool headless;

        TheScriptArm(mmdm::gui::MainWindow &the_window, ProgressInstrument &the_instrument,
                     mmdm::gui::Viewport::ViewNavigationEvents &the_nav_before, std::size_t &the_index,
                     ScriptArmReport &the_report, bool the_headless)
            : window(the_window), instrument(the_instrument), nav_before(the_nav_before), index(the_index),
              report(the_report), headless(the_headless) {}

        void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
            if (the_call.depth != 1)
                return;
            instrument.disarm();
            //  这一步的答案照菜单行那一处收尾：判据那几族事实行读的是"窗口站在哪"那一份答案，而脚本的一次
            //  调用没有外层的 run_the_operator_call 替它把答案交给窗口 —— 不交，印出的就是一扇没被说过的窗口。
            mmdm::session::AppOutcome folded =
                mmdm::gui::fold_the_answer(window.session(), the_call.name, the_call.name, the_call.status,
                                           the_call.answer, the_call.answer.refusal);
            if (the_call.status == mmdm::CallStatus::Ran)
                copy_the_records_the_call_left(window.session(), &folded);
            //  组合型算子已经把内层那条命令的答案交出来了：读那一份。自己再 fold 一份把它盖掉，action= / command=
            //  就与那条命令说的不同了。
            const bool read_the_inner = the_call.status == mmdm::CallStatus::Ran && window.the_inner_command_landed();
            mmdm::session::AppOutcome folded_here = std::move(folded);
            //  pixel_of 那一行 [PIXEL-OF] 读的是算子刚刚算出来的那份投影：探针与算子从同一处取，谁都不重算。
            if (the_call.name == mmdm::gui::kPixelOfOperatorName && the_call.status == mmdm::CallStatus::Ran)
                folded_here.bone_pixel = window.the_bone_pixel();
            const mmdm::session::AppOutcome &outcome =
                read_the_inner ? window.the_answer_in_hand() : window.land_the_inner_answer(std::move(folded_here));
            const std::string label = the_label_of_a_call(the_call.name, the_call.params);
            //  探针只观察，不驱动画面：这一步改过会话也不替任何人取画面，要新画面的人在脚本里写一条 flush，
            //  那一条在这里同样有自己的事实行。
            const StepReport facts = print_the_facts_of_one_step(window, index, label, outcome, the_call.elapsed_ms,
                                                                 instrument, nav_before, headless);
            if (facts.failed)
                report.failed = true;
            if (the_call.status != mmdm::CallStatus::Ran || !outcome.ok) {
                ++report.refused;
                std::fprintf(stderr, "[FAIL] window op %d %s: the script's call to the operator '%s' did not run: %s\n",
                             static_cast<int>(index), label.c_str(), the_call.name.c_str(), outcome.message.c_str());
            }
            ++index;
            ++report.calls;
            nav_before = the_navigation_events(window);
            //  进度那几格（first_event_ms / last_event_ms）要量的是"这一次调用期间"：印完这一条就把表重新起起来，
            //  下一条最外层调用从这一刻量。
            instrument.reset();
            instrument.arm();
        }
    };
    TheScriptArm the_arm(window, instrument, nav_before, index, report, headless);
    mmdm::OperatorDoor::instance().listen(the_arm);
    mmdm::set_session_access(&binding);
    const mmdm::ScriptReport script = binding.script_interpreter().run(args.script_source);
    mmdm::clear_session_access();
    mmdm::OperatorDoor::instance().stop_listening(the_arm);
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
        report.exit_code = mmdm::exit_code_refused();
        report.conclusion = "the embedded interpreter does not start";
        return report.failed;
    }
    //  脚本的 print 已经在那一刻写到了 fd 1（capture 会写穿）：那时不再重放，同一份输出只出现一次。
    if (!script.text.empty() && !mmdm::script_stdout_was_forwarded()) {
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
    if (arm != nullptr)
        *arm = report;
    return report.failed;
}

}

namespace {

//  这一次真实输入引起的那几条调用：口上的一个监听者收最外层那一条（它里面再调的由它一起收）。
struct ThePointerArm final : mmdm::OperatorCallListener {
    int calls = 0;
    std::string name;
    std::string params;
    mmdm::CallStatus status = mmdm::CallStatus::Ran;
    bool ok = true;

    void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
        if (the_call.depth != 1)
            return;
        ++calls;
        if (calls > 1)
            return;
        name = the_call.name;
        for (const auto &cell : the_call.params) {
            if (!params.empty())
                params += ",";
            params += cell.first + "=" + cell.second;
        }
        status = the_call.status;
        ok = the_call.answer.ok;
    }
};

//  这一跑把几次真实的指针输入交给视口控件（探针扮的是那台机器，不是算子那条路），交完之后器械自己经口点名
//  一条 flush 再读一次那颗骨头的像素：画面只有常驻拍与点名两处换，器械要画面也算点名。
bool hand_the_pointers_over(mmdm::gui::MainWindow &window, const WindowScriptRequest &args, QApplication &app,
                            std::size_t &index, bool headless, ProgressInstrument &instrument) {
    if (args.pointers.empty())
        return false;
    mmdm::gui::Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        std::fprintf(stderr,
                     "[FAIL] gui window probe: --pointer: this window has no viewport widget"
                     " (mmdm_viewport is gone from the tree), so there is nowhere to put the pointer"
                     " (rc=%d)\n",
                     mmdm::exit_code_refused());
        std::fflush(stderr);
        return true;
    }
    std::printf("[INFO] gui window probe: after the script, %zu real pointer event(s) go to the viewport widget\n",
                args.pointers.size());
    std::fflush(stdout);
    bool failed = false;
    for (std::size_t at = 0; at < args.pointers.size(); ++at) {
        const ThePointerRequest &pointer = args.pointers[at];
        const QPointF local(static_cast<double>(pointer.x), static_cast<double>(pointer.y));
        const QPointF global(viewport->mapToGlobal(local.toPoint()));
        Qt::KeyboardModifiers modifiers = Qt::NoModifier;
        if (pointer.shift)
            modifiers |= Qt::ShiftModifier;
        if (pointer.ctrl)
            modifiers |= Qt::ControlModifier;
        const QEvent::Type type =
            pointer.phase == mmdm::session::ViewPointerPhase::Press
                ? QEvent::MouseButtonPress
                : (pointer.phase == mmdm::session::ViewPointerPhase::Drag ? QEvent::MouseMove
                                                                          : QEvent::MouseButtonRelease);
        const Qt::MouseButton button =
            pointer.phase == mmdm::session::ViewPointerPhase::Drag
                ? Qt::NoButton
                : (pointer.button == mmdm::session::ViewPointerButton::Left     ? Qt::LeftButton
                   : pointer.button == mmdm::session::ViewPointerButton::Middle ? Qt::MiddleButton
                   : pointer.button == mmdm::session::ViewPointerButton::Right  ? Qt::RightButton
                                                                                : Qt::NoButton);
        const Qt::MouseButtons buttons =
            pointer.phase == mmdm::session::ViewPointerPhase::Release ? Qt::NoButton : button;
        QMouseEvent event(type, local, global, button, buttons, modifiers);
        ThePointerArm arm;
        mmdm::OperatorDoor::instance().listen(arm);
        QCoreApplication::sendEvent(viewport, &event);
        mmdm::OperatorDoor::instance().stop_listening(arm);
        app.processEvents(QEventLoop::AllEvents);
        const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
        const std::string scene = viewport->scene().identity;
        std::printf("[POINTER] window pointer %zu sent=%s calls=%d name=%s params=%s ok=%d status=%s uploads=%zu"
                    " scene=%s\n",
                    at, pointer.text.c_str(), arm.calls, arm.calls == 1 ? arm.name.c_str() : "-",
                    arm.calls == 1 ? arm.params.c_str() : "-", arm.ok ? 1 : 0, mmdm::call_status_name(arm.status),
                    ledger.uploads, scene.empty() ? "-" : scene.c_str());
        std::fflush(stdout);
        failed = arm.calls != 1 || failed;
    }
    //  交完之后器械经口点名一条 flush（与脚本里写一条 mmdm.invoke_operator("flush") 同一条入口），再点名一次
    //  那颗骨头的像素：这一步有自己的事实行，判据按名字取它。
    mmdm::gui::WindowSessionAccess binding(window.session(), &window, mmdm::gui::has_a_real_window(),
                                           std::string("pointer_arm"));
    const auto name_it = [&](const char *name, const mmdm::Params &params, bool the_projection) {
        const mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
        mmdm::session::AppOutcome outcome =
            mmdm::gui::run_the_operator_call(window.session(), binding, name, params, name);
        if (outcome.ok && the_projection)
            outcome.bone_pixel = window.the_bone_pixel();
        const StepReport facts = print_the_facts_of_one_step(window, index, the_label_of_a_call(name, params), outcome,
                                                             0, instrument, nav_before, headless);
        failed = facts.failed || !outcome.ok || failed;
        ++index;
    };
    name_it(mmdm::gui::kFlushOperatorName, mmdm::Params(), false);
    name_it("pixel_of", mmdm::Params{{"bone", std::to_string(window.session().state().selected_bone)}}, true);
    return failed;
}

//  这一跑是"脚本在这扇窗口上驱动会话"：这一行说的是它，所以两条路（有来源 / 空会话）都印。
void open_the_session_said_so() {
    std::printf("[INFO] entry 'python': the session is open in this process; the script drives it "
                "through the operators (has_window=%d on platform=%s)\n",
                mmdm::gui::has_a_real_window() ? 1 : 0, qPrintable(QGuiApplication::platformName()));
    std::fflush(stdout);
}

//  一步的事实行：会话自己的那几行先说，答案那一样后说（两者都不是判词）。
void say_one_call(const mmdm::session::AppOutcome &outcome) {
    for (const std::string &note : outcome.notes)
        std::printf("%s\n", note.c_str());
    std::printf("%s\n", outcome.log_line.c_str());
    std::fflush(stdout);
}

//  会话来源那一组参数（给了就开）：窗口建好之后、脚本跑起来之前开好，于是脚本读到的是这扇窗口的会话。
//  --model 与 --motion 只是两次调用的组合：开一份会话、往池里追加一份模型、在它身上装一份动作。
//  模型那一下不再重开会话，所以它不会把动作文件再读一遍。--ik-graph 不在这条组合里：图对账到一份模型上，
//  于是它由"装模型"那一次之后装，装的地方只有一处（会话里模型落进场景的那一处），这里既不装也不丢。
int open_the_session_the_parameters_name(mmdm::gui::MainWindow &window, const WindowScriptRequest &args) {
    const mmdm::session::TimelineRequest &request = args.session_request;
    mmdm::gui::WindowSessionAccess binding(window.session(), &window, mmdm::gui::has_a_real_window(),
                                           std::string("script_entry"));
    const std::string graph_with_no_model = mmdm::session::graph_has_no_model_to_hang_on(request, args.files.model);
    if (!graph_with_no_model.empty()) {
        std::fprintf(stderr, "[FAIL] entry 'python': %s\n", graph_with_no_model.c_str());
        std::fprintf(stderr,
                     "[FAIL] entry 'python': the session named by the parameters does not open, so the script did"
                     " not run; nothing was done (rc=%d)\n",
                     mmdm::exit_code_refused());
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    if (args.files.model.empty() && request.project_load_path.empty()) {
        std::printf("[INFO] entry 'python': no --model and no --project-load => an EMPTY session "
                    "(the frame number and the undo stack are real; there is no geometry)\n");
        open_the_session_said_so();
        return 0;
    }
    const mmdm::session::AppOutcome opened = window.session().open_request(request);
    say_one_call(opened);
    if (!opened.ok) {
        std::fprintf(stderr, "[FAIL] entry 'python': %s\n", opened.message.c_str());
        std::fprintf(stderr,
                     "[FAIL] entry 'python': the session named by the parameters does not "
                     "open, so the script did not run; nothing was done (rc=%d)\n",
                     mmdm::exit_code_refused());
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    const auto call_one_operator = [&](const char *name, const std::string &path) {
        mmdm::Params params;
        params["path"] = path;
        const mmdm::session::AppOutcome outcome =
            mmdm::gui::run_the_operator_call(window.session(), binding, name, params, name);
        say_one_call(outcome);
        if (!outcome.ok) {
            std::fprintf(stderr, "[FAIL] entry 'python': %s\n", outcome.message.c_str());
            std::fprintf(stderr,
                         "[FAIL] entry 'python': '%s' was refused, so the session the script would drive is not the"
                         " one the parameters name; nothing was done (rc=%d)\n",
                         name, mmdm::exit_code_refused());
            std::fflush(stderr);
            return false;
        }
        return true;
    };
    if (!args.files.model.empty() && !call_one_operator("add_model", args.files.model))
        return mmdm::exit_code_refused();
    if (!args.files.motion.empty() && !call_one_operator("open_motion", args.files.motion))
        return mmdm::exit_code_refused();
    if (args.frame_given) {
        mmdm::Params params;
        params["frame"] = std::to_string(args.frame_hint);
        const mmdm::session::AppOutcome moved =
            mmdm::gui::run_the_operator_call(window.session(), binding, "set_frame", params, "set_frame");
        std::printf("%s\n", moved.log_line.c_str());
        if (!moved.ok) {
            std::fprintf(stderr, "[FAIL] entry 'python': --frame %d: %s\n", args.frame_hint, moved.message.c_str());
            std::fprintf(stderr,
                         "[FAIL] entry 'python': the session opened but --frame was "
                         "refused; nothing was done (rc=%d)\n",
                         mmdm::exit_code_refused());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
    }
    open_the_session_said_so();
    return 0;
}

}

namespace mmdm {
namespace gui {
namespace main_detail {
int runWindowScript(const WindowScriptRequest &args, int argc, char **argv) {
    //  脚本自己的 print 与这里的事实行共用 fd 1：不缓冲让每一次 printf 立刻整段写出去，两股字节不会在半行处交错。
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    use_offscreen_unless_overridden_or_stop();
    QApplication app(argc, argv);

    mmdm::gui::MainWindow window;
    if (args.profile_given)
        window.session().set_profile(args.profile);
    const bool headless = probe_is_headless();
    if (!headless) {
        const char *env_rhi = mmdm::environment("MMDM_RHI_BACKEND");
        const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
        const mmdm::gui::RhiArgs resolved =
            mmdm::gui::resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
        if (!resolved.ok) {
            std::fprintf(stderr, "%s\n", resolved.error.c_str());
            std::fprintf(stderr, "[FAIL] entry 'python': the backend request of the real-window path is not recognised "
                                 "(rc=2)\n");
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
                mmdm::session::kAppSessionProfileDefault);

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
        [&instrument, &window](const mmdm::session::AppExportProgress &event) { instrument.observe(event, window); });

    const int session_code = open_the_session_the_parameters_name(window, args);
    if (session_code != 0)
        return session_code;

    std::size_t script_calls = 0;
    ScriptArmReport arm;
    if (args.script_given) {
        failed = run_the_script_through_the_window(window, args, headless, instrument, &script_calls, &arm) || failed;
        const mmdm::session::AppState state = window.session().state();
        std::printf("[INFO] entry 'python': the script ran on this session; changes=%lld "
                    "undo=%zu/%zu frame=%d\n",
                    state.changes, state.undo_depth, state.undo_cursor, state.frame);
        std::fflush(stdout);
    }
    //  脚本摆好了这一跑要按的那一份会话（选中的骨头就在那里），真实输入才落在它上面。
    failed = hand_the_pointers_over(window, args, app, script_calls, headless, instrument) || failed;

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window, QString::fromUtf8("after-ops"))));
    std::fflush(stdout);

    const std::string final_upload = viewport_identity(window);
    std::printf("[STATE] window app-session %s upload=%s\n", window.session().state_text().c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

    if (args.shot_requested) {
        const mmdm::ViewportSite shot_site = window.the_viewport_site();
        const int shot_vw = shot_site.width;
        const int shot_vh = shot_site.height;
        std::string refusal;
        if (headless) {
            refusal = "--shot needs a REAL WINDOW: this is HEADLESS (platform=" +
                      QGuiApplication::platformName().toStdString() +
                      ") - the offscreen platform plugin has no RhiBasedRendering capability => the viewport drew not "
                      "one pixel,"
                      " so what is captured is an empty shell. For a picture: set QT_QPA_PLATFORM=windows and run the "
                      "same python entry again.";
        } else if (shot_vw <= 0 || shot_vh <= 0) {
            refusal = "--shot: the real widget pixels of the viewport are " + std::to_string(shot_vw) + "x" +
                      std::to_string(shot_vh) +
                      " (size zero) - the widget has not been laid out yet => this picture means nothing."
                      " (0x0 is always a named refusal and a constant is never substituted.)";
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
        std::fprintf(stderr, "[FAIL] gui window probe: one of the ones named above did not hold (rc=%d)\n",
                     arm.exit_code != 0 ? arm.exit_code : 1);
        std::fflush(stderr);
        return arm.exit_code != 0 ? arm.exit_code : 1;
    }
    const mmdm::gui::MainWindow::ViewportLedger final_ledger = window.viewport_ledger();
    std::printf(
        "[OK] gui window probe: actions=%zu ops=%zu viewport=%dx%d uploads=%zu "
        "ledger=%s (the session state, the sha256 of the bytes to upload and the real upload ledger are above)\n",
        mmdm::session::app_actions().size(), script_calls,
        window.viewport() != nullptr ? window.viewport()->width() : 0,
        window.viewport() != nullptr ? window.viewport()->height() : 0, final_ledger.uploads,
        headless ? "unavailable(offscreen)" : "real");
    if (headless) {
        std::printf(
            "[INFO] gui window probe: headless (offscreen) gets no RHI => the upload ledger is EMPTY (ledger="
            " unavailable); what is judged here is the sha256 of the bytes to upload (the same assembly implementation "
            "that set_scene()"
            " hands over in a real window). To read the real ledger: set QT_QPA_PLATFORM=windows and run the same "
            "command again"
            " (after every call the probe waits for a REAL upload, then prints a [VIEWPORT] line + the ledger).\n");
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
