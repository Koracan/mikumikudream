//
//
//
#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"   // 那七个分量名 -> 字段按槽位取（唯一那一份声明）
#include "session/digest_sources.h"    // 摘要算子的宿主视图（三个作用域各自由谁喂字节）
#include "session/edit_seam.h"          // 点名要来的产物读数（product_evidence：那**一个**编码器）
#include "session/file_dialogs.h"      // 对话框那一族的两个类型 + "问人"那一半的签名（实现在界面层）
#include "session/phase_ledger.h"   // 分相累计：状态与日志那一相，以及会话换上来时的清零
// 预览模式那一格的缺省：会话自己那一格（初值 = 导出预览，见 AppSession）。
#include "session/preview_modes.h"
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"   // 摘要算子的名字与作用域闭集（声明与实现读同一份）
#include "session/session_decls.h"    // 会话上那些动作的唯一声明表：会话账与前端记录那条分界读它
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>



#include "session/app_session_internal.h"

using namespace mmdm::gui::app_session_detail;

namespace mmdm {
namespace gui {


bool AppSession::load(const std::string &model_path, const std::string &motion_path, std::string *error) {
    TimelineRequest request;
    request.model_path = model_path;
    request.motion_path = motion_path;
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = !window_no_frame_cache();
    request.profile = profile_choice_;
    // 世界的起点由**会话那一格**定（不是这里的一个常量）：这一格是 set_preview / 开场声明 / 缺省规则
    // 共同的那一格，装载只是把它交给世界。
    request.preview = preview_;
    request.camera_aspect = kAppSessionAspect;
    return load_request(request, model_path, error);
}

//   「会话来源」那份参数组 -> 一个窗口持有的会话。这是**窗口会话**自己的装载入口：命令行的
//   脚本入口把那份参数组解析成**一份** TimelineRequest（只有一份口径，见 gui/timeline_cli.cpp），
//   然后交给它 —— 于是那十项在这个入口里也真的有效果（收下却不用就是静默忽略）。
bool AppSession::load_request(const TimelineRequest &request, const std::string &model_path,
                              std::string *error) {
    // 这一格在**这一处**落下去：请求点名了哪一份就按那一份，否则按缺省规则（那条规则只有一份实现，
    // 见 the_sessions_default_preview）。装载只是把它交给世界；此后它只由 set_preview / 开新会话改变。
    TimelineRequest opening = request;
    if (opening.preview.empty()) {
        opening.preview = the_sessions_default_preview();
    }
    // 装进一个新对象，成功了才换上来：装载失败（文件不在 / 读不动）时旧会话原样留着 —— 半个产物不许留在窗口里。
    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(opening, error)) return false;
    // 装载成功了这一格才落下去：失败时旧会话与这一格都原样留着（不许留下"选了却没生效"的状态）。
    preview_ = opening.preview;
    // 装载完先求值到起始帧：交出去的那批字节必须属于会话当前那一帧。
    fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    // 「没交过像素」是窗口调用方的错（MainWindow 在每条命令之前 set_viewport_size），不是给命令行那两条路的 validate_request 要管的事 ⇒ 在这里点名拒绝。
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "): picking (pixel -> ray) and assembly (the aspect of the camera matrix) use the SAME pair,"
                     " without it neither can be computed - whoever draws hands the width()/height() of what it"
                     " draws into in before every command (the window hands the real widget's own pair every"
                     " command; a host with no widget of its own hands in the canvas it assembles for), and"
                     " handing 0x0 in is how a caller says it has none.";
        }
        return false;
    }
    // 先静态校验（用即将上来的那一份现读的元数据，不碰旧会话）再换上来：校验失败时旧会话与借出去的那一份都原样留着。
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, model_path, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    // 会话就是在这一行上换掉的（上面任何一条失败都会带着旧会话退回去）⇒ 分相累计在这里清零：
    // 这份账属于**这个**会话，上一个会话的累计必须跟着它的会话一起消失。
    phase_totals_reset();
    // unique_ptr 搬的只是所有权 ⇒ 对象地址不变：借给操作器会话的就是这一份（唯一的一份 Scene）。
    gizmo_.adopt(*session_, gizmo_request);
    model_path_ = model_path;
    motion_path_ = request.motion_path;
    //   装载把编辑数据整个换成了新的一份（新会话对象）：存盘点记在**装载完成之后**那一版上 ——
    //   "装载之后不算脏"就是这一行。
    save_point_edit_version_ = session_->edit_version();
    return true;
}

//
AppOutcome AppSession::open_request(const TimelineRequest &request, const std::string &action) {
    AppOutcome outcome = begin("open_request", action);
    //   会话用哪个 profile 是**装载那一刻**定的（与菜单里「物理预览」切 profile 那条路同一个
    //   约定）：先落到 profile_choice_，再装。
    if (!request.profile.empty()) profile_choice_ = request.profile;
    //   脚本入口开的也是一个**新**会话 ⇒ 没点名时这一格回到缺省；点名的那一份由下面落到会话里。
    TimelineRequest opening = request;
    if (!opening.preview.empty()) {
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(opening.preview, &point)) {
            outcome.status = "refused";
            outcome.message = "open session: --preview '" + opening.preview + "' is not one of the two previews ('" +
                              kPreviewExport + "' / '" + kPreviewRealTime + "') - nothing was done.";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        preview_ = opening.preview;
    } else {
        // 工程文件里没有这一格 ⇒ 开工程也回到缺省（与 GUI 那条路同一个约定）。
        preview_ = the_sessions_default_preview();
    }
    std::string error;
    const bool loaded = !opening.project_load_path.empty()
                              ? load_project(opening.project_load_path, &error, opening.profile)
                              : load_request(opening, opening.model_path, &error);
    if (!loaded) {
        outcome.status = "refused";
        outcome.message = error;
        last_error_ = error;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opened the session from the given parameters: model '" + model_path_ +
                      "' motion '" + (motion_path_.empty() ? std::string("<none>") : motion_path_) +
                      "' frames " + std::to_string(session_->meta().start_frame) + ".." +
                      std::to_string(static_cast<int>(session_->timeline_end())) + " profile '" +
                      profile_choice_ + "'" + start_frame_hint(state());
    return finish(std::move(outcome));
}

bool AppSession::load_project(const std::string &path, std::string *error,
                              const std::string &profile_override) {
    TimelineRequest request;
    request.project_load_path = path;   // 唯一的装载入口：模型引用按相对工程文件解析、动作内嵌 
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = profile_choice_;
    request.profile_override = profile_override;
    // 工程文件里**没有**预览模式这一格（它是"看的方式"，与编辑器相机同一个形状）⇒ 装载时这一格由会话
    // 自己那一格定，于是"关掉工程再开"回到的是缺省，不是文件里存着的什么东西。
    request.preview = preview_;
    request.camera_aspect = kAppSessionAspect;

    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error)) return false;

    const int start = fresh->meta().start_frame;
    const int live_end = static_cast<int>(fresh->timeline_end());
    int target = fresh->project_frame();
    project_frame_note_.clear();
    if (target < start || target > live_end) {
        project_frame_note_ = "(the cursor recorded in the file is frame " + std::to_string(target) + ", which is not in the live range [" +
                              std::to_string(start) + ", " + std::to_string(live_end) +
                              "] => standing at the start frame " + std::to_string(start) + ")";
        target = start;
    }
    fresh->go_to(static_cast<FrameIndex>(target));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    const std::string resolved_model =
        fresh->project_evidence().model_reference.empty()
            ? std::string()
            : project_resolve_reference(path, fresh->project_evidence().model_reference);
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "): picking (pixel -> ray) and assembly (the aspect of the camera matrix) use the SAME pair - "
                     "whoever draws hands the width()/height() of what it draws into in before every command"
                     " (the window hands the real widget's own pair every command; a host with no widget of its"
                     " own hands in the canvas it assembles for), and handing 0x0 in is how a caller says it has"
                     " none.";
        }
        return false;
    }
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, resolved_model, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    phase_totals_reset();   // 与另一条装载路同一处语义：换上来的是新会话，账从零开始
    gizmo_.adopt(*session_, gizmo_request);
    project_path_ = path;
    project_format_note_ = session_->project_format();
    project_reference_note_ = session_->project_evidence().model_reference;
    model_path_ = resolved_model;
    motion_path_.clear();   // 动作内嵌在工程文件里 ⇒ 没有"动作文件路径"（from_project() 为真）
    //   与另一条装载路同一处语义：装载完就记存盘点（"装载之后不算脏"）。
    save_point_edit_version_ = session_->edit_version();
    return true;
}

std::string AppSession::suggested_project_name() const {
    if (project_path_.empty()) return "未命名.project.json";
    const std::size_t slash = project_path_.find_last_of("/\\");
    return slash == std::string::npos ? project_path_ : project_path_.substr(slash + 1);
}

AppOutcome AppSession::new_project(const std::string &action) {
    AppOutcome outcome = begin("new_project", action);
    const bool had = session_ != nullptr;
    session_.reset();
    phase_totals_reset();   // 没有会话了 ⇒ 没有东西可归账（留着就会把上一个会话的账读成这个窗口的）
    gizmo_.release_session();
    model_path_.clear();
    motion_path_.clear();
    project_path_.clear();
    project_format_note_.clear();
    project_reference_note_.clear();
    project_frame_note_.clear();
    last_error_.clear();
    // 这一格跟着会话走，不跟着工程走 ⇒ 新工程回到这一会话的缺省预览（那一条规则只有一处：
    // the_sessions_default_preview）。
    preview_ = the_sessions_default_preview();
    outcome.ok = true;
    outcome.status = "ok";
    // 两本账都不清空：会话账与前端记录都只追加（"这一项接上了没有"的探针读的是**计数差**，
    // 清一次会把那一笔读成负数），而它们不是会话状态的一部分。
    outcome.message = had ? "new project: the session went back to empty (model / motion / undo stack / selection all cleared)"
                          : "new project: it was already an empty session (this step is still a command and still records one line)";
    return finish(std::move(outcome));
}

// 不弹模态消息框（无头下没人可点它）：失败面就是结论里的点名文本，窗口把它写进状态栏 + stderr 一行，探针原样打印。
AppOutcome AppSession::dialog_outcome(const char *command, const std::string &action,
                                      const FileDialogResult &answer) {
    AppOutcome outcome = begin(command, action);
    outcome.file_from_queue = answer.from_queue;
    outcome.file_source = answer.source;
    outcome.notes = dialog_notes(answer);
    if (answer.answered) {
        outcome.file_path = answer.path;
        return outcome;   // 拿到路径：调用方接着做事（这里只搬结论）
    }
    outcome.status = "refused";
    outcome.message = without_fail_prefix(answer.error);
    last_error_ = outcome.message;
    return finish(std::move(outcome));
}

AppOutcome AppSession::do_open_model(const std::string &resolved, const std::string &action,
                                     std::vector<std::string> notes) {
    AppOutcome outcome = begin("open_model", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    // 这是一个**新**会话 ⇒ 这一格回到缺省（与编辑器相机同一个形状：它是"看的方式"，不跨会话）。
    // 切 profile 是同一个会话重建，它不走这里。装载失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load(resolved, motion_path_, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening model " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening model " + quote(resolved) + ": model name " + quote(now.model_name) + ", " +
                      std::to_string(now.bones) + " bones" +
                      (now.has_motion ? ("; the motion that is already open " + quote(now.motion_path) + " is kept as it was")
                                      : "; there is no motion yet") +
                      start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_model(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_model(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenModel);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered) return dialog_outcome("open_model", action, answer);
    AppOutcome outcome = do_open_model(answer.path, action, dialog_notes(answer));
    outcome.file_source = answer.source;
    outcome.file_from_queue = answer.from_queue;
    return outcome;
}

AppOutcome AppSession::do_open_motion(const std::string &resolved, const std::string &action,
                                      std::vector<std::string> notes) {
    AppOutcome outcome = begin("open_motion", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    if (session_ == nullptr || model_path_.empty()) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + ": there is no model yet - a motion hangs off a model"
        " (first File -> Import PMX . VMD to import a .pmx, or open a session from a project file);"
                          " this one is a NAMED REFUSAL: no silent success and no half session left behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    // 装一个动作也是**新**会话（世界从起始帧重新跑起来）⇒ 这一格回到缺省；失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load(model_path_, resolved, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening motion " + quote(resolved) + ": frame " + std::to_string(now.start_frame) + ".." +
                      std::to_string(now.end_frame) + " (" + std::to_string(now.end_frame + 1) +
                      " frames; the end frame is the LIVE range)" + start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_motion(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_motion(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenMotion);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered) return dialog_outcome("open_motion", action, answer);
    AppOutcome outcome = do_open_motion(answer.path, action, dialog_notes(answer));
    outcome.file_source = answer.source;
    outcome.file_from_queue = answer.from_queue;
    return outcome;
}

//
//   菜单那一行要一个路径：**这里**是唯一一处把"要哪种文件 / 默认文件名 / 提示语"拼成一份请求的地方。
//   行的声明只说"这个参数来自用户"，它拿到的就是这一份答案 —— 于是"一个对话框问什么"只有一处出处，
//   而"结论是哪一条"由那一行自己决定（对话框返回什么不改变它落到哪条算子上）。
FileDialogResult AppSession::ask_the_user_for_a_path(FileDialogKind kind) {
    FileDialogRequest request = file_dialog_request(kind);
    if (kind == FileDialogKind::SaveProject) request.suggested = suggested_project_name();
    if (kind == FileDialogKind::ExportBakedVmd) request.suggested = suggested_export_name();
    return ask_for_a_path(request);
}

//   「要一个路径」这条路分两半：注入队列那一半住本库（FileDialogAnswers 是全仓唯一那条队列），
//   问人那一半住界面层（真对话框 / 无头平台上那几句具名拒绝）—— 由宿主经 HostFacts::ask_a_path
//   交进来。装了它 ⇒ 交过去（窗口那一跑走的就是今天那条路，逐字相同）；没装 ⇒ 具名拒绝：
//   这个宿主没有界面层，问不到人（今天还没有这种宿主；将来无窗口的宿主上，要路径的那几条动作
//   自己收一个路径参数 —— 「要问路径那条动作自己收路径，所以它在没有窗口的宿主上照样可用」）。
//   那一句只有一处出处（算子层那一句具名理由）：这里只报"问的是哪一类文件"。
FileDialogResult AppSession::ask_for_a_path(const FileDialogRequest &request) {
    if (host_.ask_a_path) return host_.ask_a_path(request, &dialogs_);
    FileDialogResult result;
    result.source = "no-interface-layer";
    result.error = missing_interface_layer_reason("file dialog (" + request.what + ")");
    return result;
}

// 会话自己的 [WARN]/[FAIL] 也要有一个窗口出口：它们原来只落在 meta().log 里，状态栏与「关于」都看不见。
void AppSession::carry_session_log(AppOutcome &outcome) {
    if (!session_) return;
    for (const std::string &line : session_->meta().log) outcome.notes.push_back(line);
}

AppOutcome AppSession::open_project(const std::string &path, const std::string &action) {
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenProject);
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("open_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;   // "路径从哪来"那一格（结论里要用）
    }
    AppOutcome outcome = begin("open_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    // 开一个工程是**新**会话，而工程文件里没有这一格（它是"看的方式"）⇒ 回到缺省。判据钉的就是这一条：
    // 关掉工程再开，读到的是缺省，不是上一次切过的值。失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load_project(resolved, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening project " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening project " + quote(resolved) + ": format=" + quote(project_format_note_) +
                      ", model reference " + quote(project_reference_note_) + " (resolved to " +
                      quote(model_path_) + "), " + std::to_string(now.bones) + " bones, frame " +
                      std::to_string(now.start_frame) + ".." + std::to_string(now.end_frame) +
                      " (LIVE range; the load record load_end=" + std::to_string(now.load_end_frame) +
                      "), standing at frame " + std::to_string(now.frame) + " frame" + project_frame_note_ +
                      start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::save_project(const std::string &path, const std::string &action) {
    if (session_ == nullptr) {
        AppOutcome outcome = begin("save_project", action);
        outcome.status = "refused";
        outcome.message = "save project: there is no session yet (first new project / import PMX . VMD / open project) - "
                          "there is nothing to save and no half file to leave behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::SaveProject);
        request.suggested = suggested_project_name();
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("save_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = begin("save_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    ProjectEvidence evidence;
    if (!session_->save_project(resolved, &evidence)) {
        outcome.status = "refused";
        outcome.message = "saving project " + quote(resolved) + " failed:" + evidence.error +
                          " (this one is NAMED; nothing at all was touched before the write - the project file is written in one go by the existing implementation)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    project_path_ = resolved;
    //   存盘成功 ⇒ 存盘点跟到此刻那一版上（"保存成功之后不算脏"）。**失败时一个字节都不记**：
    //   上面那条失败路原样退回，于是那份改动照旧算未保存。
    save_point_edit_version_ = session_->edit_version();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "saving project " + quote(resolved) + ":" + std::to_string(evidence.document_bytes) +
                      " bytes sha256=" + evidence.document_sha256 + "; model reference " +
                      quote(evidence.model_reference) + "; the motion is EMBEDDED (bone keys " +
                      std::to_string(evidence.bone_keys) + " / morph keys " +
                      std::to_string(evidence.morph_keys) + " / camera keys " +
                      std::to_string(evidence.camera_keys) + "); end frame: the load record end=" +
                      std::to_string(evidence.record_end) + " the live value end_live=" +
                      std::to_string(evidence.live_end) + "; * saving is not an undoable action (stack depth " +
                      std::to_string(evidence.stack_depth_before) + " -> " +
                      std::to_string(evidence.stack_depth_after) + " is bit-for-bit unchanged) *";
    return finish(std::move(outcome));
}

//
// 为什么是工作线程：导出是一次分钟级的长算子调用。另一条路（UI 线程上跑算子 + 在进度回调里泵事件循环）
// 会让任意用户代码在算子的调用栈上重入 —— 用户点一下菜单就有第二份烘焙在同一段栈上跑起来。
// 代价：跨线程的数据要逐条点名（这条路上只有按值拷进 lambda 的 Params 与下面那个 mutex 保护的队列）；
// 并且算子必须能在非 UI 线程上跑 —— bake 那条路不碰 Qt、不碰 CPython、没有可变全局状态（别的算子要各自审）。
// 起线程之前把要用的会话值拷成局部量：那不是防御性复制，是「导出读的是开始那一刻的快照」这条语义。
//
//
//
//
struct ExportJob {
    std::mutex mutex;
    std::deque<OperatorProgress> pending;   // 还没交给前端的进度事件（**按序**：工作线程只 push_back）
    bool finished = false;
    bool abandoned = false;                 // 被取消 ⇒ UI 线程不再等它：结果丢掉，工作线程收尾时自己清临时目录
    OperatorResult result;
    std::string problem;
    CallStatus status = CallStatus::Ran;
    std::string worker_exception;           // 工作线程里抛出来的异常（点名；非空 ⇒ 这一跑没成）
};

std::string export_progress_text(const AppExportProgressReport &report) {
    std::string text = "; * during the export (run on a WORKER THREAD while the UI thread only pumps the event loop): frame progress " +
                       std::to_string(report.frame_events) + " (" + std::to_string(report.frame_first) +
                       ".." + std::to_string(report.frame_done) + " / " + std::to_string(report.frame_total) +
                       " frames; +1 per frame=" + yes_no(report.frame_per_frame) + ", monotonically non-decreasing=" +
                       yes_no(report.frame_monotone) + "); stage events " + std::to_string(report.stage_events) +
                       " (last: " + (report.stage.empty() ? std::string("-") : report.stage) + " " +
                       std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps) +
                       "); the event loop was asked to turn " + std::to_string(report.pumps) +
                       " times (a self-reported ledger - the evidence that the event loop really turned is the probe's own tick count);"
                       "* this export CAN BE CANCELLED (the progress cell in the window carries a cancel control: a cancel is"
                       " noticed at the next frame boundary, nothing half-written is left on disk, and the file that was already there"
                       " is untouched byte for byte) *";
    if (report.callback_errors != 0) {
        text += "; * the progress callback threw " + std::to_string(report.callback_errors) +
                " exceptions (caught and NAMED: " + report.callback_error +
                ") - the export still ran to completion and not one byte of the product changed *";
    }
    return text;
}

// 两个钩子都由调用方装；没人装 ⇒ 仍然在别的线程上跑，只是没人听。
void AppSession::set_export_progress_callback(ExportProgressCallback callback) {
    export_progress_callback_ = std::move(callback);
}

void AppSession::set_event_loop_pump(std::function<void()> pump) { pump_ = std::move(pump); }

// 置旗标这件事本身没有前提（谁都可以置，包括别的线程）；它**只对置它的那一刻正在跑的那一次**有效，
// 因为每一次导出在第一步就把旗标清掉。
void AppSession::request_export_cancel() { export_cancel_requested_.store(true); }

//
//
//
// 交出去的动作是**这个会话**的动作：算子只吃文件路径，而从工程文件打开的会话没有源 VMD（动作内嵌）⇒ 必须先物化成一个临时 VMD。
// 物化走仓库唯一的 VMD 编码器 TimelineSession::write_motion_bytes，所以两条装载路在同一次输入下交给算子的是同一批字节。
//
// 产物的字节用算子自己写出来的那份文件（原样搬到人选路径，一个字节都不重编码）：自己编码写不出烘焙的结果（逐帧稠密的物理 / IK 键）。
//
// 落盘是 <path>.part + 改名：写盘中途失败就删掉 .part，盘上原有的文件一个字节都没动；
// 算子顺手写的 manifest 写在临时目录里、随它一起删（manifest 不是 GUI 的交付物）。
AppOutcome AppSession::export_baked_vmd(const std::string &path, const std::string &action) {
    //
    // 导出期间 UI 线程在泵事件循环（窗口还能被用）⇒ 用户再点一次导出是真的够得着的：两次烘焙落在同一个临时目录上会把第一次的产物踩烂 ⇒ 点名拒绝，一个字都不写。
    // 它不是禁用整个窗口：别的命令照常可用（工作线程跑的是开始那一刻的快照）。
    if (export_in_progress_) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: an export is ALREADY RUNNING (the previous one has not finished) - only one at a time,"
                          " two bakes would land in the same temporary directory and trample the first product. Come back once it has finished"
                          " (this export can be cancelled from the window's progress cell: the cancel is noticed at the next frame"
                          " boundary).";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: there is no session yet (first new project / import PMX . VMD / open project) - "
                          "there is no motion to collapse into pure FK and no half product to leave behind.";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (!state().has_motion) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: this session has no motion yet (only a model) - what is baked is THIS SESSION'S MOTION,"
                          " with no motion there is nothing to collapse into pure FK. Import a .vmd first, or open a project with an embedded motion."
                          ".";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::ExportBakedVmd);
        request.suggested = suggested_export_name();
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("export_baked_vmd", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = do_export_baked_vmd(resolved, action, std::move(notes));
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    return outcome;
}
// ============================ 判据那条「按住」缝（验收注入，不是产品行为） ============================
//
//   $MMDM_EXPORT_HOLD=<dir>：这一次导出在它的**第一条帧进度边界**上停住，直到判据写下 <dir>/go。
//
//   它要的是"某件事正在飞"这个**前提按构造开出来** —— 今天那几条前提靠抢一个 0.28 s / 2 s 的窗：
//   机器一忙窗先没了，而判词说得像产品坏了。这里停住的正是**真的在飞**的那一次导出本身：算子已经
//   跑起来、第一条帧进度已经报出去、盘上还没有产物，于是那条请求**还没有答案**（判据等的就是它）。
//
//   三条纪律（spec §Implementation Decisions 8；先例是 cli/session_host.cpp 的 $MMDM_SESSION_HOST_CLAIM_HOLD）：
//     ① **只开窗口**：不改任何答案、任何产物字节、任何退出码 —— <dir> 由判据点名，写进去的那一份
//        空文件在**产品之外**，不参与任何一条答案的组装；
//     ② **缺省不存在**：不设它时这一段一步都不走（那条路逐字与从前相同：只多一次空串判断）；
//     ③ **信号，不是钟**：这条缝自己**不看钟、不设界**，出口只有两个可判事件 —— <dir>/go 出现
//        （判据说走），或者产品自己那条协作取消（kill / quit 落在这条缝上时置的那个旗标）把这一跑
//        收掉。等待里那一次 yield 只是让出调度，不是界。
//
//   落点（**唯一一个具名的点**）：导出那条路上唯一的取消判定点上 —— do_export_baked_vmd 里抽干进度
//   队列那一步（drain），每一条进度事件之后、查取消旗标之前的那个进度边界。它在**会话那一半**（src/session 不链 Qt）⇒ 两台宿主
//   （窗口那一台与自己起的那一台后台宿主）经过的是同一个函数，"这一刻它真的在飞"在两台上是同一件事。
//
//   一次导出按一次（第一次走到那个边界时），<dir>/go 已经在 ⇒ 直接过去：判据写一次就把这条门打开到
//   进程结束，要按住第二次（同一个进程里的第二次导出）就把它删掉。
std::string the_export_hold_dir()
{
    const char *const hold = std::getenv("MMDM_EXPORT_HOLD");
    return (hold == nullptr || *hold == '\0') ? std::string() : std::string(hold);
}

template <typename CancelRequested>
void hold_here_until_the_criterion_says_go(const std::string &dir, bool *held,
                                           const CancelRequested &cancel_requested)
{
    if (dir.empty() || *held) return;
    *held = true;
    const std::filesystem::path root = std::filesystem::u8path(dir);
    std::error_code error;
    std::filesystem::create_directories(root, error);
    const std::string go_path = (root / "go").u8string();
    //   "这一刻那件事真的在飞"：判据等的是**这条路径出现**（不是一段时间），而它留在原处 —— 判据要的
    //   那份字据由产品写下，不是判据自己写出来的。
    {
        std::ofstream marker(root / "held", std::ios::binary | std::ios::trunc);
    }
    std::fprintf(stderr,
                 "[WARN] $MMDM_EXPORT_HOLD=%s is injected: this export parks at its first frame progress"
                 " boundary until %s appears (a TEST INJECTION, not a normal path; it opens a window and"
                 " changes no answer, no product byte and no exit code).\n",
                 dir.c_str(), go_path.c_str());
    std::fflush(stderr);
    for (;;) {
        if (std::filesystem::exists(root / "go", error)) return;   // 判据说走
        if (cancel_requested()) return;                            // 产品自己那条协作取消照样收得掉它
        std::this_thread::yield();                                 // 让出调度：不看钟，也不设界
    }
}

// 顺序：先把能拒的都拒掉再动盘（拒绝时连临时目录都不建）。
AppOutcome AppSession::do_export_baked_vmd(const std::string &resolved, const std::string &action,
                                           std::vector<std::string> notes) {
    //   每一次导出在**起步时**清一次取消旗标：旗标只对「置它的那一刻正在跑的那一次」有效 ——
    //   否则一次取消会把**下一次**导出也杀掉（那是一条没人按过的取消变成静默状态的老路）。
    export_cancel_requested_.store(false);
    AppOutcome outcome = begin("export_baked_vmd", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(outcome);
    };

    // 与文件对话框那一层同一套判据（目录要在、目标不能是目录）：探针的 op 显式给路径、绕过了那一层，所以命令这一层必须自己兜住。
    const std::filesystem::path fs_target = std::filesystem::u8path(resolved);
    const std::filesystem::path parent = fs_target.parent_path();
    std::error_code fs_error;
    if (!parent.empty() && !std::filesystem::is_directory(parent, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) + ": the DIRECTORY to write into does not exist:" +
                      quote(parent.string()) + " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) + ": the target is already a DIRECTORY, cannot write into it - "
                      "the product path must point at a file (this layer does not guess which one you meant).");
    }
    //   目标位置上原本有没有文件（取消时的结论要说清「原有的那份一个字节都没动」还是「这一次没写出任何文件」）：
    //   取在**这一跑动盘之前**，所以它说的是这一跑之前的事实。
    std::error_code target_probe_error;
    const bool target_existed = std::filesystem::is_regular_file(fs_target, target_probe_error);

    outcome.export_attempted = true;
    std::vector<std::uint8_t> motion_bytes;
    std::string encode_error;
    if (!session_->write_motion_bytes(&motion_bytes, &encode_error)) {
        return refuse("export baked VMD: encoding THIS SESSION'S MOTION into VMD failed:" + encode_error +
                      " (the only encoder = reproduce_motion in eval/vmd_draft.h) - not one byte was written out.");
    }
    outcome.export_motion_bytes = motion_bytes.size();
    outcome.export_motion_sha256 = sha256_of_bytes(motion_bytes);
    outcome.export_motion_matches_source = session_->carrier().matches_source;

    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot get the system temporary directory (" + fs_error.message() +
                      ") - the operator needs an output directory and without it there is nothing to run (not one byte was written out).");
    }
    // 摘要取的是**绝对**目标路径：同一个相对路径在两个 checkout 下是两个目标，用相对路径当键会把
    // 它们指进同一个目录、互相删对方的产物。名字里再带进程身份 —— 同一台机器上两个进程导出同一个
    // 目标时也各用各的目录（同一个目标重复导出不再靠复用目录来"不越积越多"）。
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(fs_target, absolute_error);
    const std::string scratch_key = (absolute_error ? fs_target : absolute_target).u8string();
    const std::filesystem::path scratch =
        temp_root /
        ("mmdm-export-baked-vmd-" + sha256_of_text(scratch_key).substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, fs_error);
    std::filesystem::create_directories(scratch, fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot create the temporary directory " + quote(scratch.string()) + ":" +
                      fs_error.message() + " (not one byte was written out)");
    }
    outcome.export_scratch = scratch.string();
    const std::filesystem::path session_motion = scratch / "session-motion.vmd";
    {
        std::string write_error;
        if (!write_binary_bytes(session_motion.string(), motion_bytes.data(), motion_bytes.size(),
                                &write_error)) {
            std::filesystem::remove_all(scratch, fs_error);
            return refuse("export baked VMD: cannot write the temporary motion file " + quote(session_motion.string()) + ":" +
                          write_error + " (the temporary directory has been deleted; not one byte was written out)");
        }
    }
    outcome.export_motion_path = session_motion.string();

    //
    // 参数语义与 CLI 的 mmdm bake 同一套：profile none ⇒ --physics off（没有步进器 ⇒ 烘出来的就是窗口里那份 FK/IK）；
    // 别的 profile ⇒ --profile <名> --substeps <n> --physics on（--substeps 不配 --physics off：算子自己拒绝那个组合）。
    const TimelineRun &meta = session_->meta();
    const int start_frame = meta.start_frame;
    const int end_frame = static_cast<int>(session_->timeline_end());
    mmdm::Params params;
    params["model"] = model_path_;
    params["motion"] = session_motion.string();
    params["output-dir"] = scratch.string();
    params["start"] = std::to_string(start_frame);
    params["end"] = std::to_string(end_frame);
    if (meta.profile == "none" || meta.profile.empty()) {
        params["physics"] = "off";
    } else {
        params["physics"] = "on";
        // **身份**（T05）：交给算子的是会话**解析到的那一份**（来自文件 = 那条路径；来自内置默认 = 本次
        // 请求的那个拼写），外加它的来源摘要。只交名字（meta.profile 是 profile 的 name 字段）就等于让
        // 算子按名字重新解析一次 —— 同名的另一份文件会让导出的世界不是窗口里那个。
        params["profile"] = meta.profile_handover.empty() ? meta.profile : meta.profile_handover;
        if (!meta.profile_sha256.empty()) params["profile-sha256"] = meta.profile_sha256;
        // **有效值**（T07）：世界的重力是工程输入（工程文件里那一格优先；没有工程时才是 profile 的默认值），
        // 所以把它一起交给 bake —— 只交 profile 会让导出的世界用 profile 自己那份重力，于是"窗口跑 -50、
        // 导出跑 -98"又是两条路两个世界。
        params["gravity"] = number_text(meta.gravity.x) + "," + number_text(meta.gravity.y) + "," +
                            number_text(meta.gravity.z);
        params["substeps"] = std::to_string(meta.substeps);
    }
    std::string params_text;
    for (const auto &entry : params) {
        if (!params_text.empty()) params_text += " ";
        params_text += entry.first + "=" + quote(entry.second);
    }
    outcome.export_operator = "bake";
    outcome.export_params = params_text;

    //
    // UI 线程只做三件事：泵事件循环（窗口在烘焙期间真的在转）、抽干进度（工作线程排的队 -> 进度回调，只有主线程能做；
    // 回调抛异常 ⇒ 兜住 + 点名，继续跑），以及在**进度边界**上查一次取消旗标。
    //
    const std::string export_model_path = model_path_;
    const long long export_frame_total = end_frame - static_cast<long long>(start_frame) + 1;

    std::shared_ptr<ExportJob> job = std::make_shared<ExportJob>();
    const auto deliver = [&outcome, this](const OperatorProgress &event) {
        AppExportProgressReport &report = outcome.export_progress;
        if (event.kind == OperatorProgress::Kind::Frames) {
            if (report.frame_events == 0) {
                report.frame_first = event.done;
            } else {
                if (event.done < report.frame_done) report.frame_monotone = false;
                if (event.done != report.frame_done + 1) report.frame_per_frame = false;
            }
            ++report.frame_events;
            report.frame_done = event.done;
            report.frame_total = event.total;
        } else {
            ++report.stage_events;
            report.stage = event.stage;
            report.stage_step = event.step;
            report.stage_steps = event.steps;
        }
        if (!export_progress_callback_) return;   // 没人装 = 一条事件都不交给前端（纪律②：旁听）
        try {
            AppExportProgress front;
            front.frame_kind = event.kind == OperatorProgress::Kind::Frames;
            front.done = event.done;
            front.total = event.total;
            front.stage = event.stage;
            front.step = event.step;
            front.steps = event.steps;
            export_progress_callback_(front);
        } catch (const std::exception &error) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = std::string("the progress callback threw an exception:") + error.what();
            }
        } catch (...) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = "the progress callback threw (not a std::exception)";
            }
        }
    };
    //   取消的判定只有这一处 ：抽干队列时**每一条事件之后**查一次旗标（进度边界），外加每一次泵完
    //   事件循环之后查一次（收尾那一段 finalize 可能长时间不报帧）。一批事件挤在一起时，取消必须落在**按下
    //   那一刻**的那条边界上 —— 抽完一整批再查的话，「停在第几帧」就成了队列深度的函数。
    const auto cancel_requested = [this]() { return export_cancel_requested_.load(); };
    //   判据那条按住缝（见上面那一段）：判据点名的那一个目录，以及"这一次导出已经按过没有"那一位。
    const std::string export_hold_dir = the_export_hold_dir();
    bool held_open = false;
    const auto drain = [&job, &deliver, &cancel_requested, &export_hold_dir, &held_open](bool *cancelled) {
        std::deque<OperatorProgress> batch;
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            batch.swap(job->pending);
            finished = job->finished;
        }
        for (const OperatorProgress &event : batch) {
            deliver(event);
            //   进度边界：**这一处**就是那条按住缝站的地方（不设它时一步都不走，答案与产物一字不变）。
            hold_here_until_the_criterion_says_go(export_hold_dir, &held_open, cancel_requested);
            if (cancel_requested()) {
                *cancelled = true;
                break;
            }
        }
        return finished;
    };

    std::thread worker;
    try {
        worker = std::thread([job, params, scratch]() {
            // 进度出口装在这条线程上（thread_local）：它只往 job 的队列里塞事件，别的一概不碰。
            try {
                mmdm::set_operator_progress_sink([job](const OperatorProgress &event) {
                    std::lock_guard<std::mutex> lock(job->mutex);
                    job->pending.push_back(event);
                });
                job->status = call_operator("bake", params, job->result, Way::Execute, nullptr,
                                            &job->problem);
                mmdm::clear_operator_progress_sink();   // 装的那一处与清的那一处成对
            } catch (const std::exception &error) {
                job->worker_exception = error.what();
            } catch (...) {
                job->worker_exception = " (an exception that is not a std::exception)";
            }
            bool abandoned = false;
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                abandoned = job->abandoned;
                job->finished = true;
            }
            // 被取消的那一趟：UI 线程早就不等它了（见下面取消那一支）。算子写出来的东西在这个**临时**
            // 目录里（含它顺手写的 manifest），随它一起收干净 —— 盘上那一个字节都不是这次导出的产物。
            if (abandoned) {
                std::error_code cleanup_error;
                std::filesystem::remove_all(scratch, cleanup_error);
            }
        });
    } catch (const std::exception &error) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": cannot start the WORKER THREAD:" + error.what() +
                      " (the bake did not run - not one byte was written out by this run; the temporary directory has been deleted)");
    }
    export_in_progress_ = true;   // 只由 UI 线程写/读（重入的那一次也在 UI 线程上）
    bool cancelled = false;
    for (;;) {
        if (pump_) {
            ++outcome.export_progress.pumps;
            try {
                pump_();
            } catch (const std::exception &error) {
                // 泵坏了不许把这一跑拖死：记一次并继续等（工作线程照样在跑）。
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error =
                        std::string("the event loop pump threw an exception:") + error.what();
                }
            } catch (...) {
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error = "the event loop pump threw (not a std::exception)";
                }
            }
        } else {
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        if (cancel_requested()) {
            cancelled = true;
            break;
        }
        if (drain(&cancelled)) break;
        if (cancelled) break;
    }
    if (cancelled) {
        //   **取消是真的**：这一层不再等它跑完（等它跑完 = 「只是不写文件、活照跑完」，那不算取消）。
        //   代价写在明处：算子那一次调用**拦不住** —— 进度出口按设计是**旁听者**（operators/progress.h
        //   纪律③：出口坏了不许打断算子），所以它剩下的时间还在跑，但它只能写进**它自己的临时目录**；
        //   那些字节一律丢掉，目标路径一个字节都不碰（装盘只有成功那一支里那一次 rename 会做）。
        //   它跑完（或写不下去）时自己把那个临时目录收干净。
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            finished = job->finished;
        }
        if (finished) {
            worker.join();   // 已经跑完的那一瞬（队列挤在一起时会撞上）：join 立刻返回，不留下悬挂线程
        } else {
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                job->abandoned = true;
            }
            worker.detach();
        }
        export_in_progress_ = false;
        std::filesystem::remove_all(scratch, fs_error);   // 尽力而为：现在删得掉就现在删（工作线程收尾时再删一次）
        outcome.export_ran_operator = true;   // 算子真的跑了（只是它这一趟的结果被丢掉）
        outcome.export_cancelled = true;
        outcome.export_cancel_frame = outcome.export_progress.frame_done;
        const AppState now = state();
        //   取消落在哪条边界上要说清：0 条事件时「第 0 帧」是一句谎话（那是取消来得比第一条进度还早）；
        //   而收尾那一段（阶段名 finalize：派生逐帧稠密骨的曲线 → 编码 → 写暂存 → 改名）**一帧都不报**
        //   —— 那时帧读数已经等于总数，只说「第 N/N 帧」看起来像跑到了最后一帧。所以那一段换成点名
        //   **阶段**与**它在那一趟走到了哪里**（步号/步数，外加帧已经烘到哪儿），不拿帧号冒充那一段的进度。
        const AppExportProgressReport &export_report = outcome.export_progress;
        std::string cancelled_at;
        if (export_report.frame_done <= 0) {
            cancelled_at = "before frame 1 of " + std::to_string(export_frame_total);
        } else if (export_report.stage_events > 0 && !export_report.stage.empty() &&
                   export_report.frame_done >= export_frame_total) {
            cancelled_at = "after frame " + std::to_string(export_report.frame_done) + " of " +
                           std::to_string(export_frame_total) + " (the frame bake was complete), inside the '" +
                           export_report.stage + "' stage at step " + std::to_string(export_report.stage_step) +
                           "/" + std::to_string(export_report.stage_steps);
        } else {
            cancelled_at = "at frame " + std::to_string(export_report.frame_done) + " of " +
                           std::to_string(export_frame_total);
        }
        const std::string why =
            "export baked VMD " + quote(resolved) + ": CANCELLED " + cancelled_at +
            " (the cancel control in the window's progress cell was pressed) - NOTHING WAS INSTALLED: the target " +
            quote(resolved) +
            (target_existed ? " was not written by a single byte (the file that was already there still holds the same bytes)"
                            : " was not created at all (this run wrote no file there)") +
            ", no .part file was left behind, the temporary directory " + quote(scratch.string()) +
            " and the motion it held were deleted, and the session's undo stack is unchanged (depth " +
            std::to_string(now.undo_depth) + " cursor " + std::to_string(now.undo_cursor) +
            " -- an export was never an undoable action). The operator call that was already in flight is discarded:"
            " a listener cannot break the bake (see src/operators/progress.h), so its product is thrown away and never"
            " reaches the target. The session is free for another export.";
        outcome.status = "cancelled";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(std::move(outcome));
    }
    worker.join();
    export_in_progress_ = false;

    outcome.export_ran_operator = true;
    OperatorResult result = std::move(job->result);
    const std::string problem = job->problem;
    const CallStatus status = job->status;
    if (!job->worker_exception.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": an exception was thrown INSIDE THE WORKER THREAD:" +
                      job->worker_exception + " (the bake did not finish - the temporary directory has been deleted;"
                      " NOT ONE BYTE WAS WRITTEN OUT)");
    }
    outcome.export_operator_lines = result.log.size();
    // 算子的日志行附在结论里、不进命令日志：「每条 trigger 恰好一行」不受影响，而且这是真的跑了同一个算子的字据。
    for (const std::string &line : result.log) outcome.notes.push_back(line);
    if (status != CallStatus::Ran || !result.ok) {
        std::filesystem::remove_all(scratch, fs_error);
        const std::string why = problem.empty() ? unnamed_operator_failure(result) : problem;
        return refuse("export baked VMD " + quote(resolved) + ": the bake operator did not run (" +
                      (status == CallStatus::Ran ? std::string("the execute verdict is negative")
                                               : std::string("the operator entry refused")) +
                      ": " + why + " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }

    // 产物名用开始那一刻的模型路径算（model_path_ 在导出期间可能已经指向另一个模型）。
    const std::filesystem::path product_file = scratch / (file_stem(export_model_path) + "_baked.vmd");
    std::vector<std::uint8_t> product;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product_file.string(), product, read_error)) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the operator reports success, yet its product " +
                      quote(product_file.string()) + " cannot be read back:" + read_error +
                      " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    if (product.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product the operator wrote is an EMPTY file (0 bytes) - "
                      "an empty product is not green (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    // 算子**自己报出**了它写的那一份（摘要与字节数取自它手里的内存）。盘上这份必须与它说的一致：
    // 「输出目录里现成的那个文件就是结果」在并发或残留时会把别的进程的中间态安装出去。
    const OperatorOutput *declared = nullptr;
    for (const OperatorOutput &output : result.outputs) {
        if (output.role == "baked_vmd") {
            declared = &output;
            break;
        }
    }
    if (declared == nullptr) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the operator reports success, yet it did NOT NAME which"
        " product it wrote (role=baked_vmd) - without that ledger entry there is nothing to reconcile the one on disk against; it is not installed,"
                      " and success is not reported (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::filesystem::path declared_path = std::filesystem::u8path(declared->path);
    if (declared_path.lexically_normal() != product_file.lexically_normal()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product path reported by the operator " + quote(declared->path) +
                      " is not the one it should have written " + quote(product_file.string()) +
                      " (the ledger does not match so nothing is installed; the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string disk_sha = sha256_of_bytes(product);
    if (declared->bytes != static_cast<long long>(product.size()) || declared->sha256 != disk_sha) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product reported by the operator is " +
                      std::to_string(declared->bytes) + " bytes sha256=" + declared->sha256 + ", the one on disk is " +
                      std::to_string(product.size()) + " bytes sha256=" + disk_sha +
                      " - the two are not the same batch of bytes (what was read is not the one the operator just wrote); it is not installed and success is not reported"
                      " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string part_path = resolved + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, product.data(), product.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": writing to disk failed:" + write_error +
                      " (the temporary file " + quote(part_path) + " has been deleted - NO half product is left; the file that was there on disk"
                      " is untouched by a single byte)");
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), fs_target, fs_error);
    if (fs_error) {
        const std::string why = system_error_text(fs_error);
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": renaming the temporary file into the product failed:" + why +
                      " (the temporary file has been deleted - NO half product is left; the file that was there on disk is untouched by a single byte)");
    }
    //   判据那条自报出口（见 operators/export_report.h）：**做这次 rename 的这一处**报出提交
    //   那一刻 —— 哪条路径、多少字节、摘要是什么、这一趟报了几条进度事件（会话这一侧数的是它自己交出去的
    //   那几条，与它那条结论里报的是同一个数）。缺省不存在：不设那个变量时这一句是一个空判断。
    report_export_commit(resolved, static_cast<long long>(product.size()), disk_sha,
                         outcome.export_progress.frame_events + outcome.export_progress.stage_events);
    std::filesystem::remove_all(scratch, fs_error);   // 临时目录（含算子的 manifest.json）随它删掉

    outcome.export_ok = true;
    outcome.export_product_path = resolved;
    outcome.export_product_bytes = product.size();
    outcome.export_product_sha256 = disk_sha;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "export baked VMD: the product " + quote(resolved) + " " +
                              std::to_string(outcome.export_product_bytes) + " bytes sha256=" +
                              outcome.export_product_sha256;
    outcome.message = "export baked VMD " + quote(resolved) + ": the product " +
                      std::to_string(outcome.export_product_bytes) + " bytes sha256=" +
                      outcome.export_product_sha256 + "; what run_operator(\"bake\") through the OPERATOR ENTRY runs is"
                      " is the SAME operator (arguments:" + params_text + "); the motion handed to the operator is THIS SESSION'S MOTION"
                      " (materialised " + std::to_string(outcome.export_motion_bytes) + " bytes sha256=" +
                      outcome.export_motion_sha256 + ", the single encoder reproduce_motion; byte-for-byte identical to the source motion=" +
                      (outcome.export_motion_matches_source ? "1" : "0") + "); * the source PMX / source VMD "
                      "are not written by a single byte, and the product directory holds exactly one more file (the operator manifest is written into the temporary directory and"
                      " was deleted along with it) *" +
                      export_progress_text(outcome.export_progress);
    return finish(std::move(outcome));
}

std::string AppSession::suggested_export_name() const {
    const std::string stem = file_stem(model_path_.empty() ? std::string("model") : model_path_);
    return stem + "_baked.vmd";
}


}  // namespace gui
}  // namespace mmdm
