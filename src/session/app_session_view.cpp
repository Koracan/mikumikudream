#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/preview_modes.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"
#include "session/session_decls.h"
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
namespace {

//   顶点流缓冲那几格只有这一处说法：写了几次、新分配了几块、写进了别人还拿着的那一块的几次。
std::string vertex_buffer_cells(const AppSession &session) {
    return "vertex_buffer_writes=" + std::to_string(session.vertex_buffer_writes()) +
           " vertex_buffer_allocations=" + std::to_string(session.vertex_buffer_allocations()) +
           " vertex_buffer_writes_on_a_held_buffer=" + std::to_string(session.vertex_buffer_writes_on_a_held_buffer()) +
           " (the session never writes a buffer somebody else is holding: the pool only hands out a block"
           " nobody has, and the allocations are how many blocks it ever had to ask for)";
}

//   资产几何那几格：这一批每一条实例各说一句（同一个对象 = 索引流与材质段命中）。
std::string asset_geometry_cells(const std::vector<AppAssetGeometry> &geometries) {
    std::string text;
    for (std::size_t at = 0; at < geometries.size(); at++) {
        text += (text.empty() ? "" : "; ") + std::string("instance ") + std::to_string(at) +
                " asset_geometry_id=" + std::to_string(geometries[at].id) +
                " asset_geometry_reused=" + (geometries[at].reused ? "yes" : "no");
    }
    return text.empty() ? std::string("no instance was assembled") : text;
}

} // namespace

bool AppSession::resident_world_beat() {
    if (preview_ != kPreviewRealTime)
        return false;
    if (session_ == nullptr)
        return false;
    return session_->continue_the_world_one_beat();
}

bool AppSession::resident_loop_wanted() const {
    if (preview_ != kPreviewRealTime)
        return false;
    return session_ != nullptr && session_->world_stands_on_the_cursor();
}

void AppSession::set_viewport_pixel_ratio(float ratio) { viewport_pixel_ratio_ = ratio > 0.0f ? ratio : 1.0f; }

void AppSession::set_viewport_size(int width, int height) {
    viewport_width_ = width > 0 ? width : 0;
    viewport_height_ = height > 0 ? height : 0;
    gizmo_.set_viewport_size(viewport_width_, viewport_height_);
}

void AppSession::hand_the_batch_in(ViewportScene batch) {
    handed_batch_ = std::move(batch);
    has_handed_batch_ = true;
}

AppSession::AppViewport AppSession::assemble_viewport() {
    AppViewport result;
    result.width = viewport_width_;
    result.height = viewport_height_;
    if (has_handed_batch_) {
        //   外面装配好的那一批已经在会话里了：交出去的就是它（会话是唯一交画面的来源）。这一条排在最前：
        //   会话现在总是有一份（空工程也是工程），重装配会把外面那一批悄悄换成会话自己那一份。
        result.attempted = true;
        result.ok = true;
        result.frame = handed_batch_.frame;
        result.scene = handed_batch_;
        return result;
    }
    if (session_ == nullptr) {
        result.nothing_to_draw = true;
        result.problem =
            "there is no session yet - nothing to draw (first File -> New Project / Import PMX . VMD / Open Project)";
        return result;
    }
    //   0 份模型仍然要出一帧：空场景画的是"什么都没有"，而这一帧是真的（帧号、相机、身份都在），
    //   所以这里不早退成"没有画面"。
    result.attempted = true;
    result.frame = session_->display_frame();
    if (!viewport_size_known()) {
        result.problem = "the real widget pixels of the viewport have not been handed to the session (now " +
                         std::to_string(viewport_width_) + "x" + std::to_string(viewport_height_) +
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
    //   骨骼叠加层读会话自己那几格：开关是会话的，整组选中与主选中是拾取用的那一份（同一个骨架的号）。
    request.bones = bones_;
    request.selected_model = gizmo_.selection().model;
    request.selected_bones.assign(gizmo_.selected_bones().begin(), gizmo_.selected_bones().end());
    request.main_bone = gizmo_.selected_bone();
    result.scene = assemble_viewport_scene(request, *session_, &resident_assembly_);
    if (!result.scene.ok) {
        result.problem = result.scene.error;
        return result;
    }
    result.ok = true;
    return result;
}

void AppSession::fill_appearance_from(AppOutcome *outcome, const AppViewport &assembly) {
    outcome->viewport_size_known = viewport_size_known();
    outcome->viewport_width = viewport_width_;
    outcome->viewport_height = viewport_height_;
    if (!assembly.attempted)
        return;
    outcome->upload_attempted = true;
    outcome->upload_frame = assembly.frame;
    if (!assembly.ok) {
        outcome->upload_error = assembly.problem;
        return;
    }
    outcome->upload_ok = true;
    outcome->upload_identity = assembly.scene.identity;
    outcome->upload_frame = assembly.scene.frame;
    if (!assembly.scene.instances.empty()) {
        outcome->upload_vertices = assembly.scene.instances[0].vertex_count;
        outcome->upload_indices = assembly.scene.instances[0].still.indices.size();
    }
    outcome->upload_scene = assembly.scene;
}

void AppSession::name_the_appearance(AppOutcome *outcome) {
    if (outcome == nullptr)
        return;
    const AppViewport assembly = assemble_viewport();
    fill_appearance_from(outcome, assembly);
}

AppAppearance AppSession::appearance() {
    AppAppearance reading;
    if (session_ == nullptr)
        return reading;
    reading.has_session = true;
    const AppViewport assembly = assemble_viewport();
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.ok = assembly.ok;
    reading.problem = assembly.problem;
    if (!assembly.ok)
        return reading;
    reading.identity = assembly.scene.identity;
    reading.batch_sha256 = viewport_scene_digest(assembly.scene);
    reading.skins = assembly.scene.skin_count;
    reading.skins_by_model = assembly.scene.skin_by_model;
    reading.written_streams = assembly.scene.written_instances.size();
    reading.stream_standings = assembly.scene.stream_standings;
    reading.bone_matrix_bytes = assembly.scene.bone_matrix_bytes;
    reading.bone_matrix_rows = assembly.scene.bone_matrix_rows;
    reading.morph_weight_bytes = assembly.scene.morph_weight_bytes;
    reading.version_bone_matrix_rows = assembly.scene.version_bone_matrix_rows;
    reading.bone_matrix_sha256 = assembly.scene.bone_matrix_sha256;
    reading.digest_version = kViewportSceneDigestVersion;
    for (const ViewportInstanceData &instance : assembly.scene.instances) {
        AppAssetGeometry one;
        one.id = instance.still.geometry ? instance.still.geometry->id : 0;
        one.reused = instance.asset_geometry_reused;
        reading.geometries.push_back(one);
    }
    if (!assembly.scene.instances.empty()) {
        reading.vertices = assembly.scene.instances[0].vertex_count;
        reading.indices = assembly.scene.instances[0].still.indices.size();
    }
    return reading;
}

AppOutcome AppSession::appearance_command(AppAppearance *reading, const std::string &action) {
    AppOutcome outcome = begin("appearance", action);
    const AppAppearance found = appearance();
    if (reading != nullptr)
        *reading = found;
    if (!found.has_session) {
        outcome.status = "refused";
        outcome.message = "appearance: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there is no geometry to assemble into the batch of bytes the viewport uploads";
        last_error_ = outcome.message;
        return finish_a_reading(std::move(outcome));
    }
    if (!found.ok) {
        outcome.status = "refused";
        outcome.message = "appearance: the batch of bytes the viewport would upload right now cannot be"
                          " assembled: " +
                          found.problem;
        last_error_ = outcome.message;
        return finish_a_reading(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "appearance: frame " + std::to_string(found.frame) + ", " + std::to_string(found.vertices) +
                      " vertices + " + std::to_string(found.indices) + " indices, identity " + found.identity +
                      ", batch_sha256 " + found.batch_sha256 +
                      " (it was assembled and its content digest was computed because this request named it:"
                      " the full-vertex skinning is the price of the assembly, and one more pass over those"
                      " bytes is the price of the digest)";
    outcome.message += "; " + asset_geometry_cells(found.geometries) +
                       " (the index stream and the material segments live in those shared objects: the same object"
                       " means they hit, a new one means they were rebuilt; each model of the scene has its own, so"
                       " which one is current does not throw the other away)";
    outcome.message += "; bone matrices " + std::to_string(found.bone_matrix_rows) +
                       " x 64 = " + std::to_string(found.bone_matrix_bytes) + " bytes and morph weights " +
                       std::to_string(found.morph_weight_bytes) +
                       " bytes this beat (the half that changes every beat), batch digest version " +
                       found.digest_version;
    outcome.message += "; " + viewport_skin_cells(found.skins, found.skins_by_model, found.written_streams) +
                       " (how many times this assembly wrote a vertex stream for each model, the batch total, and"
                       " how many instances' vertex streams this beat wrote: one record, three readers; a beat"
                       " whose pose and asset did not change writes none)";
    outcome.message += "; " + viewport_stream_cells(found.stream_standings) +
                       " (one row per instance in scene order: whether this beat wrote that instance's vertex"
                       " stream or the bytes the batch holds are still the device's, and which condition decided"
                       " it - the pose identity, this instance's own version and the asset identity each answer"
                       " half)";
    outcome.message += "; " + viewport_version_cells(found.version_bone_matrix_rows) +
                       " (how many bone matrix rows this beat's versions were computed from: only the instances"
                       " whose pose moved are hashed again, the ones the batch already holds keep the version they"
                       " were written with)";
    outcome.message += "; " + vertex_buffer_cells(*this);
    return finish_a_reading(std::move(outcome));
}

AppOutcome AppSession::note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                                     const std::string &action) {
    AppOutcome outcome = begin("playback_ticks", action);
    outcome.playback_ticks = ticks;
    outcome.playback_from_frame = from_frame;
    outcome.playback_to_frame = to_frame;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "play: there is no session yet (first File -> New Project / Import PMX . VMD) - " +
                          std::to_string(ticks) +
                          " ticks advanced nothing (the widget's own cursor still moves,"
                          " but that is not this session playing)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int live = session_->display_frame();
    outcome.playback_widget_matches_session = live == to_frame && live == session_frame;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "play: the timeline widget ran " + std::to_string(ticks) +
        " ticks (each tick goes through "
        "TimelineSession::advance()), cursor " +
        std::to_string(from_frame) + " -> " + std::to_string(to_frame) + "; the session now stands at frame " +
        std::to_string(live) +
        " (the widget cursor == the session frame = " + (outcome.playback_widget_matches_session ? "1" : "0") +
        "; playing to the end pauses, it neither wraps nor goes out of range)";
    return finish(std::move(outcome));
}

const TimelineFrameSample *AppSession::the_playback_walks_a_beat() {
    if (session_ == nullptr || !playing_)
        return nullptr;
    if (session_->display_frame() >= static_cast<int>(session_->timeline_end())) {
        note_the_playback(false);
        return nullptr;
    }
    const TimelineFrameSample &sample = session_->advance();
    if (!session_->last_error().empty())
        note_the_playback(false);
    return &sample;
}

AppOutcome AppSession::note_console(const std::string &code, const std::string &verdict, bool ok,
                                    const std::string &action) {
    AppOutcome outcome = begin("console", action);
    outcome.ok = ok;
    outcome.status = ok ? "ok" : "refused";
    outcome.message = "python console (" + std::to_string(code.size()) + " bytes of code): " + verdict;
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_viewport_ledger(std::size_t uploads, const std::string &first_identity,
                                            const std::string &last_identity, int last_scene_frame,
                                            std::size_t last_vertex_bytes, const std::string &platform,
                                            const UploadFacts &facts, const std::string &action) {
    AppOutcome outcome = begin("upload_ledger", action);
    outcome.upload_platform = platform;
    if (platform.empty()) {
        outcome.status = "refused";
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
            " To read the real ledger: set QT_QPA_PLATFORM=windows and run the same python entry again"
            " (src/gui/main.cpp waits for a REAL upload after every op, then hands the uploads() ledger over here).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   一条上传记录也没有时不拒答"蒙了几次"：那一格是装配自己的计数，跟着它交下来的那一批走，
    //   与上传记录无关。上传那几格仍然只由记录答，所以空账在这里被点名，而不是被读成一排零。
    const bool a_record_exists = uploads > 0;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.upload_records = uploads;
    outcome.upload_first_identity = first_identity;
    outcome.upload_last_identity = last_identity;
    outcome.upload_last_scene_frame = last_scene_frame;
    outcome.upload_last_vertex_bytes = last_vertex_bytes;
    //   凭什么跳过：这一拍连同装配那一半的理由一起答出来——索引流与材质段住在共享的那一份
    //   资产几何里，同一个对象就是它们命中（不必重建），新的一个就是它们重建过。
    UploadFacts answered = facts;
    answered.skipped = facts.skipped + "; the assembly: " + asset_geometry_cells(appearance().geometries) +
                       " (the same object as the previous batch means the index stream and the material segments hit,"
                       " they were not rebuilt; a new one means they were rebuilt)";
    outcome.upload_last_facts = answered;
    const bool changed = first_identity != last_identity;
    outcome.message =
        "upload ledger (Viewport::uploads(), platform=" + platform + "): " +
        (a_record_exists ? "really uploaded " + std::to_string(uploads) + " times"
                         : std::string("a real window came up, but the widget uploaded NOT ONCE (0 uploads) - that"
                                       " means initialize() did not succeed, or no set_scene ever reached render()."
                                       " This is not an empty ledger, it is the picture never moved at all (rc=1),"
                                       " and not one upload cell of this answer is a reading")) +
        "; first identity " + first_identity + "; last identity " + last_identity + " (scene frame " +
        std::to_string(last_scene_frame) + ", vertices " + std::to_string(last_vertex_bytes) +
        " bytes); identities changed=" + (changed ? std::string("yes") : std::string("no"));
    //   这一拍重建了什么：新建了几个缓冲、传了多少字节、凭什么跳过 —— 连同这一批是哪一批。
    //   蒙皮次数读装配自己数的那一格（resident_assembly_），不从上传记录里再抄一份：记录不为它作证，
    //   所以一条记录也没有时这一格照样答。
    outcome.message +=
        "; " +
        viewport_skin_cells(resident_assembly_.skin_count, resident_assembly_.skin_by_model,
                            resident_assembly_.stream_writes.size()) +
        " (how many times the assembly wrote a vertex stream for each model of the batch it last assembled for the"
        " window, the batch total, and how many instances' vertex streams that beat wrote: the assembly's own"
        " record)";
    outcome.message += "; " + viewport_version_cells(resident_assembly_.version_bone_matrix_rows) +
                       " (how many bone matrix rows the assembly computed this beat's versions from: the ones"
                       " whose pose moved, not every instance's)";
    outcome.message += "; this batch identity=" + last_identity +
                       " created_vertex_buffers=" + std::to_string(facts.created_vertex_buffers) +
                       " created_skin_attribute_buffers=" + std::to_string(facts.created_skin_attribute_buffers) +
                       " created_index_buffers=" + std::to_string(facts.created_index_buffers) +
                       " created_material_buffers=" + std::to_string(facts.created_material_buffers) +
                       " created_world_line_buffers=" + std::to_string(facts.created_world_line_buffers) +
                       " created_bone_matrix_buffers=" + std::to_string(facts.created_bone_matrix_buffers) +
                       " uploaded_vertex_bytes=" + std::to_string(facts.uploaded_vertex_bytes) +
                       " uploaded_skin_attribute_bytes=" + std::to_string(facts.uploaded_skin_attribute_bytes) +
                       " uploaded_index_bytes=" + std::to_string(facts.uploaded_index_bytes) +
                       " uploaded_bone_matrix_bytes=" + std::to_string(facts.uploaded_bone_matrix_bytes) +
                       " uploaded_morph_weight_bytes=" + std::to_string(facts.uploaded_morph_weight_bytes) +
                       " skipped=" + answered.skipped;
    return finish(std::move(outcome));
}

bool AppSession::view_gesture_ready(AppOutcome *outcome, const std::string &what) {
    //   相机属于会话，不属于某一份模型：0 份模型的会话里它照样转得动（没有可拾取的东西，那就没有拾取会话）。
    if (session_ == nullptr) {
        outcome->status = "refused";
        outcome->message = what +
                           ": there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                           "without a session there is no camera to move (and no session camera either)";
        last_error_ = outcome->message;
        return false;
    }
    if (!viewport_size_known()) {
        outcome->status = "refused";
        outcome->message =
            what + ": the real widget pixels of the viewport are " + std::to_string(viewport_width_) + "x" +
            std::to_string(viewport_height_) +
            " (size zero) - navigation changes the aspect "
            "of the camera matrix and reassembles; without pixels there is no such step (0x0 is always a named refusal,"
            " and a constant is never substituted)";
        last_error_ = outcome->message;
        return false;
    }
    return true;
}

EditorCamera AppSession::editor_camera_seeded() {
    const EditorCamera &current = session_->editor_camera();
    if (current.active)
        return current;
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    return editor_camera_from(session_->session_camera_only(static_cast<FrameIndex>(frame)).camera);
}

AppOutcome AppSession::apply_view_gesture(AppOutcome *outcome, const EditorCameraStep &step, const std::string &phase,
                                          const std::string &button) {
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
    outcome->view_nav.changed =
        (step.gesture == "zoom") ? step.distance_before != step.distance_after : (step.dx != 0.0f || step.dy != 0.0f);
    const std::string man = step.gesture == "pan"    ? std::string("Shift+middle button")
                            : step.gesture == "zoom" ? std::string("wheel")
                                                     : std::string("middle button");
    outcome->ok = true;
    outcome->status = "ok";
    outcome->message =
        std::string("view navigation (") + step.gesture + ", " + man + "): " +
        (step.gesture == "orbit"
             ? ("yaw " + number_text(step.yaw_before) + " -> " + number_text(step.yaw_after) + ", pitch " +
                number_text(step.pitch_before) + " -> " + number_text(step.pitch_after) + " (" + number_text(step.dx) +
                ", " + number_text(step.dy) + " pixels)")
         : step.gesture == "pan"
             ? ("pivot (" + vec3_text(step.pivot_before) + ") -> (" + vec3_text(step.pivot_after) + ") (" +
                number_text(step.dx) + ", " + number_text(step.dy) +
                " pixels; one pixel = " + number_text(step.world_per_pixel) + " MMD units)")
             : ("distance " + number_text(step.distance_before) + " -> " + number_text(step.distance_after) +
                " (scrolled " + std::to_string(step.steps) + " notches)")) +
        "; who wins = the editor camera (" + (now.active ? std::string("active") : std::string("?!")) +
        ") - the session camera (" + std::string("track / default camera") +
        ") did not move by a single byte,"
        " and the export still uses it; to get back to the session camera: View -> Align Camera to Session";
    if (step.clamped) {
        outcome->message += "; * at the limit * " + step.clamp_text;
    }
    return finish(std::move(*outcome));
}

AppOutcome AppSession::orbit_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("orbit", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "orbit"))
        return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_orbit(&editor, dx, dy);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::pan_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("pan", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "pan"))
        return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_pan(&editor, dx, dy, viewport_height_);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::zoom_view(int steps, const std::string &action) {
    AppOutcome outcome = begin("zoom", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "wheel";
    if (!view_gesture_ready(&outcome, "dolly (zoom)"))
        return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_zoom(&editor, steps);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "wheel");
}

AppOutcome AppSession::align_view(const std::string &action) {
    AppOutcome outcome = begin("align_camera", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = editor_camera_gesture_name(EditorCameraGesture::Align);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (!view_gesture_ready(&outcome, "align camera"))
        return finish(std::move(outcome));
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    const SessionCamera session_view = session_->session_camera_only(static_cast<FrameIndex>(frame));
    EditorCamera editor = editor_camera_from(session_view.camera);
    editor.active = false;
    const float aspect = viewport_aspect();
    const bool was_active = session_->editor_camera().active;
    session_->set_editor_camera(editor);
    outcome.view_nav.changed = was_active;
    outcome.view_nav.handled = true;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        std::string("align camera to session: the viewport camera goes back to the SESSION CAMERA (") +
        session_view.source + "; frame " + std::to_string(frame) +
        ", camera_matrix_sha256=" + session_camera_matrix_sha256(session_view.camera, aspect) +
        ") - before that it was" +
        (was_active ? " the editor camera (switched away by the mouse navigation)" : " already the session camera") +
        "; the numbers of the editor camera (pivot / yaw / pitch / distance) are RE-SEEDED with the values the session camera has right now"
        " (the next navigation continues from where you are looking, it does not jump)";
    return finish(std::move(outcome));
}

AppOutcome AppSession::navigate_view(const ViewNavigationEvent &event, const std::string &action) {
    const ViewGesture gesture = view_navigation_gesture(event.button, event.shift, event.phase);
    const std::string phase = view_pointer_phase_name(event.phase);
    const std::string button = view_pointer_button_name(event.button);
    AppOutcome outcome = begin("view_navigation", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = view_gesture_name(gesture);
    outcome.view_nav.phase = phase;
    outcome.view_nav.button = button;
    //   没接住的输入这里不记账：一次输入一条判词，判词由接住它的那条路给（左键 = 拾取 / 手柄）。
    if (gesture == ViewGesture::Select) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            std::string("view navigation:") + phase + ":" + button +
            " is NOT navigation (as in Blender: the left button = select / operator) - this event goes to"
            " the pick / handle path, and the verdict of it is that path's own (one input, one verdict:"
            " this layer records nothing for a press it did not handle);"
            " not a single number of the camera changed (navigation is: middle button orbit / Shift+middle button pan / wheel zoom)";
        return outcome;
    }
    if (gesture == ViewGesture::None) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            std::string("view navigation:") + phase + ":" + button +
            " is consumed by nobody (there is no context menu today) - the camera did not move and this does not go down the pick path either";
        return outcome;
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
        outcome.message = std::string("view navigation (") + outcome.view_nav.gesture +
                          "): this drag ended"
                          " (release " +
                          button + ") - " +
                          (was ? "the numbers of the camera stay at the moment of the release"
                               : "this button was NEVER pressed: this release is not the end of a drag"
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
                outcome.message =
                    "view navigation (" + phase + ":" + button +
                    ") was refused: it was NEVER PRESSED -"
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
    if (session_ == nullptr || session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message =
            "bone pixel (pixel-of:" + std::to_string(bone) +
            "): this scene holds no model - a bone's world position is a bone's, and without an evaluated skeleton"
            " there is no pixel to project";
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
    outcome.message =
        "bone pixel: bone #" + std::to_string(projection.bone) + " " + quote(projection.bone_name) + " frame " +
        std::to_string(projection.frame) + " world position at frame (" + vec3_text(projection.world) +
        ") projected to pixel (" + number_text(projection.pixel.x) + ", " + number_text(projection.pixel.y) +
        "), viewport " + std::to_string(projection.width) + "x" + std::to_string(projection.height) + " (camera " +
        projection.camera_source + ", matrix_sha256=" + projection.camera_matrix_sha256 +
        "; the only projection implementation is "
        "project_world_to_pixel in session/gizmo.h - the inverse used by picking in session/selection.h is a SECOND INDEPENDENT implementation)";
    return finish(std::move(outcome));
}

AppViewCamera AppSession::view_camera() const {
    AppViewCamera view;
    if (session_ == nullptr)
        return view;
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
    const SessionCamera current = session_->camera_at(frame);
    const SessionCamera only = session_->session_camera_only(frame);
    view.camera_source = current.source;
    view.session_camera_source = only.source;
    if (viewport_size_known()) {
        const float aspect = static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_);
        view.assembly_camera_sha256 = session_camera_matrix_sha256(current.camera, aspect);
        //   拾取相机是拾取会话的那一架：会话在，这一格就在，与场景里有几份模型无关。
        view.picking_camera_sha256 =
            gizmo_.has_session() ? session_camera_matrix_sha256(gizmo_.camera(), aspect) : std::string();
        view.session_camera_sha256 = session_camera_matrix_sha256(only.camera, aspect);
        view.cameras_matched =
            !view.assembly_camera_sha256.empty() && view.assembly_camera_sha256 == view.picking_camera_sha256;
    }
    return view;
}

namespace {

bool *the_panel_cell(AppViewFlags *flags, AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return &flags->viewport;
    case AppPanel::Timeline:
        return &flags->timeline;
    case AppPanel::Panels:
        return &flags->panels;
    case AppPanel::Console:
        return &flags->console;
    }
    return nullptr;
}

} // namespace

const char *app_panel_name(AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return "viewport";
    case AppPanel::Timeline:
        return "timeline";
    case AppPanel::Panels:
        return "panels";
    case AppPanel::Console:
        return "console";
    }
    return "";
}

bool app_panel_from_name(const std::string &name, AppPanel *out) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    for (AppPanel panel : kThePanels) {
        if (name == app_panel_name(panel)) {
            if (out != nullptr)
                *out = panel;
            return true;
        }
    }
    return false;
}

std::string app_panel_names_text(const std::string &separator) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    std::string text;
    for (AppPanel panel : kThePanels) {
        if (!text.empty())
            text += separator;
        text += app_panel_name(panel);
    }
    return text;
}

AppOutcome AppSession::move_camera(EditorCameraGesture gesture, float dx, float dy, int steps,
                                   const std::string &action) {
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        return orbit_view(dx, dy, action);
    case EditorCameraGesture::Pan:
        return pan_view(dx, dy, action);
    case EditorCameraGesture::Zoom:
        return zoom_view(steps, action);
    case EditorCameraGesture::Align:
        break;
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

AppOutcome AppSession::render_display(const cpu_render::DisplayOptions &wanted, bool bones, const std::string &action) {
    AppOutcome outcome = begin("render_display", action);
    display_ = wanted;
    bones_ = bones;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "display: gizmo=" + std::string(display_.gizmo ? "on" : "off") +
                      " grid=" + (display_.grid ? "on" : "off") + " axes=" + (display_.axes ? "on" : "off") +
                      " bones=" + (bones_ ? "on" : "off");
    return finish(std::move(outcome));
}

}
}
