#include "core/env.h"
#include "core/log_line.h"

#include <QtCore/QByteArray>
#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QThread>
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
#include "host_next/python_script.h"
#include "gpu_render/viewport_rhi.h"
#include "gui/control_port.h"
#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
#include "session/content_digest.h"
#include "session/digest_sources.h"
#include "session/session_state_json.h"
#include "gui/platform_plugin.h"
#include "gui/the_beat.h"
#include "gui/python_command.h"
#include "gui/session_executor.h"
#include "gui/viewport.h"
#include "gui/shell.h"
#include "gui/time_view.h"
#include "gui/usage_text.h"
#include "report/digest.h"
#include "core/physics_profile.h"

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;
using mmdm::gui::ThePointerRequest;
using mmdm::gui::WindowScriptRequest;

namespace mmdm {
namespace gui {
namespace main_detail {}
}
}

namespace {
//  会话那一张行表里的两条读数：界面层那一份名单只报界面层注册的名字，这两条住在算子层。
const char *const kAppearanceReadingName = "appearance";
const char *const kDigestReadingName = "digest";

//  这一跑问会话的每一处都从这里走：一条读数一次调用，答案按类型交回。谁要一格就取一格 —— 算子之外没有
//  一处拿会话，也没有一处去拆答案的文本。
struct TheReadings {
    mmdm::session::AppState state;
    mmdm::session::AppAppearance picture;
    mmdm::session::AppProperties properties;
    mmdm::session::AppGizmoReading gizmo;
    std::string edit_digest;
};

mmdm::OperatorResult the_answer_of_a_reading(mmdm::host::AppSessionHost &host, mmdm::gui::WindowSessionLender &binding,
                                             const char *name, const mmdm::Params &params) {
    mmdm::OperatorResult answer;
    host.call(name, params, answer, binding.the_surface(), nullptr);
    return answer;
}

//  驱动者的一次调用：口是唯一的地方，答案自带这一次调用留下的一切。
mmdm::OperatorResult say_one_operator_call(mmdm::host::AppSessionHost &host, mmdm::gui::WindowSessionLender &binding,
                                           const std::string &name, const mmdm::Params &params) {
    return the_answer_of_a_reading(host, binding, name.c_str(), params);
}

TheReadings read_the_session(mmdm::host::AppSessionHost &host, mmdm::gui::WindowSessionLender &binding) {
    TheReadings readings;
    mmdm::OperatorResult answer = the_answer_of_a_reading(host, binding, mmdm::gui::kStateReadingName, mmdm::Params());
    if (const mmdm::session::AppState *state = answer.answer.state())
        readings.state = *state;
    answer = the_answer_of_a_reading(host, binding, kAppearanceReadingName, mmdm::Params());
    if (const mmdm::session::AppAppearance *picture = answer.answer.appearance())
        readings.picture = *picture;
    answer = the_answer_of_a_reading(host, binding, mmdm::gui::kPropertiesReadingName, mmdm::Params());
    if (const mmdm::session::AppProperties *properties = answer.answer.properties())
        readings.properties = *properties;
    answer = the_answer_of_a_reading(host, binding, mmdm::gui::kHandlesReadingName, mmdm::Params());
    if (const mmdm::session::AppGizmoReading *gizmo = answer.answer.handles())
        readings.gizmo = *gizmo;
    //  摘要那一条读的是"这一份会话此刻的字节"：帧、起帧与预览三格是钉子，探针交的就是它刚读到的那三格。
    mmdm::Params digest;
    digest["scope"] = mmdm::session::kDigestScopeEditData;
    if (readings.state.frame >= 0)
        digest["frame"] = std::to_string(readings.state.frame);
    digest["start_frame"] = std::to_string(readings.state.start_frame);
    digest["preview"] = readings.state.preview;
    answer = the_answer_of_a_reading(host, binding, kDigestReadingName, digest);
    if (const mmdm::session::AppDigest *reading = answer.answer.digest())
        readings.edit_digest = reading->value;
    return readings;
}

std::string viewport_identity(const mmdm::gui::MainWindow &window) {
    if (window.viewport() == nullptr)
        return std::string();
    return window.viewport()->scene().identity;
}

std::string number_text(double value);

bool probe_is_headless() { return QGuiApplication::platformName() == QString::fromUtf8("offscreen"); }

void print_viewport_evidence(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index,
                             bool headless, bool flushed, const std::string &conclusion_batch_sha256) {
    mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
    const mmdm::session::AppAppearance &held = reading.picture;
    const int width = viewport != nullptr ? viewport->width() : 0;
    const int height = viewport != nullptr ? viewport->height() : 0;
    const int scene_frame = viewport != nullptr ? viewport->scene().frame : -1;
    const std::string scene_upload =
        viewport != nullptr && !viewport->scene().identity.empty() ? viewport->scene().identity : std::string();
    const std::string aspect = held.aspect > 0.0f ? number_text(held.aspect) : std::string();
    const std::string camera = held.camera_matrix_sha256;
    //   视口在整窗那张图里的位置：整窗成图带面板，读视口那一片像素要先知道它落在哪。
    const QPoint in_the_window = viewport != nullptr ? viewport->mapTo(&window, QPoint(0, 0)) : QPoint(0, 0);
    std::printf(
        "[VIEWPORT] window op %d viewport=%dx%d viewport_at=%d,%d session_frame=%d scene_frame=%d scene_upload=%s "
        "conclusion_frame=%d conclusion_upload=%s conclusion_batch_sha256=%s aspect=%s camera=%s uploads=%zu "
        "upload_identity=%s upload_frame=%d upload_vertex_bytes=%zu upload_bone_matrix_bytes=%zu"
        " upload_bone_matrix_rows=%zu upload_morph_weight_bytes=%zu dirty=%d ledger=%s flushed=%d\n",
        static_cast<int>(index), width, height, in_the_window.x(), in_the_window.y(), reading.state.frame, scene_frame,
        scene_upload.empty() ? "-" : scene_upload.c_str(), held.frame,
        held.identity.empty() ? "-" : held.identity.c_str(),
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

void print_time_view_evidence(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index) {
    const mmdm::gui::TimeView *view = window.time_view();
    const int session_frame = reading.state.frame;
    const mmdm::gui::TimeView::Report report = view != nullptr ? view->report() : mmdm::gui::TimeView::Report{};
    const int cursor = view != nullptr ? view->frame() : -1;
    const bool matched = view != nullptr && cursor == session_frame;
    std::printf("[TIME-VIEW] window op %d cursor=%d frame=%d session_frame=%d matched=%d start=%d end=%d "
                "load_end=%d playing=%d rows=%d zoom=%d scroll=%d filter_all=%d line_x=%d cache=%s "
                "error=%s\n",
                static_cast<int>(index), cursor, report.frame, session_frame, matched ? 1 : 0, report.start_frame,
                report.end_frame, report.load_end_frame, report.playing ? 1 : 0, report.rows, report.zoom,
                report.scroll_frame, report.filter_all ? 1 : 0, report.line_x, report.cache.c_str(),
                report.error.empty() ? "-" : report.error.c_str());
}

void print_time_view_live_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    const mmdm::gui::TimeView *view = window.time_view();
    const mmdm::gui::TimeView::Report report = view != nullptr ? view->report() : mmdm::gui::TimeView::Report{};
    const QString range_label = live_label_text(window, mmdm::gui::TimeView::kRangeName);
    const QString time_label = live_label_text(window, mmdm::gui::TimeView::kTimeName);
    const QString data_label = live_label_text(window, mmdm::gui::TimeView::kDataName);
    std::printf("[TIME-VIEW-LIVE] window op %d range_label=%s time_label=%s data_label=%s cursor=%d range=%d..%d\n",
                static_cast<int>(index), qPrintable(range_label), qPrintable(time_label), qPrintable(data_label),
                report.frame, report.start_frame, report.end_frame);
}

void print_pixels_evidence(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index) {
    const mmdm::gui::Viewport *viewport = window.viewport();
    const int widget_width = viewport != nullptr ? viewport->width() : 0;
    const int widget_height = viewport != nullptr ? viewport->height() : 0;
    //  装配自己记下它按哪一对算出来的；拾取没有第二份可对 —— 它按次拿控件自己那一对。
    const mmdm::session::AppAppearance &held = reading.picture;
    const bool matched =
        widget_width > 0 && widget_height > 0 && held.width == widget_width && held.height == widget_height;
    const std::string assembly_aspect = held.aspect > 0.0f ? number_text(held.aspect) : std::string("-");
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

//  右键菜单那一行：这一步在那一行上开出来的菜单握着哪几项、每一步项的三格，以及这一步选了第几项、落到哪条命令。
//  读的是窗口手里那一份（与那条算子的答案同一处来源），不是从屏幕上猜的像素。
void print_row_menu_evidence(std::size_t index, const mmdm::gui::RowMenu &menu) {
    std::string items;
    for (const mmdm::gui::RowMenuItem &item : menu.items) {
        if (!items.empty())
            items += ",";
        items += item.name + ":" + (item.enabled ? "1" : "0") + ":" + (item.checked ? "1" : "0") + ":" +
                 (item.checkable ? "1" : "0");
    }
    std::printf("[ROW-MENU] window op %zu row=%s found=%d opened=%d items=%s chosen=%d landed=%s\n", index,
                menu.identity.empty() ? "-" : menu.identity.c_str(), menu.found ? 1 : 0, menu.opened ? 1 : 0,
                items.empty() ? "-" : items.c_str(), menu.chosen, menu.landed.empty() ? "-" : menu.landed.c_str());
}

void print_structure_evidence(mmdm::gui::MainWindow &window, std::size_t index) {
    mmdm::gui::StructureView *view = window.structure();
    mmdm::gui::StructureView::LiveReading reading;
    if (view != nullptr)
        reading = view->live_reading();
    std::printf("[STRUCTURE] window op %zu rows=%zu row_model_rows=%zu identities_match=%d has_selection=%d "
                "selected_identity='%s' session_identity='%s' selection_matches=%d\n",
                index, reading.rows, reading.row_model_rows, reading.identities_match_the_row_model ? 1 : 0,
                reading.has_selection ? 1 : 0, reading.selected_identity.c_str(),
                reading.session_selected_identity.c_str(), reading.selection_matches_the_session ? 1 : 0);
}

void print_gizmo_evidence(const TheReadings &reading, std::size_t index, const mmdm::session::AppOutcome &outcome) {
    const mmdm::session::AppGizmoReading &gizmo = reading.gizmo;
    const std::string &held_identity = reading.picture.identity;
    const std::string &gizmo_digest = gizmo.edit_digest;
    const std::string &named_digest = reading.edit_digest;
    const bool digest_same = !gizmo_digest.empty() && gizmo_digest == named_digest;
    //  画出来的手柄跟着选择里真正做得到的事：这一格是那一处决定自己报的，与画那一处同一个来源。
    const mmdm::session::GizmoHandleDrawing &handles = gizmo.handles;
    //  数值输入投影那几格读的是这次写回自己记下的那一份：没有写回的拍上（打字那一下）没有它，答案是那一拍
    //  自己的那句话。
    const mmdm::session::FixedAxisProjection projection =
        outcome.edit_attempted ? outcome.edit_projection : mmdm::session::FixedAxisProjection{};
    int translate_handles = 0;
    int rotate_handles = 0;
    for (const mmdm::session::GizmoHitCandidate &candidate : handles.translate.candidates)
        translate_handles += candidate.degenerate ? 0 : 1;
    for (const mmdm::session::GizmoHitCandidate &candidate : handles.rotate.candidates)
        rotate_handles += candidate.degenerate ? 0 : 1;
    std::printf(
        "[GIZMO] window op %zu gizmo_digest=%s conclusion_digest=%s digest_same=%d "
        "conclusion_upload=%s edit_attempted=%d edit_wrote=%d "
        "edit_operator=%s edit_translation=%d edit_rotation=%d "
        "handles_selected=%d handles_can_translate=%d handles_can_rotate=%d handles_families_drawn=%d "
        "handles_translate_drawn=%d handles_rotate_drawn=%d handles_translate_count=%d"
        " handles_rotate_count=%d edit_projection=%d edit_fixed_axis=%s edit_kept_degrees=%s"
        " edit_dropped_degrees=%s\n",
        index, gizmo_digest.empty() ? "-" : gizmo_digest.c_str(), named_digest.empty() ? "-" : named_digest.c_str(),
        digest_same ? 1 : 0, held_identity.empty() ? "-" : held_identity.c_str(), outcome.edit_attempted ? 1 : 0,
        outcome.edit_wrote ? 1 : 0, outcome.edit_operator.empty() ? "-" : outcome.edit_operator.c_str(),
        outcome.edit_has_translation ? 1 : 0, outcome.edit_has_rotation ? 1 : 0, handles.reading.selected,
        handles.reading.can_translate, handles.reading.can_rotate, handles.reading.families_drawn,
        handles.reading.translate_drawn ? 1 : 0, handles.reading.rotate_drawn ? 1 : 0, translate_handles,
        rotate_handles, projection.applied ? 1 : 0,
        (number_text(projection.axis.x) + "," + number_text(projection.axis.y) + "," + number_text(projection.axis.z))
            .c_str(),
        number_text(projection.kept_degrees).c_str(), number_text(projection.dropped_degrees).c_str());
}

void print_physics_evidence(const TheReadings &reading, std::size_t index) {
    const mmdm::session::AppState &physical = reading.state;
    std::printf("[PHYSICS] window op %zu profile=%s origin=%s substeps=%d step_seconds=%s "
                "stepper=%d advanced=%d frame=%d bones=%zu pose=%s\n",
                index, physical.profile.empty() ? "-" : physical.profile.c_str(),
                physical.profile_origin.empty() ? "-" : physical.profile_origin.c_str(), physical.substeps,
                number_text(physical.step_seconds).c_str(), physical.physics ? 1 : 0, physical.physics_advanced ? 1 : 0,
                physical.frame, physical.bones, physical.pose_sha256.empty() ? "-" : physical.pose_sha256.c_str());
}
std::string vector3_text(const mmdm::Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

void print_navigation_evidence(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index,
                               const mmdm::session::AppOutcome &outcome,
                               const mmdm::gui::Viewport::ViewNavigationEvents &nav_before) {
    const mmdm::session::AppViewCamera &view = reading.gizmo.view;
    const mmdm::session::AppAppearance &held = reading.picture;
    const mmdm::session::AppState &state = reading.state;
    const std::string &named_digest = reading.edit_digest;
    const mmdm::gui::Viewport *viewport = window.viewport();
    const mmdm::gui::Viewport::ViewNavigationEvents nav =
        viewport != nullptr ? viewport->view_navigation_events() : mmdm::gui::Viewport::ViewNavigationEvents{};
    const std::string widget_camera = viewport != nullptr && !viewport->scene().camera_matrix_sha256.empty()
                                          ? viewport->scene().camera_matrix_sha256
                                          : std::string();
    const mmdm::session::AppView &step = outcome.view_nav;
    std::printf("[NAV] window op %zu active=%d attached=%d source=%s scene_source=%s frame=%d "
                "pivot=(%s) yaw=%s pitch=%s distance=%s "
                "gesture=%s phase=%s button=%s dx=%s dy=%s steps=%d "
                "assembly=%s picking=%s scene=%s cameras_matched=%d upload=%s widget_camera=%s "
                "nav_events=%d handled=%d fell_through=%d delivery_failures=%d "
                "undo_depth=%zu undo_cursor=%zu digest=%s\n",
                index, view.editor_camera ? 1 : 0, view.view_attached ? 1 : 0,
                view.camera_source.empty() ? "-" : view.camera_source.c_str(),
                view.scene_camera_source.empty() ? "-" : view.scene_camera_source.c_str(), view.frame,
                vector3_text(view.pivot).c_str(), number_text(view.yaw).c_str(), number_text(view.pitch).c_str(),
                number_text(view.distance).c_str(), step.gesture.empty() ? "-" : step.gesture.c_str(),
                step.phase.empty() ? "-" : step.phase.c_str(), step.button.empty() ? "-" : step.button.c_str(),
                number_text(step.dx).c_str(), number_text(step.dy).c_str(), step.steps,
                view.assembly_camera_sha256.empty() ? "-" : view.assembly_camera_sha256.c_str(),
                view.picking_camera_sha256.empty() ? "-" : view.picking_camera_sha256.c_str(),
                view.scene_camera_sha256.empty() ? "-" : view.scene_camera_sha256.c_str(), view.cameras_matched ? 1 : 0,
                held.camera_matrix_sha256.empty() ? "-" : held.camera_matrix_sha256.c_str(),
                widget_camera.empty() ? "-" : widget_camera.c_str(), nav.events - nav_before.events,
                nav.handled - nav_before.handled, nav.fell_through - nav_before.fell_through, nav.delivery_failures,
                state.undo_depth, state.undo_cursor, named_digest.empty() ? "-" : named_digest.c_str());
}

//  相机图形那一条：这一帧画不画、选中没有、注视点落在哪个像素、圆点画多大，以及属性面板那一页读到的
//  五个数（面板的读法：角度换成度、距离换成正的）。画它、点它、读它读的是同两条事实。
void print_camera_evidence(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index) {
    const mmdm::session::AppCameraGizmo &gizmo = reading.gizmo.camera;
    const mmdm::session::AppCameraFraming &framing = reading.properties.camera;
    const mmdm::gui::PropertiesPanel *panel = window.properties();
    mmdm::gui::PropertiesPanel::LiveFields live;
    if (panel != nullptr)
        live = panel->live_fields();
    std::printf("[CAMERA] window op %zu selected=%d has_camera=%d drawn=%d frame=%d source=%s look_at=(%s) "
                "angle=(%s) distance=%s fov=%s perspective=%d pixel=(%s) radius=%s has_error=%d\n",
                index, reading.state.selected_camera ? 1 : 0, live.has_camera ? 1 : 0, gizmo.drawn ? 1 : 0, gizmo.frame,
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
}
namespace {
//  One export's instrument: the reading sampled while the probe waits, and the progress cell as it was
//  written, read after each write has happened (the probe reports facts; the tests judge them).
struct ExportInstrument {
    static constexpr long long kEverySample = 8;
    long long polls = 0;
    std::vector<long long> frames;
    bool monotone = true;
    long long last_frame = -1;
    bool widget_seen = false;
    bool widget_visible_during = false;
    int widget_value = 0;
    int widget_max = 0;
    int widget_low = 0;
    int widget_high = 0;
    long long widget_ahead_max = 0;
    long long widget_behind_max = 0;
    std::string widget_during_text;
    //  The step that started the export whose reading the top-level wait settles.
    std::size_t the_export_step = 0;
    bool an_export_was_started = false;

    void reset() {
        polls = 0;
        frames.clear();
        monotone = true;
        last_frame = -1;
        widget_seen = false;
        widget_visible_during = false;
        widget_value = 0;
        widget_max = 0;
        widget_low = 0;
        widget_high = 0;
        widget_ahead_max = 0;
        widget_behind_max = 0;
        widget_during_text.clear();
    }
    void sample(const mmdm::session::AppExportProgressReport &reading) {
        ++polls;
        if (reading.frame_done < last_frame)
            monotone = false;
        last_frame = reading.frame_done;
        if (polls % kEverySample == 1 || reading.finished)
            frames.push_back(reading.frame_done);
    }
    void observe(const mmdm::session::AppExportProgressReport &reading, const mmdm::gui::MainWindow &window) {
        const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
        if (feedback.widget_writes == 0)
            return;
        if (!widget_seen)
            widget_low = feedback.widget_value;
        widget_seen = true;
        widget_value = feedback.widget_value;
        widget_max = feedback.widget_max;
        widget_during_text = feedback.widget_text.toStdString();
        widget_visible_during = widget_visible_during || feedback.widget_visible;
        const long long ahead = static_cast<long long>(feedback.widget_value) - reading.frame_done;
        const long long behind = reading.frame_done - static_cast<long long>(feedback.widget_value);
        if (ahead > widget_ahead_max)
            widget_ahead_max = ahead;
        if (behind > widget_behind_max)
            widget_behind_max = behind;
        if (feedback.widget_value < widget_low)
            widget_low = feedback.widget_value;
        if (feedback.widget_value > widget_high)
            widget_high = feedback.widget_value;
    }
};

std::string the_frame_samples(const std::vector<long long> &samples) {
    if (samples.empty())
        return "-";
    std::string text;
    const std::size_t n = samples.size();
    for (std::size_t k = 0; k < n; ++k) {
        bool take = n <= 64;
        if (!take) {
            const std::size_t stride = n / 8 == 0 ? 1 : n / 8;
            take = k < 4 || k + 4 >= n || k % stride == 0;
        }
        if (!take)
            continue;
        if (!text.empty())
            text += ",";
        text += std::to_string(samples[k]);
    }
    return text;
}

//  One line per sample: the reading's own cells and what the progress cell holds next to them.
void print_the_export_reading(const char *kind, const mmdm::gui::MainWindow &window, std::size_t index, long long op_ms,
                              const mmdm::session::AppExportProgressReport &reading,
                              const ExportInstrument &instrument) {
    const mmdm::gui::MainWindow::ExportProgressFeedback feedback = window.export_progress_feedback();
    std::printf(
        "[%s] window op %d op_ms=%lld started=%d finished=%d ok=%d cancelled=%d frames=%lld frame_first=%lld "
        "frame_last=%lld frame_total=%lld per_frame=%d monotone=%d stages=%lld stage=%s stage_step=%lld/%lld "
        "cancel_frame=%lld product=%s product_bytes=%lld product_sha256=%s scratch=%s problem='%s' "
        "polls=%lld frame_samples=%s sampled_monotone=%d widget_seen=%d widget_visible_during=%d "
        "widget_ahead_max=%lld widget_behind_max=%lld widget_low=%d widget_high=%d widget_value=%d widget_max=%d "
        "widget_found=%d widget_text='%s' widget_during_text='%s'\n",
        kind, static_cast<int>(index), op_ms, reading.started ? 1 : 0, reading.finished ? 1 : 0, reading.ok ? 1 : 0,
        reading.cancelled ? 1 : 0, reading.frame_events, reading.frame_first, reading.frame_done, reading.frame_total,
        reading.frame_per_frame ? 1 : 0, reading.frame_monotone ? 1 : 0, reading.stage_events,
        reading.stage.empty() ? "-" : reading.stage.c_str(), reading.stage_step, reading.stage_steps,
        reading.cancel_frame, reading.product_path.empty() ? "-" : reading.product_path.c_str(), reading.product_bytes,
        reading.product_sha256.empty() ? "-" : reading.product_sha256.c_str(),
        reading.scratch.empty() ? "-" : reading.scratch.c_str(),
        reading.problem.empty() ? "-" : reading.problem.c_str(), instrument.polls,
        the_frame_samples(instrument.frames).c_str(), instrument.monotone ? 1 : 0, instrument.widget_seen ? 1 : 0,
        instrument.widget_visible_during ? 1 : 0, instrument.widget_ahead_max, instrument.widget_behind_max,
        instrument.widget_low, instrument.widget_high, feedback.widget_value, feedback.widget_max,
        feedback.widget_found ? 1 : 0, feedback.widget_text.toStdString().c_str(),
        instrument.widget_during_text.c_str());
}

//  导出作业走到哪儿是会话那一条读数的事：探针与窗口那一格读的是同一处来源，不回去翻会话。
mmdm::session::AppExportProgressReport the_progress_reading(const mmdm::gui::MainWindow &window) {
    const mmdm::OperatorAnswer answer = mmdm::gui::the_reading_answer(
        window.host(), mmdm::gui::kExportProgressReadingName, mmdm::gui::kTheWindowSurface);
    const mmdm::session::AppExportProgressReport *progress = answer.export_progress();
    return progress != nullptr ? *progress : mmdm::session::AppExportProgressReport{};
}

constexpr int kWindowProbeWaitMillis = 20000;

//  After the script: the front end waits for the export it started, turning the Qt loop so the window's own
//  progress cell keeps following the reading. The wait is bounded and the bound has a name.
bool wait_for_the_export_to_finish(mmdm::gui::MainWindow &window, ExportInstrument *instrument) {
    if (!instrument->an_export_was_started)
        return true;
    QElapsedTimer clock;
    clock.start();
    mmdm::session::AppExportProgressReport reading;
    for (;;) {
        reading = the_progress_reading(window);
        instrument->sample(reading);
        if (!reading.started || reading.finished)
            break;
        if (clock.elapsed() >= kWindowProbeWaitMillis) {
            std::fprintf(stderr,
                         "[FAIL] gui window probe: the export did not finish within %d s; its reading says: %s\n",
                         kWindowProbeWaitMillis / 1000, mmdm::session::export_progress_text(reading).c_str());
            std::fflush(stderr);
            return false;
        }
        QCoreApplication::processEvents(QEventLoop::AllEvents, 5);
        QThread::msleep(1);
    }
    window.refresh_the_widgets();
    print_the_export_reading("EXPORT", window, instrument->the_export_step, 0, reading, *instrument);
    std::fflush(stdout);
    return true;
}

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

//  一步的事实就是它那条答案：判词与"这一次调用留下了什么"都在答案里，探针不在会话上再问一遍。
mmdm::session::AppOutcome the_step_of_the_answer(const std::string &name, const mmdm::OperatorResult &answer) {
    mmdm::session::AppOutcome step = answer.record != nullptr ? *answer.record : mmdm::session::AppOutcome{};
    if (answer.record == nullptr) {
        step.command = name;
        step.action = name;
    }
    step.ok = answer.ok;
    step.status = answer.ok ? "ok" : "refused";
    step.message = mmdm::session::one_line_verdict(answer.log);
    if (!answer.ok && step.message.empty())
        step.message = name + ": the operator ran and judged it no; nothing was done";
    return step;
}

//  一步的事实行只有这一份：脚本里每一条最外层调用都从这里印。
StepReport print_the_facts_of_one_step(mmdm::gui::MainWindow &window, const TheReadings &reading, std::size_t index,
                                       const std::string &label, const mmdm::session::AppOutcome &outcome,
                                       long long op_ms, ExportInstrument &instrument,
                                       const mmdm::gui::Viewport::ViewNavigationEvents &nav_before, bool headless,
                                       const mmdm::gui::RowMenu *row_menu = nullptr) {
    StepReport report;
    //  这一批的那几格读的是"手里那一张画面"那条读数：探针与窗口交出去的是同一份。
    const mmdm::session::AppAppearance &picture = reading.picture;
    const std::size_t vertices = picture.vertices;
    const std::size_t indices = picture.indices;
    const std::string upload_error = picture.attempted && !picture.ok ? picture.problem : std::string();
    for (const std::string &note : outcome.notes)
        std::printf("%s\n", note.c_str());
    std::printf("[STEP] window op %d %s ok=%d status=%s action=%s command=%s upload=%s viewport=%s "
                "upload_vertices=%zu upload_indices=%zu "
                "upload_frame=%d state=%s upload_error=%s message=%s\n",
                static_cast<int>(index), label.c_str(), outcome.ok ? 1 : 0, outcome.status.c_str(),
                outcome.action.c_str(), outcome.command.c_str(),
                picture.identity.empty() ? "-" : picture.identity.c_str(),
                viewport_identity(window).empty() ? "-" : viewport_identity(window).c_str(), vertices, indices,
                picture.frame, mmdm::session::state_text_of(reading.state).c_str(),
                upload_error.empty() ? "-" : upload_error.c_str(), outcome.message.c_str());
    print_the_export_reading("PROGRESS", window, index, op_ms, the_progress_reading(window), instrument);
    if (outcome.ok && outcome.command == "export_baked_vmd") {
        instrument.an_export_was_started = true;
        instrument.the_export_step = index;
    }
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
    print_physics_evidence(reading, index);
    print_panel_evidence(window, index, outcome);
    print_structure_evidence(window, index);
    if (row_menu != nullptr)
        print_row_menu_evidence(index, *row_menu);
    report.conclusion_upload_sha256 = picture.ok ? picture.batch_sha256 : std::string();
    print_gizmo_evidence(reading, index, outcome);
    bool flushed = false;
    if (!headless && window.viewport() != nullptr && window.viewport()->scene_dirty()) {
        flushed = window.flush_viewport_uploads(kWindowProbeWaitMillis);
    }
    print_viewport_evidence(window, reading, index, headless, flushed, report.conclusion_upload_sha256);
    print_time_view_evidence(window, reading, index);
    print_time_view_live_evidence(window, index);
    print_pixels_evidence(window, reading, index);
    print_navigation_evidence(window, reading, index, outcome, nav_before);
    print_bone_pixel_evidence(window, index, outcome);
    print_camera_evidence(window, reading, index);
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

//  脚本那条输入：窗口那一条 Python 出口原样复用（binding 就是这扇窗口的 WindowSessionLender），观测口只有一个，
//  接在最外层、判词与同步缝之后 —— 所以脚本里每一条最外层调用都印出同一套事实行。
bool run_the_script_through_the_window(mmdm::gui::MainWindow &window, const WindowScriptRequest &args, bool headless,
                                       ExportInstrument &instrument, std::size_t *calls_made, ScriptArmReport *arm) {
    ScriptArmReport report;
    mmdm::gui::WindowSessionLender binding(window.host(), std::string("script_entry"));
    std::printf("[INFO] gui window probe: the input of this run is one Python FILE (--script %s), run on this "
                "window through the same python exit the window has; the probe observes every OUTERMOST operator"
                " call it makes and prints the facts of that call (the probe only reports facts; the expected"
                " values are judged by the tests outside)\n",
                args.script_path.c_str());
    std::fflush(stdout);
    std::size_t index = 0;
    mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
    //  观察口就是口上的一个监听者：脚本里每一条最外层调用都从这里印出同一套事实行（内层那几条由最外层一起收）。
    struct TheScriptArm final : mmdm::OperatorCallListener {
        mmdm::gui::MainWindow &window;
        mmdm::gui::WindowSessionLender &binding;
        ExportInstrument &instrument;
        mmdm::gui::Viewport::ViewNavigationEvents &nav_before;
        std::size_t &index;
        ScriptArmReport &report;
        bool headless;

        TheScriptArm(mmdm::gui::MainWindow &the_window, mmdm::gui::WindowSessionLender &the_binding,
                     ExportInstrument &the_instrument, mmdm::gui::Viewport::ViewNavigationEvents &the_nav_before,
                     std::size_t &the_index, ScriptArmReport &the_report, bool the_headless)
            : window(the_window), binding(the_binding), instrument(the_instrument), nav_before(the_nav_before),
              index(the_index), report(the_report), headless(the_headless) {}

        void note_the_call(const mmdm::OperatorCallEvent &the_call) override {
            if (the_call.depth != 1)
                return;
            //  这一步的答案照菜单行那一处收尾：判据那几族事实行读的是"窗口站在哪"那一份答案，而脚本的一次
            //  调用没有外层的 run_the_operator_call 替它把答案交给窗口 —— 不交，印出的就是一扇没被说过的窗口。
            //  答案自带这一次调用留下的那一份记录（它写下的话、点过的路径、挪过的相机、写回的那一笔）：
            //  探针把它交给窗口那一处收尾，自己不再回去翻会话。
            mmdm::session::AppOutcome step = the_step_of_the_answer(the_call.name, the_call.answer);
            //  pixel_of 那一行 [PIXEL-OF] 读的是算子刚刚算出来的那份投影：探针与算子从同一处取，谁都不重算。
            if (the_call.name == mmdm::gui::kPixelOfOperatorName && the_call.status == mmdm::CallStatus::Ran)
                step.bone_pixel = window.the_bone_pixel();
            const mmdm::session::AppOutcome &outcome = window.land_the_inner_answer(std::move(step));
            const TheReadings readings = read_the_session(window.host(), binding);
            const std::string label = the_label_of_a_call(the_call.name, the_call.params);
            //  探针只观察，不驱动画面：这一步改过会话也不替任何人取画面，要新画面的人在脚本里写一条
            //  beat_viewport，那一条在这里同样有自己的事实行。
            const mmdm::gui::RowMenu *row_menu =
                the_call.name == mmdm::gui::kStructureMenuOperatorName && the_call.status == mmdm::CallStatus::Ran
                    ? &window.the_row_menu()
                    : nullptr;
            const StepReport facts =
                print_the_facts_of_one_step(window, readings, index, label, outcome, the_call.elapsed_ms, instrument,
                                            nav_before, headless, row_menu);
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
        }
    };
    TheScriptArm the_arm(window, binding, instrument, nav_before, index, report, headless);
    mmdm::OperatorDoor::instance().listen(the_arm);
    const mmdm::OperatorDoor::ScriptAccess the_access(binding);
    const mmdm::ScriptReport script = binding.script_interpreter().run(args.script_source);
    mmdm::OperatorDoor::instance().stop_listening(the_arm);
    std::fflush(stdout);
    //  脚本跑完了才轮到这一跑的顶层等待：这扇窗口的进度格子由它自己的钟跟读数，探针只是把 Qt 循环转起来。
    if (!wait_for_the_export_to_finish(window, &instrument))
        report.failed = true;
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
//  一条 beat_viewport 再读一次那颗骨头的像素：画面只有钟与点名两处换，器械要画面也算点名。
bool hand_the_pointers_over(mmdm::gui::MainWindow &window, const WindowScriptRequest &args, QApplication &app,
                            std::size_t &index, bool headless, ExportInstrument &instrument) {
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
            pointer.phase == mmdm::ViewPointerPhase::Press
                ? QEvent::MouseButtonPress
                : (pointer.phase == mmdm::ViewPointerPhase::Drag ? QEvent::MouseMove : QEvent::MouseButtonRelease);
        const Qt::MouseButton button = pointer.phase == mmdm::ViewPointerPhase::Drag
                                           ? Qt::NoButton
                                           : (pointer.button == mmdm::ViewPointerButton::Left     ? Qt::LeftButton
                                              : pointer.button == mmdm::ViewPointerButton::Middle ? Qt::MiddleButton
                                              : pointer.button == mmdm::ViewPointerButton::Right  ? Qt::RightButton
                                                                                                  : Qt::NoButton);
        const Qt::MouseButtons buttons = pointer.phase == mmdm::ViewPointerPhase::Release ? Qt::NoButton : button;
        QMouseEvent event(type, local, global, button, buttons, modifiers);
        ThePointerArm arm;
        mmdm::OperatorDoor::instance().listen(arm);
        QCoreApplication::sendEvent(viewport, &event);
        mmdm::OperatorDoor::instance().stop_listening(arm);
        app.processEvents(QEventLoop::AllEvents);
        const mmdm::gui::MainWindow::ViewportLedger ledger = window.viewport_ledger();
        const std::string scene = viewport->scene().identity;
        std::printf("[POINTER] window pointer %zu sent=%s calls=%d name=%s params=%s ok=%d status=%s uploads=%zu"
                    " scene=%s drag_under_way=%d\n",
                    at, pointer.text.c_str(), arm.calls, arm.calls == 1 ? arm.name.c_str() : "-",
                    arm.calls == 1 ? arm.params.c_str() : "-", arm.ok ? 1 : 0, mmdm::call_status_name(arm.status),
                    ledger.uploads, scene.empty() ? "-" : scene.c_str(), viewport->a_drag_is_under_way() ? 1 : 0);
        std::fflush(stdout);
        failed = arm.calls != 1 || failed;
    }
    //  交完之后器械经口点名一条 beat_viewport（与脚本里写一条 mmdm.invoke_operator("beat_viewport") 同一条
    //  入口），再点名一次
    //  那颗骨头的像素：这一步有自己的事实行，判据按名字取它。
    mmdm::gui::WindowSessionLender binding(window.host(), std::string("pointer_arm"));
    const auto name_it = [&](const char *name, const mmdm::Params &params, bool the_projection) {
        const mmdm::gui::Viewport::ViewNavigationEvents nav_before = the_navigation_events(window);
        const mmdm::OperatorResult answer = say_one_operator_call(window.host(), binding, name, params);
        mmdm::session::AppOutcome outcome = the_step_of_the_answer(name, answer);
        if (outcome.ok && the_projection)
            outcome.bone_pixel = window.the_bone_pixel();
        const TheReadings readings = read_the_session(window.host(), binding);
        const StepReport facts = print_the_facts_of_one_step(window, readings, index, the_label_of_a_call(name, params),
                                                             outcome, 0, instrument, nav_before, headless);
        failed = facts.failed || !outcome.ok || failed;
        ++index;
    };
    name_it(mmdm::gui::kBeatViewportOperatorName, mmdm::Params(), false);
    const TheReadings after_the_beat = read_the_session(window.host(), binding);
    name_it("pixel_of", mmdm::Params{{"bone", std::to_string(after_the_beat.state.selected_bone)}}, true);
    return failed;
}

//  这一跑是"脚本在这扇窗口上驱动会话"：这一行说的是它，所以两条路（有来源 / 空会话）都印。
void open_the_session_said_so() {
    std::printf("[INFO] mmdm_gui python: the session is open in this process; the script drives it "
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
    mmdm::gui::WindowSessionLender binding(window.host(), std::string("script_entry"));
    const std::string graph_with_no_model = mmdm::session::graph_has_no_model_to_hang_on(request, args.files.model);
    if (!graph_with_no_model.empty()) {
        std::fprintf(stderr, "[FAIL] mmdm_gui python: %s\n", graph_with_no_model.c_str());
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui python: the session named by the parameters does not open, so the script did"
                     " not run; nothing was done (rc=%d)\n",
                     mmdm::exit_code_refused());
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    if (args.files.model.empty() && request.project_load_path.empty()) {
        std::printf("[INFO] mmdm_gui python: no --model and no --project-load => an EMPTY session "
                    "(the frame number and the undo stack are real; there is no geometry)\n");
        open_the_session_said_so();
        return 0;
    }
    //  会话的形状与工程路径都由算子说：工程文件走 open_project，空工程那几个格子走 open_session（它收的
    //  就是这一跑在命令行上写下的那一份声明）。驱动者手里没有第二条开会话的路。
    mmdm::Params opening;
    if (!request.project_load_path.empty()) {
        opening["path"] = request.project_load_path;
    } else {
        opening["profile"] = request.profile;
        opening["preview"] = request.preview;
        opening["start"] = std::to_string(request.start_frame);
        opening["substeps"] = std::to_string(request.substeps);
        opening["camera_aspect"] = number_text(static_cast<double>(request.camera_aspect));
        opening["frame_cache"] = request.frame_cache ? "on" : "off";
        opening["time_base"] = request.time_base;
        if (request.end_pinned)
            opening["end"] = std::to_string(request.end_frame);
        if (!request.ik_graph_path.empty())
            opening["ik_graph"] = request.ik_graph_path;
    }
    const std::string opening_name =
        request.project_load_path.empty() ? std::string("open_session") : std::string("open_project");
    const mmdm::OperatorResult opening_answer = say_one_operator_call(window.host(), binding, opening_name, opening);
    const mmdm::session::AppOutcome opened = the_step_of_the_answer(opening_name, opening_answer);
    say_one_call(opened);
    if (!opened.ok) {
        std::fprintf(stderr, "[FAIL] mmdm_gui python: %s\n", opened.message.c_str());
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui python: the session named by the parameters does not "
                     "open, so the script did not run; nothing was done (rc=%d)\n",
                     mmdm::exit_code_refused());
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    const auto call_one_operator = [&](const char *name, const std::string &path) {
        mmdm::Params params;
        params["path"] = path;
        const mmdm::OperatorResult answer = say_one_operator_call(window.host(), binding, name, params);
        const mmdm::session::AppOutcome outcome = the_step_of_the_answer(name, answer);
        say_one_call(outcome);
        if (!outcome.ok) {
            std::fprintf(stderr, "[FAIL] mmdm_gui python: %s\n", outcome.message.c_str());
            std::fprintf(stderr,
                         "[FAIL] mmdm_gui python: '%s' was refused, so the session the script would drive is not the"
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
        const mmdm::OperatorResult moved_answer = say_one_operator_call(window.host(), binding, "set_frame", params);
        const mmdm::session::AppOutcome moved = the_step_of_the_answer("set_frame", moved_answer);
        std::printf("%s\n", moved.log_line.c_str());
        if (!moved.ok) {
            std::fprintf(stderr, "[FAIL] mmdm_gui python: --frame %d: %s\n", args.frame_hint, moved.message.c_str());
            std::fprintf(stderr,
                         "[FAIL] mmdm_gui python: the session opened but --frame was "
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
    {
        //  这一跑点名的档位是一次算子调用：物理再打开时回到的就是它（与今天一样，它不动场景、不写账）。
        mmdm::gui::WindowSessionLender opening_binding(window.host(), std::string("script_entry"));
        if (args.profile_given) {
            mmdm::Params profile;
            profile["profile"] = args.profile;
            say_one_operator_call(window.host(), opening_binding, "set_profile", profile);
        }
    }
    const bool headless = probe_is_headless();
    if (!headless) {
        const char *env_rhi = mmdm::environment("MMDM_RHI_BACKEND");
        const std::string env_name = env_rhi == nullptr ? std::string() : std::string(env_rhi);
        const mmdm::gui::RhiArgs resolved =
            mmdm::gui::resolve_rhi_request(std::string(), false, env_name, env_rhi != nullptr);
        if (!resolved.ok) {
            std::fprintf(stderr, "%s\n", resolved.error.c_str());
            std::fprintf(stderr,
                         "[FAIL] mmdm_gui python: the backend request of the real-window path is not recognised "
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

    mmdm::gui::WindowSessionLender binding(window.host(), std::string("script_entry"));
    const std::string profile_now = read_the_session(window.host(), binding).state.profile;
    std::printf("[INFO] gui window probe: the session profile selection is '%s' (--profile was given=%d; not given = "
                "the default '%s' -"
                " the window default really advances physics. The physics preview item (View menu) can switch it in "
                "the session; the state is in the"
                " [PHYSICS] line of every op and in the profile= / physics= cells of state=)\n",
                profile_now.c_str(), args.profile_given ? 1 : 0, mmdm::session::kAppSessionProfileDefault);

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

    ExportInstrument instrument;
    window.set_export_progress_observer([&instrument, &window](const session::AppExportProgressReport &reading) {
        instrument.observe(reading, window);
    });

    const int session_code = open_the_session_the_parameters_name(window, args);
    if (session_code != 0)
        return session_code;

    std::size_t script_calls = 0;
    ScriptArmReport arm;
    if (args.script_given) {
        failed = run_the_script_through_the_window(window, args, headless, instrument, &script_calls, &arm) || failed;
        const mmdm::session::AppState state = read_the_session(window.host(), binding).state;
        std::printf("[INFO] mmdm_gui python: the script ran on this session; edit=%s undo=%zu/%zu frame=%d\n",
                    state.edit_identity.empty() ? "-" : state.edit_identity.c_str(), state.undo_depth,
                    state.undo_cursor, state.frame);
        std::fflush(stdout);
    }
    //  脚本摆好了这一跑要按的那一份会话（选中的骨头就在那里），真实输入才落在它上面。
    failed = hand_the_pointers_over(window, args, app, script_calls, headless, instrument) || failed;

    std::printf("%s\n", qPrintable(mmdm::gui::i18n_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::i18n_tip_report(window, QString::fromUtf8("window i18n after-ops"))));
    std::printf("%s\n", qPrintable(mmdm::gui::menu_state_report(window, QString::fromUtf8("after-ops"))));
    std::fflush(stdout);

    const std::string final_upload = viewport_identity(window);
    std::printf("[STATE] window app-session %s upload=%s\n",
                mmdm::session::state_text_of(read_the_session(window.host(), binding).state).c_str(),
                final_upload.empty() ? "-" : final_upload.c_str());
    std::fflush(stdout);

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
