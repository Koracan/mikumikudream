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

const char *const kPixelOfOperatorName = "pixel_of";
const char *const kViewportLedgerOperatorName = "viewport_ledger";
const char *const kWidgetsOperatorName = "widgets";
const char *const kFlushOperatorName = "flush";
const char *const kStructureViewOperatorName = "structure_view";
const char *const kKeymapOperatorName = "keymap";
const char *const kTimeViewOperatorName = "time_view";
const char *const kCapabilityTableOperatorName = "capability_table";

namespace {

MainWindow *the_shell_of(const InteractionContext &ctx) {
    const WindowSessionAccess *front = static_cast<const WindowSessionAccess *>(ctx.host);
    return front == nullptr ? nullptr : front->the_window_object();
}

AppSession *the_session_of(const InteractionContext &ctx) { return static_cast<AppSession *>(ctx.session); }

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
    MainWindow *window = the_shell_of(ctx);
    AppSession *session = the_session_of(ctx);
    if (window == nullptr || session == nullptr) {
        return the_refusal(ctx.surface, missing_context_reason(window == nullptr ? kNeedsWindow : kNeedsSession,
                                                               kPixelOfOperatorName));
    }
    int bone = -1;
    const std::string problem = param_integer(params, kPixelOfOperatorName, "bone", &bone);
    if (!problem.empty())
        return the_refusal(ctx.surface, problem);
    if (!session->state().has_session || !session->gizmo().has_session()) {
        return the_refusal(ctx.surface, std::string(kPixelOfOperatorName) +
                                            ": refusing: there is no session yet (first File -> New"
                                            " Project / Import PMX . VMD / Open Project) - without an"
                                            " evaluated result there is no bone world position, so this"
                                            " reading has nothing to project; nothing was read");
    }
    const GizmoSession::BonePixelProjection projection = session->gizmo().project_bone_pixel(bone);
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

OperatorResult the_upload_ledger(const Params &params, InteractionContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一扇窗口自己的那一份上传账。
    OperatorResult out;
    const WindowSessionAccess *front = static_cast<const WindowSessionAccess *>(ctx.host);
    MainWindow *window = front == nullptr ? nullptr : front->the_window_object();
    if (window == nullptr) {
        return the_refusal(ctx.surface, missing_context_reason(kNeedsWindow, kViewportLedgerOperatorName));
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
    //   骨骼叠加层那四格：它们数在每一次绘制里，不住在上传记录里，所以从那一层自己手上取。
    const BoneOverlayReading overlay = viewport != nullptr ? viewport->overlay_reading() : BoneOverlayReading();
    const long long asset_parses = mmdm::model_parses();
    //   这一拍那几格（新建了几个缓冲、传了多少字节、凭什么跳过）跟着最后那一条记录走。
    UploadFacts facts;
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
        ",\"bone_overlay_expanded_vertices\":" + json::integer(static_cast<long long>(overlay.expanded_vertices)) +
        ",\"bone_overlay_capacity_bytes\":" + json::integer(static_cast<long long>(overlay.capacity_bytes)) +
        ",\"skipped\":" + json::quote(facts.skipped) + "}";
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
                   "; " + viewport_skin_cells(this_beat_skinned, skinned_per_model, written_streams) +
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
                   " bone_overlay_expanded_vertices=" + std::to_string(overlay.expanded_vertices) +
                   " bone_overlay_capacity_bytes=" + std::to_string(overlay.capacity_bytes) +
                   " (the bone overlay's own count: how many beats it drew, how many times the CPU expanded its"
                   " stream, how many vertices that expansion wrote, and how many bytes its two dynamic vertex"
                   " buffers hold - a beat whose inputs did not change rebuilds nothing)"
                   " skipped=" +
                   facts.skipped));

    return out;
}

OperatorResult the_live_widgets(const Params &params, InteractionContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一份控件树此刻的读数。
    OperatorResult out;
    MainWindow *window = the_shell_of(ctx);
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_context_reason(kNeedsWindow, kWidgetsOperatorName));
    out.ok = true;
    out.data_json = window->live_widgets_json();
    out.log.assign(1, log_line(LogLevel::Ok, std::string(kWidgetsOperatorName) +
                                                 ": what the live widgets hold right now (the"
                                                 " properties panel, the help panel, the"
                                                 " console, the viewport batch, the timeline cursor and"
                                                 " the pixel evidence); this is a reading: not one"
                                                 " accounting line was written"));
    return out;
}

OperatorResult the_catch_up(const Params &params, InteractionContext &ctx) {
    (void)params; // 这条读数没有参数：它是一个值，不是一个时长。
    OperatorResult out;
    MainWindow *window = the_shell_of(ctx);
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_context_reason(kNeedsWindow, kFlushOperatorName));
    Viewport *viewport = window->viewport();
    if (viewport == nullptr) {
        return the_refusal(ctx.surface, std::string(kFlushOperatorName) +
                                            ": refusing: this window has no viewport widget (mmdm_viewport is gone"
                                            " from the skeleton), so there is no batch to catch up with; nothing was"
                                            " pumped");
    }
    //   具名 flush 是"要画面"的那一条：它把会话此刻那一份装配好交给视口，再把这一拍交给事件循环一次。
    //   产品里没有时长界 —— 没跟上就是 dirty 那一格的值，不是一个超时。
    window->show_the_session_now();
    viewport->update();
    QCoreApplication::processEvents(QEventLoop::AllEvents);
    const ViewportScene &scene = viewport->scene();
    out.ok = true;
    out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                    ",\"has_window\":true,\"dirty\":" + (viewport->scene_dirty() ? "true" : "false") +
                    ",\"frames\":" + json::integer(viewport->report().frames) +
                    ",\"identity\":" + json::quote(scene.identity) +
                    ",\"batch_sha256\":" + json::quote(viewport_scene_digest(scene)) +
                    ",\"uploads\":" + json::integer(static_cast<long long>(viewport->uploads().size())) + "}";
    out.log.assign(
        1, log_line(LogLevel::Ok, std::string(kFlushOperatorName) +
                                      ": one beat pumped; the viewport holds the batch for"
                                      " scene frame " +
                                      std::to_string(scene.frame) + ", dirty=" + (viewport->scene_dirty() ? "1" : "0") +
                                      ", frames=" + std::to_string(viewport->report().frames) +
                                      ", uploads=" + std::to_string(viewport->uploads().size()) +
                                      " - 'it has not caught up' is that"
                                      " value and not a timeout; this is a reading: not one accounting line was"
                                      " written"));
    return out;
}

OperatorResult the_structure_view(const Params &params, InteractionContext &ctx) {
    (void)params;
    MainWindow *window = the_shell_of(ctx);
    AppSession *session = the_session_of(ctx);
    if (window == nullptr || session == nullptr) {
        return the_refusal(ctx.surface, missing_context_reason(window == nullptr ? kNeedsWindow : kNeedsSession,
                                                               kStructureViewOperatorName));
    }
    StructureView *view = window->structure();
    if (view == nullptr) {
        return the_refusal(ctx.surface, std::string(kStructureViewOperatorName) +
                                            ": refusing: this window has no structure view widget"
                                            " (mmdm_structure_tree is gone from the skeleton), so there are no rows"
                                            " to read; nothing was read");
    }
    const StructureView::LiveReading reading = view->live_reading(*session);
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
                        " this is a reading: not one accounting line was written"));
    return out;
}

//  键位表自己那条读数：表里每一行，与菜单项此刻真的带着的那个组合并排放出来。
//  两处读同一份表，所以这一条同时说明"表说要按什么"与"菜单上写着什么"。
OperatorResult the_keymap(const Params &params, InteractionContext &ctx) {
    (void)params;
    MainWindow *window = the_shell_of(ctx);
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_context_reason(kNeedsWindow, kKeymapOperatorName));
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
        const AppAction *menu_row = find_app_action(row.action);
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

OperatorResult the_time_view(const Params &params, InteractionContext &ctx) {
    (void)params;
    MainWindow *window = the_shell_of(ctx);
    AppSession *session = the_session_of(ctx);
    if (window == nullptr || session == nullptr) {
        return the_refusal(ctx.surface, missing_context_reason(window == nullptr ? kNeedsWindow : kNeedsSession,
                                                               kTimeViewOperatorName));
    }
    TimeView *view = window->time_view();
    if (view == nullptr) {
        return the_refusal(ctx.surface, std::string(kTimeViewOperatorName) +
                                            ": refusing: this window has no time view widget (mmdm_time_view is gone"
                                            " from the skeleton), so there are no rows, no diamonds and no cursor line"
                                            " to read; nothing was read");
    }
    const TimeView::LiveReading reading = view->live_reading(*session);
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
                                      " this is a reading: not one accounting line was written"));
    return out;
}

//  一格"落地"由三件事说：那一条算子在注册表里、它有实现、而且它的声明里有会话那条路；它的触发在盘上真的有
//  （菜单行在表里、窗口里真有那一项；输入算子在注册表里；窗口控件按 objectName 找得到），菜单行点下去落的还得
//  正是这一格点名的算子。缺哪一样就点名哪一样，读的人不必自己去猜是哪一处断了。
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
        facts.operator_implemented = static_cast<bool>(op->invoke) || static_cast<bool>(op->execute);
        if (!facts.operator_implemented)
            facts.missing.emplace_back("implementation");
        facts.operator_in_a_session = (op->declaration.ways & kWayInvoke) != 0;
        if (!facts.operator_in_a_session)
            facts.missing.emplace_back("session_way");
    }
    switch (cell.trigger) {
    case CapabilityTrigger::MenuRow: {
        const QString name = QString::fromUtf8(cell.trigger_name.c_str());
        const AppAction *row = find_app_action(cell.trigger_name);
        if (row != nullptr) {
            facts.lands_on_known = true;
            facts.lands_on = row->command;
            if (facts.lands_on != cell.operator_name)
                facts.missing.emplace_back("lands_elsewhere");
        } else if (find_panel_toggle(cell.trigger_name) == nullptr) {
            facts.missing.emplace_back("menu_row");
        }
        facts.trigger_present = window.findChild<QAction *>(name) != nullptr;
        if (!facts.trigger_present)
            facts.missing.emplace_back("menu_item");
        break;
    }
    case CapabilityTrigger::InputOperator: {
        const Operator *trigger = Registry::instance().find(cell.trigger_name);
        facts.trigger_present =
            trigger != nullptr && (static_cast<bool>(trigger->invoke) || static_cast<bool>(trigger->execute));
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

OperatorResult the_capability_table(const Params &params, InteractionContext &ctx) {
    (void)params; // 这条读数没有参数：它答的是这一份声明与这一扇窗口对得上多少。
    MainWindow *window = the_shell_of(ctx);
    if (window == nullptr)
        return the_refusal(ctx.surface, missing_context_reason(kNeedsWindow, kCapabilityTableOperatorName));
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
                          std::function<OperatorResult(const Params &, InteractionContext &)> answer) {
    Operator op{name,
                {kWayInvoke, /*writes_edit_data=*/false, /*answer_carries_data=*/true, OperatorVisibility::Internal,
                 /*a_reading=*/true}};
    op.summary = summary;
    op.params = std::move(params);
    op.context_requirements = kNeedsWindow;
    op.invoke = std::move(answer);
    return op;
}

} // namespace

TheWindowAnswer the_window_answer(const MainWindow &window, const std::string &surface) {
    TheWindowAnswer answer;
    answer.width = window.width();
    answer.height = window.height();
    const MainWindow::ViewportLedger ledger = window.viewport_ledger();
    //  上下分隔那两块的高度：这条读数与分隔算子的答案读的是同一处（the_pane_pixels），谁都不另量一遍。
    const int viewport_height = window.the_pane_pixels(AppPanel::Viewport);
    const int time_view_height = window.the_pane_pixels(AppPanel::Timeline);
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
        make_the_reading(
            kPixelOfOperatorName,
            "the pixel one bone lands on in the viewport in front of this session: pixel_of(bone)",
            {OperatorParam{"bone", /*required=*/true, "which bone, by the index the session's own bone list gives it",
                           "", ParamType::Integer, kWayInvoke}},
            &the_bone_pixel),
        make_the_reading(kViewportLedgerOperatorName,
                         "the batches the GPU really took from this window's viewport, refused by name when this"
                         " host has no real window (an empty ledger is not green): what the last beat rebuilt"
                         " (the vertex, index, material, world-line and bone-overlay families), the bone overlay's"
                         " own three cells (how many times it was rebuilt, how many line vertices it carries"
                         " and the budget it was measured against),"
                         " how many bytes really went up and why something was skipped",
                         {}, &the_upload_ledger),
        make_the_reading(kWidgetsOperatorName,
                         "what the live widgets hold right now: the properties panel, the help panel,"
                         " the console, the viewport batch, the timeline cursor and the pixel evidence",
                         {}, &the_live_widgets),
        make_the_reading(kFlushOperatorName,
                         "pump one beat of the event loop and answer where the picture stopped: dirty / frames /"
                         " identity / batch_sha256 / uploads ('it has not caught up' is that value, not a timeout)",
                         {}, &the_catch_up),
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
    };
}

}
}
