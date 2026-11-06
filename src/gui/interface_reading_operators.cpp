#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"

#include "gui/capability_table.h"
#include "gui/keymap.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtGui/QAction>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeySequence>
#include <QtWidgets/QWidget>

#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"
#include "session/viewport_scene.h"

namespace mmdm {
namespace gui {

//  借条上那一份会话：界面层这组算子的实现从借条拿到它，口之外没有第二个地方把那个引用交出来。
session::AppSession &the_session_of(InteractionContext &ticket) {
    return static_cast<session::AppSession &>(ticket.writable_session);
}

//  只读借条交出的会话：读得出来，写不出去（它上面没有可写的那一份）。
const session::AppSession &the_session_this_call_reads(const ReadingContext &ticket) {
    return static_cast<const session::AppSession &>(ticket.session);
}

session::AppSession &the_session_this_call_writes(ReadingContext &ticket) {
    return the_session_of(static_cast<InteractionContext &>(ticket));
}

const char *const kStateReadingName = "state";
const char *const kRowModelReadingName = "row_model";
const char *const kTimelineReadingName = "timeline";
const char *const kExportProgressReadingName = "export_progress";
const char *const kHandlesReadingName = "handles";
const char *const kPropertiesReadingName = "properties";
const char *const kStatusReadingName = "status";

const char *const kPixelOfOperatorName = "pixel_of";
const char *const kCameraGizmoOperatorName = "camera_gizmo";
const char *const kViewportLedgerOperatorName = "viewport_ledger";
const char *const kWidgetsOperatorName = "widgets";
const char *const kRefreshWidgetsOperatorName = "refresh_widgets";
const char *const kFlushOperatorName = "flush";
const char *const kStructureViewOperatorName = "structure_view";
const char *const kKeymapOperatorName = "keymap";
const char *const kTimeViewOperatorName = "time_view";
const char *const kCapabilityTableOperatorName = "capability_table";
const char *const kDisplaySwitchesOperatorName = "display_switches";
const char *const kPanelSwitchesOperatorName = "panel_switches";
const char *const kPlaybackOperatorName = "playback";

OperatorAnswer the_reading_answer(mmdm::SessionHost &host, const std::string &name, const std::string &surface) {
    mmdm::OperatorResult answer;
    std::string problem;
    host.call(name, Params(), answer, surface, &problem);
    return answer.answer;
}

namespace {

//  拍子那几格只有这一个写法：画面那一侧的两条读数（flush 与视口账本）都读它，控件那一侧一格都没有。
//  钟与交画面的账住在宿主那一侧，控件尺寸那一格住在这扇窗口里。
std::string the_beat_cells_json(const MainWindow &window) {
    mmdm::SessionHost &host = window.host();
    return ",\"beat_handovers\":" + json::integer(static_cast<long long>(host.beat_hand_overs())) +
           ",\"geometry_handovers\":" + json::integer(static_cast<long long>(window.geometry_handovers())) +
           ",\"beat_clock\":{" + json::quote("beat_count") + ":" + json::integer(host.beat_count()) + "," +
           json::quote("schedule_lag_ms") + ":" + json::integer(host.schedule_lag_ms()) + "}";
}

//   这一族每一条都答一份文档（答案的数据那一半就是它），被拒的时候那一份只带"这一跑没有读数"，
//   不带上任何一格读数：空的那几格会被读成"读到了零"，而零格正是这几条读数最不能给的答案。
OperatorResult the_refusal(const std::string &surface, const std::string &why) {
    OperatorResult out;
    out.refuse(why);
    out.data_json = std::string("{\"surface\":") + json::quote(surface) +
                    ",\"ok\":false,\"refused\":true,\"a_reading_of_this_run\":false}";
    return out;
}

OperatorResult the_bone_pixel(const Params &params, InteractionContext &ctx) {
    OperatorResult out;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr) {
        return the_refusal(ctx.surface, missing_window_reason(kPixelOfOperatorName));
    }
    //  投影把世界推到这一帧并记下这一对像素，所以这一条拿的是带写那一半的借条。
    session::AppSession &session = the_session_of(ctx);
    int bone = -1;
    const std::string problem = param_integer(params, kPixelOfOperatorName, "bone", &bone);
    if (!problem.empty())
        return the_refusal(ctx.surface, problem);
    const session::GizmoSession::BonePixelProjection projection =
        session.gizmo().project_bone_pixel(bone, ctx.viewport);
    //  探针两条输入要印同一行 [PIXEL-OF]：那一行读的是"这一次算出来的那份投影"，两条路都从这一处取。
    window->remember_the_bone_pixel(projection);
    if (!projection.ok) {
        return the_refusal(ctx.surface, std::string(kPixelOfOperatorName) + ": refusing: bone " + std::to_string(bone) +
                                            " cannot be projected: " + projection.error + "; nothing was read");
    }
    //   两格一对地写出来（世界坐标与像素各一对），一处口误只错一格。
    out.ok = true;
    out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                    ",\"has_window\":true,\"bone\":" + json::integer(projection.bone) +
                    ",\"bone_name\":" + json::quote(projection.bone_name) +
                    ",\"frame\":" + json::integer(projection.frame) + ",\"width\":" + json::integer(projection.width) +
                    ",\"height\":" + json::integer(projection.height) +
                    ",\"world_x\":" + json::number(static_cast<double>(projection.world.x)) +
                    ",\"world_y\":" + json::number(static_cast<double>(projection.world.y)) +
                    ",\"world_z\":" + json::number(static_cast<double>(projection.world.z)) +
                    ",\"pixel_x\":" + json::number(static_cast<double>(projection.pixel.x)) +
                    ",\"pixel_y\":" + json::number(static_cast<double>(projection.pixel.y)) +
                    ",\"camera\":" + json::quote(projection.camera_source) +
                    ",\"camera_matrix_sha256\":" + json::quote(projection.camera_matrix_sha256) + "}";
    out.log.assign(
        1, log_line(LogLevel::Ok, std::string(kPixelOfOperatorName) + ": bone #" + std::to_string(projection.bone) +
                                      " " + projection.bone_name + " (frame " + std::to_string(projection.frame) +
                                      ") projects into a " + std::to_string(projection.width) + "x" +
                                      std::to_string(projection.height) + " viewport (camera " +
                                      projection.camera_source + ", matrix_sha256=" + projection.camera_matrix_sha256 +
                                      "); this is a reading: not"
                                      " one accounting line was written"));
    return out;
}

//  相机图形那一条读数：画不画、选中没有、这一帧的注视点落在哪个像素、那个圆点画多大。画它、点它与读它
//  读的是同两条事实（session/selection.h 的投影与 session/bone_overlay.h 的尺寸声明）。
OperatorResult the_camera_gizmo(const Params &params, ReadingContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一扇窗口此刻的视口与场景相机。
    OperatorResult out;
    const ReadingContext *session_context = &ctx;
    (void)session_context;
    MainWindow *window = the_window_of_this_call();
    const session::AppSession &session = the_session_this_call_reads(ctx);
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_window_reason(kCameraGizmoOperatorName));
    const session::AppCameraGizmo gizmo = session.camera_gizmo(ctx.viewport);
    if (!gizmo.ok) {
        return the_refusal(ctx.surface, std::string(kCameraGizmoOperatorName) + ": refusing: " +
                                            (gizmo.problem.empty() ? std::string("this reading has no pixel to report")
                                                                   : gizmo.problem) +
                                            "; nothing was read");
    }
    out.ok = true;
    out.data_json =
        std::string("{\"surface\":") + json::quote(ctx.surface) +
        ",\"has_window\":true,\"frame\":" + json::integer(gizmo.frame) +
        ",\"camera\":" + json::quote(gizmo.camera_source) + ",\"drawn\":" + (gizmo.drawn ? "true" : "false") +
        ",\"selected\":" + (gizmo.selected ? "true" : "false") + ",\"width\":" + json::integer(gizmo.width) +
        ",\"height\":" + json::integer(gizmo.height) + ",\"eye_x\":" + json::number(static_cast<double>(gizmo.eye.x)) +
        ",\"eye_y\":" + json::number(static_cast<double>(gizmo.eye.y)) +
        ",\"eye_z\":" + json::number(static_cast<double>(gizmo.eye.z)) +
        ",\"look_at_x\":" + json::number(static_cast<double>(gizmo.look_at.x)) +
        ",\"look_at_y\":" + json::number(static_cast<double>(gizmo.look_at.y)) +
        ",\"look_at_z\":" + json::number(static_cast<double>(gizmo.look_at.z)) +
        ",\"pixel_x\":" + json::number(static_cast<double>(gizmo.pixel.x)) +
        ",\"pixel_y\":" + json::number(static_cast<double>(gizmo.pixel.y)) +
        ",\"radius\":" + json::number(static_cast<double>(gizmo.radius)) + "}";
    out.log.assign(1,
                   log_line(LogLevel::Ok, std::string(kCameraGizmoOperatorName) + ": the scene camera's gizmo on a " +
                                              std::to_string(gizmo.width) + "x" + std::to_string(gizmo.height) +
                                              " viewport at frame " + std::to_string(gizmo.frame) + " (camera " +
                                              gizmo.camera_source + "): drawn=" + (gizmo.drawn ? "yes" : "no") +
                                              " selected=" + (gizmo.selected ? "yes" : "no") + " gaze dot at (" +
                                              json::number(static_cast<double>(gizmo.pixel.x)) + ", " +
                                              json::number(static_cast<double>(gizmo.pixel.y)) + ") with radius " +
                                              json::number(static_cast<double>(gizmo.radius)) +
                                              " px (the same declaration the pick compares against); this is a"
                                              " reading: not one accounting line was written"));
    return out;
}

std::string skin_by_model_json(const std::vector<std::size_t> &rows) {
    std::string out = "[";
    for (std::size_t at = 0; at < rows.size(); at++) {
        if (at != 0)
            out += ",";
        out += std::to_string(rows[at]);
    }
    return out + "]";
}

std::string the_empty_ledger_is_not_green(const std::string &platform) {
    return std::string(kViewportLedgerOperatorName) +
           ": refusing: the real upload ledger (Viewport::uploads()) needs a REAL WINDOW and this call has none"
           " (platform=" +
           platform +
           ") - the offscreen platform plugin has no RhiBasedRendering capability, so the viewport gets no RHI and"
           " NOT ONE upload happens. An empty ledger is NOT green here: the ledger is written when the GPU really"
           " receives a batch, so 'nothing was uploaded' and 'nobody could upload' would read the same, and 'the"
           " picture follows the session' would be judged against an emptiness no implementation can fail. Read the"
           " real ledger on a real display; nothing was read";
}

OperatorResult the_upload_ledger(const Params &params, ReadingContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一扇窗口自己的那一份上传账。
    OperatorResult out;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr) {
        return the_refusal(ctx.surface, missing_window_reason(kViewportLedgerOperatorName));
    }
    const std::string platform = QGuiApplication::platformName().toStdString();
    if (!has_a_real_window()) {
        return the_refusal(ctx.surface, the_empty_ledger_is_not_green(platform));
    }
    const MainWindow::ViewportLedger ledger = window->viewport_ledger();
    Viewport *viewport = window->viewport();
    //   这一拍蒙了几次：装配自己数的那一格，跟着窗口手上那一批走（那一批就是装配交下来的那一份场景）。
    //   上传记录不为它作证，所以这一格在没有一条上传记录时也照答 —— 不是从记录里抄来的第二个数。
    const std::size_t this_beat_skinned = viewport != nullptr ? viewport->scene().skin_count : 0;
    const std::vector<std::size_t> skinned_per_model =
        viewport != nullptr ? viewport->scene().skin_by_model : std::vector<std::size_t>();
    //   这一拍写了几份实例的顶点流：装配那条记录的长度（与 skin_count 同一处记录，不是第二个计数器）。
    const std::size_t written_streams = viewport != nullptr ? viewport->scene().written_instances.size() : 0;
    const std::size_t asset_geometry_hits = viewport != nullptr ? viewport->scene().asset_geometry_hits : 0;
    //   骨骼叠加层那三格：它们数在每一次绘制里，不住在上传记录里，所以从那一层自己手上取。
    const BoneOverlayReading overlay = viewport != nullptr ? viewport->overlay_reading() : BoneOverlayReading();
    const long long asset_parses = mmdm::model_parses();
    //   这一拍那几格（新建了几个缓冲、传了多少字节、凭什么跳过）跟着最后那一条记录走。
    session::UploadFacts facts;
    const bool a_record_exists = viewport != nullptr && !viewport->uploads().empty();
    if (a_record_exists)
        facts = viewport->uploads().back().facts;
    else
        facts.skipped =
            "not one upload record exists for this window (platform=" + platform +
            "): initialize() did not succeed, or no scene ever reached render() - the picture never moved at all,"
            " so not one upload cell of this answer is a reading of this run; the assembly's own count for the"
            " batch the window holds (skin_count) is the one cell that is";
    out.ok = true;
    out.data_json =
        std::string("{\"surface\":") + json::quote(ctx.surface) +
        ",\"has_window\":true,\"platform\":" + json::quote(platform) +
        ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) +
        ",\"first_identity\":" + json::quote(ledger.first_identity) +
        ",\"last_identity\":" + json::quote(ledger.last_identity) +
        ",\"last_scene_frame\":" + json::integer(ledger.last_scene_frame) +
        ",\"last_vertex_bytes\":" + json::integer(static_cast<long long>(ledger.last_vertex_bytes)) +
        ",\"identities_changed\":" + (ledger.first_identity == ledger.last_identity ? "false" : "true") +
        ",\"skin_count\":" + json::integer(static_cast<long long>(this_beat_skinned)) +
        ",\"skin_count_by_model\":" + skin_by_model_json(skinned_per_model) +
        ",\"vertex_stream_writes\":" + json::integer(static_cast<long long>(written_streams)) +
        ",\"asset_parses\":" + json::integer(asset_parses) +
        ",\"asset_geometry_hits\":" + json::integer(static_cast<long long>(asset_geometry_hits)) +
        ",\"created_vertex_buffers\":" + json::integer(static_cast<long long>(facts.created_vertex_buffers)) +
        ",\"created_skin_attribute_buffers\":" +
        json::integer(static_cast<long long>(facts.created_skin_attribute_buffers)) +
        ",\"created_index_buffers\":" + json::integer(static_cast<long long>(facts.created_index_buffers)) +
        ",\"created_material_buffers\":" + json::integer(static_cast<long long>(facts.created_material_buffers)) +
        ",\"created_world_line_buffers\":" + json::integer(static_cast<long long>(facts.created_world_line_buffers)) +
        ",\"created_bone_matrix_buffers\":" + json::integer(static_cast<long long>(facts.created_bone_matrix_buffers)) +
        ",\"uploaded_vertex_bytes\":" + json::integer(static_cast<long long>(facts.uploaded_vertex_bytes)) +
        ",\"uploaded_skin_attribute_bytes\":" +
        json::integer(static_cast<long long>(facts.uploaded_skin_attribute_bytes)) +
        ",\"uploaded_index_bytes\":" + json::integer(static_cast<long long>(facts.uploaded_index_bytes)) +
        ",\"uploaded_bone_matrix_bytes\":" + json::integer(static_cast<long long>(facts.uploaded_bone_matrix_bytes)) +
        ",\"uploaded_bone_matrix_rows\":" + json::integer(static_cast<long long>(facts.uploaded_bone_matrix_rows)) +
        ",\"uploaded_morph_weight_bytes\":" + json::integer(static_cast<long long>(facts.uploaded_morph_weight_bytes)) +
        ",\"bone_overlay_beats\":" + json::integer(static_cast<long long>(overlay.beats)) +
        ",\"bone_overlay_rebuilds\":" + json::integer(static_cast<long long>(overlay.rebuilds)) +
        ",\"bone_overlay_capacity_bytes\":" + json::integer(static_cast<long long>(overlay.capacity_bytes)) +
        //   拍子那几格与 flush 那一份同出一处：账本这一条是纯读，不踢拍也不写控件。
        the_beat_cells_json(*window) + ",\"skipped\":" + json::quote(facts.skipped) + "}";
    const std::string the_uploads_sentence =
        a_record_exists
            ? std::string("really uploaded ") + std::to_string(ledger.uploads) + " times (platform=" + platform +
                  "), and this is a reading: not one accounting line was written"
            : std::string("a real window (platform=") + platform +
                  ") came up, but the viewport uploaded NOT ONCE - initialize() did not succeed, or no"
                  " scene ever reached render(): that is not an empty ledger, it is the picture never"
                  " moving at all, so NOT ONE upload cell of this answer is a reading (rc=1 for"
                  " 'the picture follows')";
    out.log.assign(
        1, log_line(
               a_record_exists ? LogLevel::Ok : LogLevel::Warn,
               std::string(kViewportLedgerOperatorName) + ": " + the_uploads_sentence + "; first identity " +
                   ledger.first_identity + "; last identity " + ledger.last_identity + " (scene frame " +
                   std::to_string(ledger.last_scene_frame) + ", vertices " + std::to_string(ledger.last_vertex_bytes) +
                   " bytes); identities changed=" + (ledger.first_identity == ledger.last_identity ? "no" : "yes") +
                   "; " + session::viewport_skin_cells(this_beat_skinned, skinned_per_model, written_streams) +
                   " (how many times the assembly wrote a vertex stream for each model of the batch the window"
                   " holds, the batch total, and how many instances' vertex streams that beat wrote: the"
                   " assembly's own record, taken with the batch, not a second copy kept by an upload record);"
                   " asset_parses=" +
                   std::to_string(asset_parses) + " asset_geometry_hits=" + std::to_string(asset_geometry_hits) +
                   " (this process parsed that many model files, and that many instances of this batch hit the"
                   " asset geometry the session already held); this batch identity=" +
                   ledger.last_identity + " created_vertex_buffers=" + std::to_string(facts.created_vertex_buffers) +
                   " created_skin_attribute_buffers=" + std::to_string(facts.created_skin_attribute_buffers) +
                   " created_index_buffers=" + std::to_string(facts.created_index_buffers) +
                   " created_material_buffers=" + std::to_string(facts.created_material_buffers) +
                   " created_world_line_buffers=" + std::to_string(facts.created_world_line_buffers) +
                   " created_bone_matrix_buffers=" + std::to_string(facts.created_bone_matrix_buffers) +
                   " uploaded_vertex_bytes=" + std::to_string(facts.uploaded_vertex_bytes) +
                   " uploaded_skin_attribute_bytes=" + std::to_string(facts.uploaded_skin_attribute_bytes) +
                   " uploaded_index_bytes=" + std::to_string(facts.uploaded_index_bytes) +
                   " uploaded_bone_matrix_bytes=" + std::to_string(facts.uploaded_bone_matrix_bytes) +
                   " uploaded_bone_matrix_rows=" + std::to_string(facts.uploaded_bone_matrix_rows) +
                   " uploaded_morph_weight_bytes=" + std::to_string(facts.uploaded_morph_weight_bytes) +
                   " bone_overlay_beats=" + std::to_string(overlay.beats) +
                   " bone_overlay_rebuilds=" + std::to_string(overlay.rebuilds) +
                   " bone_overlay_capacity_bytes=" + std::to_string(overlay.capacity_bytes) +
                   " (the bone overlay's own count: how many beats it drew, how many times it rebuilt its"
                   " stream, and how many bytes its two dynamic vertex buffers hold - a beat whose inputs did not"
                   " change rebuilds nothing)"
                   " skipped=" +
                   facts.skipped));

    return out;
}

//  一条读控件的读数说不说得清自己是不是上一拍的：它读窗口那一格（自上次刷新以来跑过几条带写那一半的调用），
//  不自己再数一遍。忘掉显式刷新的人因此拿到的是一句话，而不是一个看起来对的过期答案。
std::string the_widgets_standing(const MainWindow &window) {
    const long long behind = window.writing_calls_since_the_refresh();
    if (behind <= 0)
        return "; the widgets were refreshed after the last writing call, so these cells are the session as it is"
               " now";
    return "; the session has taken " + std::to_string(behind) +
           " writing call(s) since the widgets were last refreshed, so these cells are that many calls behind what"
           " it holds - call refresh_widgets first, then read again";
}

//  这一条读数只答控件：画面那几格（那一批的身份、摘要、相机、两块像素）由 flush 与视口账本答，
//  这条答案里一个都不放。它既不取画面、也不踢拍：读控件不该让世界往前走。
OperatorResult the_live_widgets(const Params &params, ReadingContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一份控件树此刻的读数。
    OperatorResult out;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_window_reason(kWidgetsOperatorName));
    const std::string standing = the_widgets_standing(*window);
    out.ok = true;
    out.data_json = window->live_widgets_json();
    out.log.assign(1,
                   log_line(LogLevel::Ok, std::string(kWidgetsOperatorName) +
                                              ": what the live widgets hold right now (how many times they were"
                                              " refreshed, the properties panel, the help panel, the console and"
                                              " the timeline cursor; the picture's own cells are flush's and the"
                                              " viewport ledger's)" +
                                              standing + "; this is a reading: not one accounting line was written"));
    return out;
}

//  刷新控件那条算子：与最外层作用域收尾那一次是同一个函数。它不碰画面，也不踢拍。
OperatorResult the_refreshed_widgets(const Params &params, ReadingContext &ctx) {
    (void)params; // 这条算子没有参数：它把这一扇窗口的控件收敛到会话此刻的样子。
    OperatorResult out;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_window_reason(kRefreshWidgetsOperatorName));
    window->refresh_the_widgets();
    out.ok = true;
    out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) + ",\"has_window\":true}";
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kRefreshWidgetsOperatorName) +
                                                 ": this window's own cells (title, status line, menu ticks, view"
                                                 " flags, progress cells, panels, time view) now hold the session as"
                                                 " it is; not one pixel was assembled, not one beat was walked (ask"
                                                 " flush for the picture); not one byte of the session, the project"
                                                 " file or the undo stack was touched"));
    return out;
}

OperatorResult the_catch_up(MainWindow &window, const session::AppSession &session, const std::string &surface) {
    OperatorResult out;
    Viewport *viewport = window.viewport();
    if (viewport == nullptr) {
        return the_refusal(surface, std::string(kFlushOperatorName) +
                                        ": refusing: this window has no viewport widget (mmdm_viewport is gone"
                                        " from the skeleton), so there is no batch to catch up with; nothing was"
                                        " pumped");
    }
    //   具名 flush 是"现在就要画面"的唯一一处：它踢一拍（画面由拍子装、拍子交），再让事件循环画一次，然后才读视口。
    //   产品里没有时长界 —— 没跟上就是 dirty 那一格的值，不是一个超时。
    window.pump_the_beat();
    const session::ViewportScene &scene = viewport->scene();
    //   画面那几格只在这里答：那一批的身份与摘要、它站在哪一帧、它的相机、它有几份实例、它按哪一对像素装、
    //   控件此刻那一对与它是不是同一对。
    const int widget_width = viewport->width();
    const int widget_height = viewport->height();
    const session::AppViewport &held = session.the_view();
    const bool the_pair_is_the_assemblys =
        widget_width > 0 && widget_height > 0 && held.width == widget_width && held.height == widget_height;
    out.ok = true;
    out.data_json =
        std::string("{\"surface\":") + json::quote(surface) +
        ",\"has_window\":true,\"dirty\":" + (viewport->scene_dirty() ? "true" : "false") +
        ",\"frames\":" + json::integer(viewport->report().frames) + ",\"identity\":" + json::quote(scene.identity) +
        ",\"batch_sha256\":" + json::quote(session::viewport_scene_digest(scene)) +
        ",\"frame\":" + json::integer(scene.frame) +
        ",\"instances\":" + json::integer(static_cast<long long>(scene.instances.size())) +
        ",\"camera_matrix_sha256\":" + json::quote(scene.camera_matrix_sha256) +
        ",\"pixel_width\":" + json::integer(widget_width) + ",\"pixel_height\":" + json::integer(widget_height) +
        ",\"assembly_width\":" + json::integer(held.width) + ",\"assembly_height\":" + json::integer(held.height) +
        ",\"pixels_matched\":" + (the_pair_is_the_assemblys ? "true" : "false") +
        ",\"uploads\":" + json::integer(static_cast<long long>(viewport->uploads().size())) +
        //   拍子那几格住在画面这一侧：这一拍交了几次、控件尺寸变了几次，以及钟自己那两个数。
        the_beat_cells_json(window) + "}";
    out.log.assign(
        1, log_line(LogLevel::Ok, std::string(kFlushOperatorName) +
                                      ": one beat pumped; the viewport holds the batch for"
                                      " scene frame " +
                                      std::to_string(scene.frame) + ", dirty=" + (viewport->scene_dirty() ? "1" : "0") +
                                      ", frames=" + std::to_string(viewport->report().frames) +
                                      ", uploads=" + std::to_string(viewport->uploads().size()) +
                                      " - 'it has not caught up' is that"
                                      " value and not a timeout; this call moves the picture and the world with"
                                      " it: not one accounting line was written"));
    return out;
}

OperatorResult the_structure_view(const Params &params, ReadingContext &ctx) {
    (void)params;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr) {
        return the_refusal(ctx.surface, missing_window_reason(kStructureViewOperatorName));
    }
    StructureView *view = window->structure();
    if (view == nullptr) {
        return the_refusal(ctx.surface, std::string(kStructureViewOperatorName) +
                                            ": refusing: this window has no structure view widget"
                                            " (mmdm_structure_tree is gone from the skeleton), so there are no rows"
                                            " to read; nothing was read");
    }
    const StructureView::LiveReading reading = view->live_reading();
    OperatorResult out;
    out.ok = true;
    out.data_json = structure_reading_json(ctx.surface, reading);
    out.log.assign(
        1, log_line(LogLevel::Ok,
                    std::string(kStructureViewOperatorName) + ": the live structure view holds " +
                        std::to_string(reading.rows) + " row(s) (" + std::to_string(reading.visible_rows) +
                        " visible, " + std::to_string(reading.folded.size()) + " group(s) folded), its row identities" +
                        (reading.identities_match_the_row_model
                             ? " are the row model's, in the row model's order"
                             : " are NOT the row model's (the widget and the session disagree)") +
                        "; its three columns are " + std::to_string(reading.columns.object) + " / " +
                        std::to_string(reading.columns.kind) + " / " + std::to_string(reading.columns.keys) + " px (" +
                        std::to_string(reading.elided_names.size()) +
                        " name(s) do not fit the first one, and the nearest scroll the header holds is" + " " +
                        std::to_string(reading.hscroll.minimum) + ".." + std::to_string(reading.hscroll.maximum) +
                        " at " + std::to_string(reading.hscroll.value) +
                        ");"
                        " this is a reading: not one accounting line was written" +
                        the_widgets_standing(*window)));
    return out;
}

//  键位表自己那条读数：表里每一行，与菜单项此刻真的带着的那个组合并排放出来。
//  两处读同一份表，所以这一条同时说明"表说要按什么"与"菜单上写着什么"。
OperatorResult the_keymap(const Params &params, ReadingContext &ctx) {
    (void)params;
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_window_reason(kKeymapOperatorName));
    std::string table = "[";
    long long rows = 0;
    long long wired = 0;
    long long agree = 0;
    for (const KeyRow &row : keymap()) {
        const std::string command = key_combination_text(row);
        const std::string wanted = key_sequence(row).toString(QKeySequence::PortableText).toStdString();
        const QAction *action = window->findChild<QAction *>(QString::fromUtf8(row.action));
        const std::string carried =
            action != nullptr ? action->shortcut().toString(QKeySequence::PortableText).toStdString() : std::string();
        const session::AppAction *menu_row = session::find_app_action(row.action);
        const bool same = !carried.empty() && carried == wanted;
        if (!table.empty() && table != "[")
            table += ",";
        ++rows;
        if (!carried.empty())
            ++wired;
        if (same)
            ++agree;
        table += std::string("{") + json::quote("command") + ":" + json::quote(command) + "," + json::quote("key") +
                 ":" + json::quote(row.key) + "," + json::quote("ctrl") + ":" + (row.ctrl ? "true" : "false") + "," +
                 json::quote("shift") + ":" + (row.shift ? "true" : "false") + "," + json::quote("alt") + ":" +
                 (row.alt ? "true" : "false") + "," + json::quote("action") + ":" + json::quote(row.action) + "," +
                 json::quote("menu") + ":" + json::quote(menu_row != nullptr ? menu_row->menu : "") + "," +
                 json::quote("menu_target") + ":" + json::quote(menu_row != nullptr ? menu_row->command : "") + "," +
                 json::quote("menu_shortcut") + ":" + json::quote(carried) + "," + json::quote("same_combination") +
                 ":" + (same ? "true" : "false") + "," + json::quote("menu_row_enabled") + ":" +
                 (action != nullptr && action->isEnabled() ? "true" : "false") + "," + json::quote("what") + ":" +
                 json::quote(row.what) + "}";
    }
    table += "]";
    OperatorResult out;
    out.ok = true;
    out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                    ",\"has_window\":true,\"count\":" + json::integer(rows) +
                    ",\"with_a_menu_shortcut\":" + json::integer(wired) +
                    ",\"the_two_readers_agree\":" + json::integer(agree) + ",\"table\":" + table + "}";
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kKeymapOperatorName) + ": the keymap has " +
                                                 std::to_string(rows) + " row(s); " + std::to_string(wired) +
                                                 " of them are carried by a menu item's shortcut and " +
                                                 std::to_string(agree) +
                                                 " of those carry the very combination this table names; this is a"
                                                 " reading: not one accounting line was written"));
    return out;
}

OperatorResult the_time_view(const Params &params, ReadingContext &ctx) {
    (void)params;
    MainWindow *window = the_window_of_this_call();
    const session::AppSession &session = the_session_this_call_reads(ctx);
    if (window == nullptr) {
        return the_refusal(ctx.surface, missing_window_reason(kTimeViewOperatorName));
    }
    TimeView *view = window->time_view();
    if (view == nullptr) {
        return the_refusal(ctx.surface, std::string(kTimeViewOperatorName) +
                                            ": refusing: this window has no time view widget (mmdm_time_view is gone"
                                            " from the skeleton), so there are no rows, no diamonds and no cursor line"
                                            " to read; nothing was read");
    }
    const session::AppState state = session.state();
    const TimeView::LiveReading reading =
        view->live_reading(state, session.the_row_model(), session.selected_key(), session.playing());
    OperatorResult out;
    out.ok = true;
    out.data_json = time_view_reading_json(ctx.surface, reading);
    out.log.assign(
        1, log_line(LogLevel::Ok, std::string(kTimeViewOperatorName) + ": the live time view shows " +
                                      std::to_string(reading.identities.size()) + " row(s) and " +
                                      std::to_string(reading.cells_total) + " diamond(s) at " +
                                      std::to_string(reading.px_per_frame) + " px per frame (scrolled to frame " +
                                      std::to_string(reading.scroll_frame) + "), its cursor line stands on frame " +
                                      std::to_string(reading.frame) + " at x=" + std::to_string(reading.line_x) +
                                      "; the row filter is " + row_filter_name(reading.filter) +
                                      " (the rows this panel shows are that filter's answer over the row model);"
                                      " this is a reading: not one accounting line was written" +
                                      the_widgets_standing(*window)));
    return out;
}

std::string the_switches_json(const std::string &surface, const SwitchCells &cells) {
    std::string out = std::string("{") + json::quote("surface") + ":" + json::quote(surface);
    for (const SwitchCells::Cell &cell : cells.cells)
        out += "," + json::quote(cell.name) + ":" + (cell.on ? "true" : "false");
    return out + "}";
}

std::string switches_said(const SwitchCells &cells) {
    std::string out;
    for (const SwitchCells::Cell &cell : cells.cells)
        out += (out.empty() ? "" : " ") + cell.name + "=" + (cell.on ? "on" : "off");
    return out;
}

//  这几格开关的答案：类型那一半当场给，文本那一半要读的时候才拼。
OperatorAnswer the_answer_of(std::shared_ptr<const SwitchCells> cells, const std::string &surface) {
    return OperatorAnswer::of_switches(cells, [cells, surface]() { return the_switches_json(surface, *cells); });
}

} // namespace

OperatorAnswer the_display_switches_answer(const session::AppSession &session, const std::string &surface) {
    const cpu_render::DisplayOptions &display = session.display_options();
    SwitchCells cells;
    cells.cells = {
        {"gizmo", display.gizmo}, {"grid", display.grid}, {"axes", display.axes}, {"overlay", session.overlay()}};
    return the_answer_of(std::make_shared<const SwitchCells>(std::move(cells)), surface);
}

OperatorAnswer the_panel_switches_answer(const session::AppSession &session, const std::string &surface) {
    const session::AppViewFlags views = session.views();
    SwitchCells cells;
    cells.cells = {{session::app_panel_name(session::AppPanel::Viewport), views.viewport},
                   {session::app_panel_name(session::AppPanel::Timeline), views.timeline},
                   {session::app_panel_name(session::AppPanel::Panels), views.panels},
                   {session::app_panel_name(session::AppPanel::Console), views.console}};
    return the_answer_of(std::make_shared<const SwitchCells>(std::move(cells)), surface);
}

cpu_render::DisplayOptions the_display_options(const OperatorAnswer &answer) {
    cpu_render::DisplayOptions options;
    if (answer.switches() == nullptr)
        return options;
    answer.switches()->the_cell("gizmo", &options.gizmo);
    answer.switches()->the_cell("grid", &options.grid);
    answer.switches()->the_cell("axes", &options.axes);
    return options;
}

OperatorAnswer the_playback_answer(const session::AppSession &session, const std::string &surface) {
    SwitchCells cells;
    cells.cells = {{"playing", session.playing()}};
    return the_answer_of(std::make_shared<const SwitchCells>(std::move(cells)), surface);
}

namespace {

//  这三格读的都是会话自己那一格：写它们的算子（render_display、switch_panel、play_pause）写的就是这一格，
//  窗口手上没有第二份可读的镜像。
OperatorResult the_display_switches(const Params &params, ReadingContext &ctx) {
    (void)params;
    OperatorResult out;
    out.ok = true;
    out.answer = the_display_switches_answer(the_session_this_call_reads(ctx), ctx.surface);
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kDisplaySwitchesOperatorName) + ": " +
                                                 switches_said(*out.answer.switches()) +
                                                 "; this is a reading: not one accounting line was written"));
    return out;
}

OperatorResult the_panel_switches(const Params &params, ReadingContext &ctx) {
    (void)params;
    OperatorResult out;
    out.ok = true;
    out.answer = the_panel_switches_answer(the_session_this_call_reads(ctx), ctx.surface);
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kPanelSwitchesOperatorName) + ": " +
                                                 switches_said(*out.answer.switches()) +
                                                 "; this is a reading: not one accounting line was written"));
    return out;
}

OperatorResult the_playback(const Params &params, ReadingContext &ctx) {
    (void)params;
    OperatorResult out;
    out.ok = true;
    out.answer = the_playback_answer(the_session_this_call_reads(ctx), ctx.surface);
    bool playing = false;
    out.answer.switches()->the_cell("playing", &playing);
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kPlaybackOperatorName) + ": the playback " +
                                                 (playing ? "runs" : "is stopped") +
                                                 "; this is a reading: not one accounting line was written"));
    return out;
}

//  一格"落地"由三件事说：那一条算子在注册表里、它有实现、而且它的声明里有会话那条路；它的触发在盘上真的有
//  （菜单行在表里、窗口里真有那一项；输入算子在注册表里；窗口控件按 objectName 找得到），菜单行点下去落的还得
//  正是这一格点名的算子 —— 落在脚本上的那一行没有这个名字，它的落点由那一行的文件在不在说。缺哪一样就点名哪一样。
struct CapabilityCellFacts {
    bool operator_present = false;
    bool operator_implemented = false;
    bool operator_in_a_session = false;
    bool trigger_present = false;
    bool lands_on_known = false;
    std::string lands_on;
    std::vector<std::string> missing;
};

std::string joined(const std::vector<std::string> &names, const char *separator) {
    std::string out;
    for (const std::string &name : names) {
        if (!out.empty())
            out += separator;
        out += name;
    }
    return out;
}

CapabilityCellFacts the_facts_of_one_cell(const CapabilityRow &cell, const MainWindow &window) {
    CapabilityCellFacts facts;
    const Operator *op = Registry::instance().find(cell.operator_name);
    facts.operator_present = op != nullptr;
    if (op == nullptr) {
        facts.missing.emplace_back("operator");
    } else {
        facts.operator_implemented = op->has_an_invoke_answer();
        if (!facts.operator_implemented)
            facts.missing.emplace_back("implementation");
        facts.operator_in_a_session = op->has_an_invoke_answer();
        if (!facts.operator_in_a_session)
            facts.missing.emplace_back("session_way");
    }
    switch (cell.trigger) {
    case CapabilityTrigger::MenuRow: {
        const QString name = QString::fromUtf8(cell.trigger_name.c_str());
        const session::AppAction *row = session::find_app_action(cell.trigger_name);
        if (row != nullptr) {
            facts.lands_on = row->command;
            facts.lands_on_known = row->landing == session::AppActionLanding::Operator;
            if (facts.lands_on_known && facts.lands_on != cell.operator_name)
                facts.missing.emplace_back("lands_elsewhere");
        } else if (session::find_panel_toggle(cell.trigger_name) == nullptr) {
            facts.missing.emplace_back("menu_row");
        }
        facts.trigger_present = window.findChild<QAction *>(name) != nullptr;
        if (!facts.trigger_present)
            facts.missing.emplace_back("menu_item");
        break;
    }
    case CapabilityTrigger::InputOperator: {
        const Operator *trigger = Registry::instance().find(cell.trigger_name);
        facts.trigger_present = trigger != nullptr && trigger->has_an_invoke_answer();
        if (!facts.trigger_present)
            facts.missing.emplace_back("input_operator");
        break;
    }
    case CapabilityTrigger::WindowCell:
        facts.trigger_present = window.findChild<QWidget *>(QString::fromUtf8(cell.trigger_name.c_str())) != nullptr;
        if (!facts.trigger_present)
            facts.missing.emplace_back("window_cell");
        break;
    }
    return facts;
}

OperatorResult the_capability_table(const Params &params, ReadingContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一份声明与这一扇窗口对得上多少。
    MainWindow *window = the_window_of_this_call();
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_window_reason(kCapabilityTableOperatorName));
    std::string rows = "[";
    std::vector<std::string> not_landed;
    long long cells = 0;
    long long landed = 0;
    for (const CapabilityRow &cell : capability_table()) {
        const CapabilityCellFacts facts = the_facts_of_one_cell(cell, *window);
        if (!facts.missing.empty())
            not_landed.push_back(cell.name);
        if (facts.missing.empty())
            ++landed;
        ++cells;
        std::string missing = "[";
        for (std::size_t index = 0; index < facts.missing.size(); ++index) {
            if (index != 0)
                missing += ",";
            missing += json::quote(facts.missing[index]);
        }
        missing += "]";
        if (rows != "[")
            rows += ",";
        rows += std::string("{") + json::quote("name") + ":" + json::quote(cell.name) + "," + json::quote("operator") +
                ":" + json::quote(cell.operator_name) + "," + json::quote("trigger_kind") + ":" +
                json::quote(capability_trigger_name(cell.trigger)) + "," + json::quote("trigger") + ":" +
                json::quote(cell.trigger_name) + "," + json::quote("why") + ":" + json::quote(cell.why) + "," +
                json::quote("operator_present") + ":" + (facts.operator_present ? "true" : "false") + "," +
                json::quote("operator_implemented") + ":" + (facts.operator_implemented ? "true" : "false") + "," +
                json::quote("operator_in_a_session") + ":" + (facts.operator_in_a_session ? "true" : "false") + "," +
                json::quote("trigger_present") + ":" + (facts.trigger_present ? "true" : "false") + "," +
                json::quote("lands_on_known") + ":" + (facts.lands_on_known ? "true" : "false") + "," +
                json::quote("lands_on") + ":" + json::quote(facts.lands_on) + "," + json::quote("missing") + ":" +
                missing + "}";
    }
    rows += "]";
    OperatorResult out;
    out.ok = true;
    out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                    ",\"has_window\":true,\"cells\":" + json::integer(cells) + ",\"landed\":" + json::integer(landed) +
                    ",\"not_landed\":[";
    for (std::size_t index = 0; index < not_landed.size(); ++index) {
        if (index != 0)
            out.data_json += ",";
        out.data_json += json::quote(not_landed[index]);
    }
    out.data_json += "],\"rows\":" + rows + "}";
    out.log.assign(
        1, log_line(not_landed.empty() ? LogLevel::Ok : LogLevel::Fail,
                    std::string(kCapabilityTableOperatorName) + ": " + std::to_string(cells) + " cell(s), " +
                        std::to_string(landed) + " of them land" +
                        (not_landed.empty() ? std::string(" (every cell names an operator this build has and an entry"
                                                          " this window really carries)")
                                            : std::string("; NOT landed: ") + joined(not_landed, ", ")) +
                        "; this is a reading: not one accounting line was written"));
    return out;
}

Operator make_the_reading(const char *name, const char *summary, std::vector<OperatorParam> params,
                          std::function<OperatorResult(const Params &, ReadingContext &)> answer,
                          AnswerShape shape = AnswerShape::Text) {
    Operator op{name, {shape, OperatorVisibility::Internal}};
    op.summary = summary;
    op.params = std::move(params);
    op.set_reads(std::move(answer));
    return op;
}

//  推世界的那两条（flush 与 pixel_of）：它们带着写的那一半，因为借来的那一份会话是可写的那一张。
Operator make_the_writing_reading(const char *name, const char *summary, std::vector<OperatorParam> params,
                                  std::function<OperatorResult(const Params &, InteractionContext &)> answer) {
    Operator op{name, {AnswerShape::Text, OperatorVisibility::Internal}};
    op.summary = summary;
    op.params = std::move(params);
    op.set_does(std::move(answer));
    return op;
}

} // namespace

OperatorResult MainWindow::pump_the_beat_once(const session::AppSession &session, const std::string &,
                                              const std::string &surface) {
    return the_catch_up(*this, session, surface);
}

TheWindowAnswer the_window_answer(const MainWindow &window, const std::string &surface) {
    TheWindowAnswer answer;
    answer.width = window.width();
    answer.height = window.height();
    const MainWindow::ViewportLedger ledger = window.viewport_ledger();
    //  上下分隔那两块的高度：这条读数与分隔算子的答案读的是同一处（the_pane_pixels），谁都不另量一遍。
    const int viewport_height = window.the_pane_pixels(session::AppPanel::Viewport);
    const int time_view_height = window.the_pane_pixels(session::AppPanel::Timeline);
    answer.json = std::string("{\"surface\":") + json::quote(surface) +
                  ",\"has_window\":true,\"width\":" + json::integer(answer.width) +
                  ",\"height\":" + json::integer(answer.height) +
                  ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) +
                  ",\"viewport_height\":" + json::integer(viewport_height) +
                  ",\"time_view_height\":" + json::integer(time_view_height) + "}";
    return answer;
}

std::vector<Operator> interface_reading_operators() {
    return {
        make_the_writing_reading(
            kPixelOfOperatorName,
            "the pixel one bone lands on in the viewport in front of this session: pixel_of(bone)",
            {OperatorParam{"bone", /*required=*/true, "which bone, by the index the session's own bone list gives it",
                           "", ParamType::Integer}},
            &the_bone_pixel),
        make_the_reading(kCameraGizmoOperatorName,
                         "the scene camera's gizmo as this window's viewport holds it: whether it is drawn, whether"
                         " it is the selection, the frame and camera source it is read from, the eye and look-at"
                         " points, and the pixel and radius of the gaze dot (the same radius the pick compares"
                         " against)",
                         {}, &the_camera_gizmo),
        make_the_reading(kViewportLedgerOperatorName,
                         "the batches the GPU really took from this window's viewport, refused by name when this"
                         " host has no real window (an empty ledger is not green): what the last beat rebuilt"
                         " (the vertex, index, material, world-line and bone-overlay families), the bone overlay's"
                         " own three cells (how many times it was rebuilt, how many line vertices it carries"
                         " and the budget it was measured against),"
                         " how many bytes really went up and why something was skipped",
                         {}, &the_upload_ledger),
        make_the_reading(kWidgetsOperatorName,
                         "what the live widgets hold right now: how many times they were refreshed, the"
                         " properties panel, the help panel, the console and the timeline cursor; the picture's"
                         " own cells are flush's and the viewport ledger's, not this answer's, and this call"
                         " walks no beat",
                         {}, &the_live_widgets),
        make_the_writing_reading(kFlushOperatorName,
                                 "the one place that asks for the picture now: pump one beat and answer where the"
                                 " picture stopped, and the picture's own cells with it - dirty / frames / identity /"
                                 " batch_sha256 / uploads, the frame, instances, camera, pixel pair and whether that"
                                 " pair is the assembly's, plus the beat's own cells (the hand-overs the beat made,"
                                 " the ones a resize made, and the clock's two numbers); 'it has not caught up' is"
                                 " that value, not a timeout",
                                 {},
                                 [](const Params &, InteractionContext &context) {
                                     MainWindow *window = the_window_of_this_call();
                                     if (window == nullptr)
                                         return the_refusal(context.surface, missing_window_reason(kFlushOperatorName));
                                     return window->pump_the_beat_once(the_session_this_call_reads(context),
                                                                       kFlushOperatorName, context.surface);
                                 }),
        make_the_reading(kRefreshWidgetsOperatorName,
                         "refresh this window's own cells (title, status line, menu ticks, view flags, progress"
                         " cells, panels, time view) to the session as it is now; it neither assembles the"
                         " picture, nor walks a beat, nor touches the session",
                         {}, &the_refreshed_widgets),
        make_the_reading(kTimeViewOperatorName,
                         "what the live time view holds right now: the row identities it shows in their own order,"
                         " how many of them are on screen, every diamond it draws (identity, frame, the pixel it"
                         " stands on), the cursor line's own pixel, and the three window-private cells (px per"
                         " frame, the leftmost frame, the first visible row) plus the row filter, which is one of"
                         " selected / with_keys / all",
                         {}, &the_time_view),
        make_the_reading(kStructureViewOperatorName,
                         "what the live structure view holds right now: the row identities in its own order, how"
                         " many of them are visible, which groups are folded, the row it has selected and whether"
                         " that is the row the session has selected, the three column widths and the horizontal"
                         " scroll of the header, and every name the object column cannot show whole next to the"
                         " hover text it carries",
                         {}, &the_structure_view),
        make_the_reading(kCapabilityTableOperatorName,
                         "what this build's capability table says and how much of it this window really carries: every"
                         " cell (its stable name, the operator it lands on, how it is triggered and why the two are one"
                         " thing), whether that operator is in the registry with an implementation and a session way,"
                         " whether the trigger is there (the menu row and the live menu item, the input operator, the"
                         " window's own widget), and which of those a cell is missing",
                         {}, &the_capability_table),
        make_the_reading(kKeymapOperatorName,
                         "the keymap this window reads: every row (the combination, the menu item it names, the menu"
                         " that row sits in) next to the shortcut the live menu item actually carries, plus whether"
                         " the two readers agree",
                         {}, &the_keymap),
        make_the_reading(kDisplaySwitchesOperatorName,
                         "the four display switches render_display writes, read back from the session's own cells:"
                         " whether the handles over the selected bone, the world grid, the three world axes and the"
                         " overlay layer are drawn",
                         {}, &the_display_switches, AnswerShape::Switches),
        make_the_reading(kPanelSwitchesOperatorName,
                         "the four panel switches switch_panel writes, read back from the session's own cells:"
                         " whether the viewport, the time view, the panels and the console are shown",
                         {}, &the_panel_switches, AnswerShape::Switches),
        make_the_reading(kPlaybackOperatorName,
                         "the playback cell play_pause writes, read back from that same cell: whether the playback"
                         " is running",
                         {}, &the_playback, AnswerShape::Switches),
    };
}

}
}
