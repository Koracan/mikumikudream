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


//   常驻那一拍：会话这一侧只做"续走"那一半（一次续走），"点名"那一半由窗口做（这一拍的世界要交给
//   窗口）。导出预览下没有它 —— 这也是"切到导出预览时循环必停"那一半。
bool AppSession::resident_world_beat() {
    if (preview_ != kPreviewRealTime) return false;
    if (session_ == nullptr) return false;
    return session_->continue_the_world_one_beat();
}

bool AppSession::resident_loop_wanted() const {
    if (preview_ != kPreviewRealTime) return false;
    return session_ != nullptr && session_->world_stands_on_the_cursor();
}

void AppSession::set_viewport_size(int width, int height) {
    viewport_width_ = width > 0 ? width : 0;
    viewport_height_ = height > 0 ? height : 0;
    // 同一对像素同时给装配与拾取（一处读、两处用）⇒ 画出来的画面与点下去的射线不可能有两台相机。
    gizmo_.set_viewport_size(viewport_width_, viewport_height_);
}

//
AppSession::AppViewport AppSession::assemble_viewport() {
    AppViewport result;
    result.width = viewport_width_;
    result.height = viewport_height_;
    if (session_ == nullptr) {
        result.nothing_to_draw = true;
        result.problem = "there is no session yet - nothing to draw (first File -> New Project / Import PMX . VMD / Open Project)";
        return result;
    }
    if (session_->scene().models.empty()) {
        result.nothing_to_draw = true;
        result.problem = "the session has no model instance - no geometry to assemble (import a .pmx first, or open a project file)";
        return result;
    }
    result.attempted = true;
    result.frame = session_->display_frame();
    if (!viewport_size_known()) {
        result.problem = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                         std::to_string(viewport_height_) +
                         "): assembly wants a pair of pixels for the frame it builds - whoever draws hands"
                         " the width()/height() of what it draws into in before every command (the window"
                         " hands the real widget's own pair every command; a host with no widget of its own"
                         " hands in the canvas it assembles for), and handing 0x0 in is how a caller says it"
                         " has none.";
        return result;
    }
    SessionSceneRequest request;
    request.frame = result.frame;
    request.width = viewport_width_;
    request.height = viewport_height_;
    result.scene = build_viewport_scene_from_session(request, *session_);
    if (!result.scene.ok) {
        result.problem = result.scene.error;   // 装配自己的点名（例如会话还没求值到那一帧）
        return result;
    }
    result.ok = true;
    return result;
}

void AppSession::fill_appearance_from(AppOutcome *outcome, const AppViewport &assembly) {
    outcome->viewport_size_known = viewport_size_known();
    outcome->viewport_width = viewport_width_;
    outcome->viewport_height = viewport_height_;
    if (!assembly.attempted) return;   // 没有会话 / 没有模型：没东西可画（**不是**失败）
    outcome->upload_attempted = true;
    outcome->upload_frame = assembly.frame;
    if (!assembly.ok) {
        outcome->upload_error = assembly.problem;   // 点名（尺寸没交进来 / 会话不在这一帧 / …）
        return;
    }
    outcome->upload_ok = true;
    //   身份：这一批是哪一批。它与内容摘要是两件事 —— 后者只在有人点名时算（见 appearance()）。
    outcome->upload_identity = assembly.scene.identity;
    outcome->upload_frame = assembly.scene.frame;
    if (!assembly.scene.instances.empty()) {
        outcome->upload_vertices = assembly.scene.instances[0].vertex_count;
        outcome->upload_indices = assembly.scene.instances[0].indices.size();
    }
    outcome->upload_scene = assembly.scene;   // assembly 是 const（拷贝；widget 收的就是它）
}

//   要画的那一份（窗口）与要报的那一份（探针）走这里：它们**点名**要那一批字节，装配与它报出来
//   的那几格（身份 / 帧号 / 顶点 / 索引）才产生。装配本身只有一处（assemble_viewport），这里只是
//   把它写进这份结论 —— 于是"窗口里画的那一份"与"结论里报的那一份"是同一批字节。
void AppSession::name_the_appearance(AppOutcome *outcome) {
    if (outcome == nullptr) return;
    const AppViewport assembly = assemble_viewport();
    fill_appearance_from(outcome, assembly);
}

//   点名要的那个读数（那条算子的答案读的是它）：与 name_the_appearance() 是同一次装配的两种
//   用法 —— 一个写进结论的几格，一个交给调用方。
AppAppearance AppSession::appearance() {
    AppAppearance reading;
    if (session_ == nullptr) return reading;
    reading.has_session = true;
    const AppViewport assembly = assemble_viewport();
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.ok = assembly.ok;
    reading.problem = assembly.problem;
    if (!assembly.ok) return reading;
    reading.identity = assembly.scene.identity;
    //   这一条命令就是点名要它的人 ⇒ 那 64 位在这里现算：喂进去的就是装配出来的那几个 vector。
    reading.batch_sha256 = viewport_scene_digest(assembly.scene);
    if (!assembly.scene.instances.empty()) {
        reading.vertices = assembly.scene.instances[0].vertex_count;
        reading.indices = assembly.scene.instances[0].indices.size();
    }
    return reading;
}

//   那条算子：装配**现算**一次，读数交给调用方（好让它进这一条命令自己的答案），命令日志
//   照常留**恰好一行**。
AppOutcome AppSession::appearance_command(AppAppearance *reading, const std::string &action) {
    AppOutcome outcome = begin("appearance", action);
    const AppAppearance found = appearance();
    if (reading != nullptr) *reading = found;
    if (!found.has_session) {
        outcome.status = "refused";
        outcome.message = "appearance: there is no session yet (first File -> New Project / Import PMX . VMD)"
        " - there is no geometry to assemble into the batch of bytes the viewport uploads";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!found.attempted) {
        outcome.status = "refused";
        outcome.message = "appearance: this session has no model instance, so there is no geometry to"
        " assemble: " + found.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!found.ok) {
        outcome.status = "refused";
        outcome.message = "appearance: the batch of bytes the viewport would upload right now cannot be"
        " assembled: " + found.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "appearance: frame " + std::to_string(found.frame) + ", " +
                      std::to_string(found.vertices) + " vertices + " + std::to_string(found.indices) +
                      " indices, identity " + found.identity + ", batch_sha256 " + found.batch_sha256 +
                      " (it was assembled and its content digest was computed because this request named it:"
                      " the full-vertex skinning is the price of the assembly, and one more pass over those"
                      " bytes is the price of the digest)";
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_viewport_assembly(const std::string &action) {
    AppOutcome outcome = begin("assemble_viewport", action);
    const AppViewport assembly = assemble_viewport();
    outcome.viewport_size_known = viewport_size_known();
    outcome.viewport_width = viewport_width_;
    outcome.viewport_height = viewport_height_;
    if (!assembly.ok) {
        outcome.status = "refused";
        outcome.message = "assembly (the batch of bytes the viewport uploads) was refused:" + assembly.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "assembly: session frame " + std::to_string(assembly.frame) + ", viewport " +
                      std::to_string(assembly.width) + "x" + std::to_string(assembly.height) +
                      " (aspect " + number_text(static_cast<double>(assembly.scene.aspect)) + "), " +
                      std::to_string(assembly.scene.vertex_bytes / sizeof(float) / cpu_render::kViewportVertexFloats) +
                      " vertices + " +
                      std::to_string(assembly.scene.index_bytes / sizeof(std::uint32_t)) + " indices (" +
                      std::to_string(assembly.scene.vertex_bytes) + " + " +
                      std::to_string(assembly.scene.index_bytes) + " bytes), identity " +
                      assembly.scene.identity + "; camera " + assembly.scene.camera_source +
                      " (from_track=" + (assembly.scene.camera_from_track ? "true" : "false") +
                      ", camera_matrix_sha256=" + assembly.scene.camera_matrix_sha256 + ")";
    // 这一条命令就是"点名要外观"的那一条：它把**刚装出来的**那一批写进自己的结论（不重装一遍）。
    fill_appearance_from(&outcome, assembly);
    return finish(std::move(outcome));
}

//
AppOutcome AppSession::note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                                    const std::string &action) {
    AppOutcome outcome = begin("playback_ticks", action);
    outcome.playback_ticks = ticks;
    outcome.playback_from_frame = from_frame;
    outcome.playback_to_frame = to_frame;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "play: there is no session yet (first File -> New Project / Import PMX . VMD) - " +
                          std::to_string(ticks) + " ticks advanced nothing (the widget's own cursor still moves,"
                          " but that is not this session playing)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int live = session_->display_frame();
    outcome.playback_widget_matches_session = live == to_frame && live == session_frame;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "play: the timeline widget ran " + std::to_string(ticks) + " ticks (each tick goes through "
                      "TimelineSession::advance()), cursor " + std::to_string(from_frame) + " -> " +
                      std::to_string(to_frame) + "; the session now stands at frame " + std::to_string(live) +
                      " (the widget cursor == the session frame = " +
                      (outcome.playback_widget_matches_session ? "1" : "0") +
                      "; playing to the end pauses, it neither wraps nor goes out of range)";
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_console(const std::string &code, const std::string &verdict, bool ok,
                                    const std::string &action) {
    AppOutcome outcome = begin("console", action);
    outcome.ok = ok;
    outcome.status = ok ? "ok" : "refused";
    outcome.message = "python console (" + std::to_string(code.size()) + " bytes of code): " + verdict;
    return finish(std::move(outcome));
}

//
// 无头下 QRhiWidget 拿不到 RHI ⇒ 一次上传都不会发生：空账本与画面没动在输出里一模一样 ⇒ 在这里点名说清要真窗口，不许当绿。
AppOutcome AppSession::note_viewport_ledger(std::size_t uploads, const std::string &first_identity,
                                             const std::string &last_identity, int last_scene_frame,
                                             std::size_t last_vertex_bytes, const std::string &platform,
                                             const std::string &action) {
    AppOutcome outcome = begin("upload_ledger", action);
    //   平台名是**调用方的参数**（读到它的那一侧自己读）：这一份读数（谁真的上传过几次）本来就是
    //   窗口那一边的东西，所以没有界面层那一层的调用方给它空串 —— 那一格是**具名拒绝**，不当绿。
    outcome.upload_platform = platform;
    if (platform.empty()) {
        outcome.status = "refused";
        //   那一句只有一处出处（算子层那一句具名理由）：这里只报"读的是哪一份账"。
        outcome.message = missing_interface_layer_reason("the upload ledger (Viewport::uploads())");
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (platform == "offscreen") {
        outcome.status = "refused";
        outcome.message =
            "the upload ledger (Viewport::uploads()) needs a REAL WINDOW: this is HEADLESS (platform=offscreen) - "
            "the offscreen platform plugin has no RhiBasedRendering capability => the viewport gets no RHI => NOT ONE upload happens,"
            " so the ledger is necessarily empty. An empty ledger is NOT green (headless, that-the-picture-follows cannot be judged at all: the ledger is written when the GPU really receives a batch)."
            " To read the real ledger: set QT_QPA_PLATFORM=windows and run the same window_probe entry again"
            " (src/gui/main.cpp waits for a REAL upload after every op, then hands the uploads() ledger over here).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (uploads == 0) {
        outcome.status = "refused";
        outcome.message = "upload ledger (Viewport::uploads()): real window (platform=" + platform +
                          ") came up, but the widget uploaded NOT ONCE (0 uploads) - that means initialize() did not succeed,"
                          " or no set_scene ever reached render(). This is not an empty ledger, it is"
                          " the picture never moved at all (rc=1).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.upload_records = uploads;
    outcome.upload_first_identity = first_identity;
    outcome.upload_last_identity = last_identity;
    outcome.upload_last_scene_frame = last_scene_frame;
    outcome.upload_last_vertex_bytes = last_vertex_bytes;
    const bool changed = first_identity != last_identity;
    outcome.message = "upload ledger (Viewport::uploads(), platform=" + platform + "): really uploaded " +
                      std::to_string(uploads) + " times; first identity " + first_identity + "; last identity " +
                      last_identity + " (scene frame " + std::to_string(last_scene_frame) + ", vertices " +
                      std::to_string(last_vertex_bytes) + " bytes); identities changed=" +
                      (changed ? std::string("yes") : std::string("no"));
    return finish(std::move(outcome));
}

//

bool AppSession::view_gesture_ready(AppOutcome *outcome, const std::string &what) {
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome->status = "refused";
        outcome->message = what + ": there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                          "without a session there is no camera to move (and no session camera either)";
        last_error_ = outcome->message;
        return false;
    }
    if (!viewport_size_known()) {
        outcome->status = "refused";
        outcome->message = what + ": the real widget pixels of the viewport are " + std::to_string(viewport_width_) + "x" +
                          std::to_string(viewport_height_) + " (size zero) - navigation changes the aspect "
                          "of the camera matrix and reassembles; without pixels there is no such step (0x0 is always a named refusal,"
                          " and a constant is never substituted)";
        last_error_ = outcome->message;
        return false;
    }
    return true;
}

EditorCamera AppSession::editor_camera_seeded() {
    const EditorCamera &current = session_->editor_camera();
    if (current.active) return current;
    // 没导航过（或刚对齐过）：从会话相机此刻那一帧播种 ⇒ 第一下不跳变。
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    return editor_camera_from(session_->session_camera_only(static_cast<FrameIndex>(frame)).camera);
}

AppOutcome AppSession::apply_view_gesture(AppOutcome *outcome, const EditorCameraStep &step,
                                          const std::string &phase, const std::string &button) {
    outcome->view_nav.attempted = true;
    outcome->view_nav.gesture = step.gesture;
    outcome->view_nav.phase = phase;
    outcome->view_nav.button = button;
    outcome->view_nav.dx = step.dx;
    outcome->view_nav.dy = step.dy;
    outcome->view_nav.steps = step.steps;
    outcome->view_nav.clamped = step.clamped;
    outcome->view_nav.clamp = step.clamped ? std::string(editor_camera_clamp_name(step.clamp)) : std::string();
    outcome->view_nav.clamp_text = step.clamp_text;
    outcome->view_nav.handled = true;
    if (!step.ok) {
        outcome->status = "refused";
        outcome->message = step.problem;
        last_error_ = outcome->message;
        return finish(std::move(*outcome));
    }
    const EditorCamera &now = session_->editor_camera();
    outcome->view_nav.changed = (step.gesture == "zoom")
                                    ? step.distance_before != step.distance_after
                                    : (step.dx != 0.0f || step.dy != 0.0f);
    const std::string man = step.gesture == "pan" ? std::string("Shift+middle button")
                           : step.gesture == "zoom" ? std::string("wheel") : std::string("middle button");
    outcome->ok = true;
    outcome->status = "ok";
    outcome->message = std::string("view navigation (") + step.gesture + ", " + man + "): " +
                       (step.gesture == "orbit"
                            ? ("yaw " + number_text(step.yaw_before) + " -> " + number_text(step.yaw_after) +
                               ", pitch " + number_text(step.pitch_before) + " -> " +
                               number_text(step.pitch_after) + " (" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " pixels)")
                        : step.gesture == "pan"
                            ? ("pivot (" + vec3_text(step.pivot_before) + ") -> (" +
                               vec3_text(step.pivot_after) + ") (" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " pixels; one pixel = " +
                               number_text(step.world_per_pixel) + " MMD units)")
                            : ("distance " + number_text(step.distance_before) + " -> " +
                               number_text(step.distance_after) + " (scrolled " + std::to_string(step.steps) +
                               " notches)")) +
                       "; who wins = the editor camera (" + (now.active ? std::string("active") : std::string("?!")) +
                       ") - the session camera (" + std::string("track / default camera") + ") did not move by a single byte,"
                       " and the export still uses it; to get back to the session camera: View -> Align Camera to Session";
    if (step.clamped) {
        outcome->message += "; * at the limit * " + step.clamp_text;
    }
    return finish(std::move(*outcome));
}

AppOutcome AppSession::orbit_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("orbit", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";   // 无头 op 与"中键拖"**同一条数学**：这里如实说它是什么
    if (!view_gesture_ready(&outcome, "orbit")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_orbit(&editor, dx, dy);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::pan_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("pan", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "pan")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_pan(&editor, dx, dy, viewport_height_);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::zoom_view(int steps, const std::string &action) {
    AppOutcome outcome = begin("zoom", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "wheel";
    if (!view_gesture_ready(&outcome, "dolly (zoom)")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_zoom(&editor, steps);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "wheel");
}

//
// 回去 = active=false（相机回到会话相机）+ 把编辑器状态重新播种成此刻的会话相机 ⇒ 下一次导航从你正在看的地方接着走。
AppOutcome AppSession::align_view(const std::string &action) {
    AppOutcome outcome = begin("align_camera", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = editor_camera_gesture_name(EditorCameraGesture::Align);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (!view_gesture_ready(&outcome, "align camera")) return finish(std::move(outcome));
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    const SessionCamera session_view =
        session_->session_camera_only(static_cast<FrameIndex>(frame));
    EditorCamera editor = editor_camera_from(session_view.camera);
    editor.active = false;       // ← 交出控制权：会话相机在赢（见 session/session_camera.h 的 view_camera_at）
    const float aspect = viewport_aspect();
    const bool was_active = session_->editor_camera().active;
    session_->set_editor_camera(editor);
    outcome.view_nav.changed = was_active;   // 原来就是会话相机 ⇒ 这一次没换人（但仍然是成功的一条命令）
    outcome.view_nav.handled = true;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("align camera to session: the viewport camera goes back to the SESSION CAMERA (") + session_view.source +
                      "; frame " + std::to_string(frame) + ", camera_matrix_sha256=" +
                      session_camera_matrix_sha256(session_view.camera, aspect) +
                      ") - before that it was" + (was_active ? " the editor camera (switched away by the mouse navigation)" : " already the session camera") +
                      "; the numbers of the editor camera (pivot / yaw / pitch / distance) are RE-SEEDED with the values the session camera has right now"
                      " (the next navigation continues from where you are looking, it does not jump)";
    return finish(std::move(outcome));
}

//
// 导航真的改了会话的视图状态 ⇒ 每个鼠标事件都要有一条字据（左键不是 orbit 这句话就长在这条日志上）；代价是拖一次留下 n 行日志。
AppOutcome AppSession::navigate_view(const ViewNavigationEvent &event, const std::string &action) {
    const ViewGesture gesture = view_navigation_gesture(event.button, event.shift, event.phase);
    const std::string phase = view_pointer_phase_name(event.phase);
    const std::string button = view_pointer_button_name(event.button);
    AppOutcome outcome = begin("view_navigation", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = view_gesture_name(gesture);
    outcome.view_nav.phase = phase;
    outcome.view_nav.button = button;
    if (gesture == ViewGesture::Select) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation:") + phase + ":" + button +
                          " is NOT navigation (as in Blender: the left button = select / operator) - this event goes to"
                          " the old pick / operator path (the press/move/release bytes are untouched);"
                          " not a single number of the camera changed (navigation is: middle button orbit / Shift+middle button pan / wheel zoom)";
        return finish(std::move(outcome));
    }
    if (gesture == ViewGesture::None) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation:") + phase + ":" + button +
                          " is consumed by nobody (there is no context menu today) - the camera did not move and this does not go down the pick path either";
        return finish(std::move(outcome));
    }
    if (!view_gesture_ready(&outcome, "view navigation (" + phase + ":" + button + ")")) {
        return finish(std::move(outcome));
    }
    if (event.phase == ViewPointerPhase::Release) {
        const bool was = nav_drag_.active;
        nav_drag_.active = false;
        outcome.view_nav.handled = true;
        outcome.view_nav.changed = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation (") + outcome.view_nav.gesture + "): this drag ended"
                          " (release " + button + ") - " +
                          (was ? "the numbers of the camera stay at the moment of the release" : "this button was NEVER pressed: this release is not the end of a drag"
                          " (the verdict only covers press/drag, this one is stated truthfully)");
        return finish(std::move(outcome));
    }
    EditorCamera editor = editor_camera_seeded();
    EditorCameraStep step;
    if (event.phase == ViewPointerPhase::Wheel) {
        step = editor_camera_zoom(&editor, event.steps);
    } else {
        float dx = 0.0f, dy = 0.0f;
        if (event.phase == ViewPointerPhase::Drag) {
            if (!nav_drag_.active) {
                outcome.view_nav.handled = true;
                outcome.status = "refused";
                outcome.message = "view navigation (" + phase + ":" + button + ") was refused: it was NEVER PRESSED -"
                                  " a drag starts with a press (without an anchor there is no delta; the last position is not guessed)";
                last_error_ = outcome.message;
                return finish(std::move(outcome));
            }
            dx = event.x - nav_drag_.x;
            dy = event.y - nav_drag_.y;
        }
        if (!nav_drag_.active) {
            nav_drag_.active = true;
            nav_drag_.button = event.button;
        }
        nav_drag_.x = event.x;
        nav_drag_.y = event.y;
        step = gesture == ViewGesture::Pan ? editor_camera_pan(&editor, dx, dy, viewport_height_)
                                           : editor_camera_orbit(&editor, dx, dy);
    }
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, phase, button);
}

AppOutcome AppSession::note_bone_pixel(int bone, const std::string &action) {
    AppOutcome outcome = begin("pixel_of", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = "-";
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "bone pixel (pixel-of:" + std::to_string(bone) + "): there is no session yet"
        " (first File -> New Project / Import PMX . VMD / Open Project) - without an evaluated result there is no"
        " bone world position";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoSession::BonePixelProjection projection = gizmo_.project_bone_pixel(bone);
    outcome.bone_pixel = projection;
    if (!projection.ok) {
        outcome.status = "refused";
        outcome.message = "bone pixel (pixel-of:" + std::to_string(bone) + ") was refused:" + projection.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "bone pixel: bone #" + std::to_string(projection.bone) + " " + quote(projection.bone_name) +
                      " frame " + std::to_string(projection.frame) + " world position at frame (" +
                      vec3_text(projection.world) + ") projected to pixel (" + number_text(projection.pixel.x) +
                      ", " + number_text(projection.pixel.y) + "), viewport " +
                      std::to_string(projection.width) + "x" + std::to_string(projection.height) +
                      " (camera " + projection.camera_source + ", matrix_sha256=" +
                      projection.camera_matrix_sha256 + "; the only projection implementation is "
                      "project_world_to_pixel in session/gizmo.h - the inverse used by picking in session/selection.h is a SECOND INDEPENDENT implementation)";
    return finish(std::move(outcome));
}

AppViewCamera AppSession::view_camera() const {
    AppViewCamera view;
    if (session_ == nullptr) return view;
    view.has_session = true;
    view.width = viewport_width_;
    view.height = viewport_height_;
    view.frame = session_->display_frame();
    const EditorCamera &editor = session_->editor_camera();
    view.editor_camera = editor.active;
    view.pivot = editor.pivot;
    view.yaw = editor.yaw;
    view.pitch = editor.pitch;
    view.distance = editor.distance;
    const FrameIndex frame = static_cast<FrameIndex>(view.frame >= 0 ? view.frame : session_->meta().start_frame);
    const SessionCamera current = session_->camera_at(frame);              // ← 谁在赢（唯一一处）
    const SessionCamera only = session_->session_camera_only(frame);      // ← 会话相机自己（没被污染的那一台）
    view.camera_source = current.source;
    view.session_camera_source = only.source;
    if (viewport_size_known()) {
        const float aspect = static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_);
        view.assembly_camera_sha256 = session_camera_matrix_sha256(current.camera, aspect);
        view.picking_camera_sha256 = session_camera_matrix_sha256(gizmo_.camera(), aspect);
        view.session_camera_sha256 = session_camera_matrix_sha256(only.camera, aspect);
        view.cameras_matched = !view.assembly_camera_sha256.empty() &&
                              view.assembly_camera_sha256 == view.picking_camera_sha256;
    }
    return view;
}

namespace {

bool *the_panel_cell(AppViewFlags *flags, AppPanel panel) {
    switch (panel) {
        case AppPanel::Viewport: return &flags->viewport;
        case AppPanel::Timeline: return &flags->timeline;
        case AppPanel::Panels: return &flags->panels;
        case AppPanel::Console: return &flags->console;
    }
    return nullptr;
}

}  // namespace

const char *app_panel_name(AppPanel panel) {
    switch (panel) {
        case AppPanel::Viewport: return "viewport";
        case AppPanel::Timeline: return "timeline";
        case AppPanel::Panels: return "panels";
        case AppPanel::Console: return "console";
    }
    return "";
}

bool app_panel_from_name(const std::string &name, AppPanel *out) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels,
                                          AppPanel::Console};
    for (AppPanel panel : kThePanels) {
        if (name == app_panel_name(panel)) {
            if (out != nullptr) *out = panel;
            return true;
        }
    }
    return false;
}

std::string app_panel_names_text(const std::string &separator) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels,
                                          AppPanel::Console};
    std::string text;
    for (AppPanel panel : kThePanels) {
        if (!text.empty()) text += separator;
        text += app_panel_name(panel);
    }
    return text;
}

AppOutcome AppSession::move_camera(EditorCameraGesture gesture, float dx, float dy, int steps,
                                   const std::string &action) {
    switch (gesture) {
        case EditorCameraGesture::Orbit: return orbit_view(dx, dy, action);
        case EditorCameraGesture::Pan: return pan_view(dx, dy, action);
        case EditorCameraGesture::Zoom: return zoom_view(steps, action);
        case EditorCameraGesture::Align: break;
    }
    return align_view(action);
}

AppOutcome AppSession::toggle_panel(AppPanel panel, const std::string &action) {
    const std::string which = app_panel_name(panel);
    AppOutcome outcome = begin(("toggle_" + which).c_str(), action);
    bool *flag = the_panel_cell(&views_, panel);
    if (flag == nullptr) {
        outcome.status = "refused";
        outcome.message = "view " + quote(which) + " has no cell in this session (that is a defect, not a typo)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    *flag = !*flag;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "view " + quote(which) + " -> " + (*flag ? "shown" : "hidden");
    return finish(std::move(outcome));
}


}  // namespace gui
}  // namespace mmdm
