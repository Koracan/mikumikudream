#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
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

using namespace mmdm::session::app_session_detail;

namespace mmdm {
namespace session {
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
    if (timeline_session() == nullptr)
        return false;
    return timeline_session()->continue_the_world_one_beat();
}

bool AppPictureVersion::the_same_version(const AppPictureVersion &other) const {
    return request.frame == other.request.frame && request.overlay == other.request.overlay &&
           request.selected_model == other.request.selected_model &&
           request.selected_bones == other.request.selected_bones && request.main_bone == other.request.main_bone &&
           request.camera_selected == other.request.camera_selected && pose == other.pose &&
           world_steps == other.world_steps && edit == other.edit && camera == other.camera;
}

SessionSceneRequest AppSession::the_picture_request() const {
    SessionSceneRequest request;
    request.frame = timeline_session() != nullptr ? timeline_session()->display_frame() : 0;
    //   叠加层读会话自己那几格：开关是会话的，整组选中与主选中是拾取用的那一份（同一个骨架的号）。
    request.overlay = overlay_;
    request.selected_model = gizmo().selection().model;
    request.selected_bones.assign(gizmo().selected_bones().begin(), gizmo().selected_bones().end());
    request.main_bone = gizmo().selected_bone();
    request.camera_selected = gizmo().selection().camera;
    return request;
}

AppPictureVersion AppSession::the_picture_version(float aspect) const {
    AppPictureVersion version;
    version.request = the_picture_request();
    if (timeline_session() == nullptr)
        return version;
    version.pose = timeline_session()->evaluator().pose_serial();
    version.world_steps = timeline_session()->world_steps();
    version.edit = timeline_session()->edit_version();
    version.camera = timeline_session()->camera_matrix_sha256(static_cast<FrameIndex>(version.request.frame), aspect);
    return version;
}

bool AppSession::the_picture_is_the_one_in_hand(ViewportSite site) const {
    if (!cache().view.ok || !the_picture_version_is_held_)
        return false;
    //   这一问答的是"照此刻这一对像素装出来的那一张，是不是手里这一张"：换了一对像素就不是同一张（相机矩阵按
    //   那一对装），所以它读的是这一次调用带进来的那一对，不是手里那一张自己记着的那一对。
    const float aspect = (site.width > 0 && site.height > 0)
                             ? static_cast<float>(site.width) / static_cast<float>(site.height)
                             : cache().view.scene.aspect;
    return the_picture_version(aspect).the_same_version(picture_version_);
}

void AppSession::hand_the_batch_in(ViewportScene batch) {
    handed_batch_ = std::move(batch);
    has_handed_batch_ = true;
}

const AppViewport &AppSession::assemble_the_scene(ViewportSite site) {
    AppViewport &held = cache().view;
    held = AppViewport();
    held.width = site.width;
    held.height = site.height;
    OperatorDoor::instance().note_the_one_of_this_call_is_taken();
    if (has_handed_batch_) {
        //   外面装配好的那一批已经在会话里了：交出去的就是它（会话是唯一交画面的来源）。这一条排在最前：
        //   会话现在总是有一份（空工程也是工程），重装配会把外面那一批悄悄换成会话自己那一份。
        held.attempted = true;
        held.ok = true;
        held.frame = handed_batch_.frame;
        held.scene = handed_batch_;
        return cache().view;
    }
    if (timeline_session() == nullptr) {
        held.nothing_to_draw = true;
        held.problem =
            "there is no session yet - nothing to draw (first File -> New Project / Import PMX . VMD / Open Project)";
        return cache().view;
    }
    //   0 份模型仍然要出一帧：空场景画的是"什么都没有"，而这一帧是真的（帧号、相机、身份都在），
    //   所以这里不早退成"没有画面"。
    held.attempted = true;
    held.frame = timeline_session()->display_frame();
    if (!site.known()) {
        held.problem = "the real widget pixels of the viewport did not come with this call (now " +
                       std::to_string(site.width) + "x" + std::to_string(site.height) +
                       "): assembly wants a pair of pixels for the frame it builds - the pair rides the ticket"
                       " of the call (the window hands the widget's own pair; a host with no widget of its own"
                       " hands in the canvas it assembles for), and 0x0 is how a caller says it has none.";
        return cache().view;
    }
    SessionSceneRequest request = the_picture_request();
    request.width = site.width;
    request.height = site.height;
    held.scene = assemble_viewport_scene(request, *timeline_session(), &cache().assembly);
    if (!held.scene.ok) {
        held.problem = held.scene.error;
        return cache().view;
    }
    held.ok = true;
    return cache().view;
}

void AppSession::note_the_picture_is_in_hand() {
    //   这一张就要交给控件了：常驻拍下一次问"手里这一张还是不是会话此刻那一张"读的就是它。装配本身
    //   （一条读数为了它的答案装的那一张）还没有人收到，那一张不算在手里。
    if (!cache().view.ok || has_handed_batch_)
        return;
    picture_version_ = the_picture_version(cache().view.scene.aspect);
    the_picture_version_is_held_ = true;
}

const AppViewport &AppSession::assemble_the_view(ViewportSite site) {
    assemble_the_scene(site);
    note_the_picture_is_in_hand();
    return cache().view;
}

const AppViewport &AppSession::the_view_of_this_call(ViewportSite site) {
    if (OperatorDoor::instance().the_one_of_this_call_is_taken())
        return cache().view;
    //   一条读数为了它的答案装的那一张不是控件手里那一张：它不改那一格记账 —— 改了，下一拍的闸就判
    //   "手里已经是这一版"而整拍跳过交接，画面永远停在读数装的这一张之前。
    return assemble_the_scene(site);
}

AppAppearance AppSession::appearance(ViewportSite site) {
    AppAppearance reading;
    if (timeline_session() == nullptr)
        return reading;
    reading.has_session = true;
    //  只答手里那一张：最近一次装配/交接的那一份，一格都不重新装配。为答案现场装一张，会话记着的"手里那一张"
    //  就换成了控件没收到的那一张，下一拍闸判"就是手里这张"，整拍跳过 —— 画面因此晚一拍。
    const AppViewport &assembly = cache().view;
    if (!assembly.ok) {
        reading.problem = "there is no picture in hand yet: call flush first (this reading re-assembles nothing and"
                          " guesses no empty batch)";
        return reading;
    }
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.ok = true;
    //  这一张是照哪一版装的：帧号就是上面那一格，相机摘要与"是不是会话此刻那一版"在这里说清。
    reading.camera_matrix_sha256 = assembly.scene.camera_matrix_sha256;
    reading.is_the_session_version = the_picture_is_the_one_in_hand(site);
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

AppOutcome AppSession::appearance_command(AppAppearance *reading, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("appearance", action);
    const AppAppearance found = appearance(site);
    if (reading != nullptr)
        *reading = found;
    if (!found.has_session) {
        outcome.status = "refused";
        outcome.message = "appearance: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there is no geometry behind the batch of bytes the viewport uploads";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!found.ok) {
        outcome.status = "refused";
        outcome.message = "appearance: " + found.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "appearance: the picture in hand (the one the last assembly this session handed over; this"
                      " reading assembles nothing): frame " +
                      std::to_string(found.frame) + ", " + std::to_string(found.vertices) + " vertices + " +
                      std::to_string(found.indices) + " indices, identity " + found.identity + ", batch_sha256 " +
                      found.batch_sha256 + ", camera_matrix_sha256 " +
                      (found.camera_matrix_sha256.empty() ? std::string("-") : found.camera_matrix_sha256) +
                      (found.is_the_session_version
                           ? "; it is the session's current version (the version this call's pixel pair asks for)"
                           : "; it is NOT the session's current version (the session has moved since this picture was"
                             " assembled: call flush first to take it as it is now)");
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
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                                     const std::string &action) {
    AppOutcome outcome = begin("playback_ticks", action);
    outcome.playback_ticks = ticks;
    outcome.playback_from_frame = from_frame;
    outcome.playback_to_frame = to_frame;
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = "play: there is no session yet (first File -> New Project / Import PMX . VMD) - " +
                          std::to_string(ticks) +
                          " ticks advanced nothing (the widget's own cursor still moves,"
                          " but that is not this session playing)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int live = timeline_session()->display_frame();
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
    if (timeline_session() == nullptr || !playing())
        return nullptr;
    if (timeline_session()->display_frame() >= static_cast<int>(timeline_session()->timeline_end())) {
        note_the_playback(false);
        return nullptr;
    }
    const TimelineFrameSample &sample = timeline_session()->advance();
    if (!timeline_session()->last_error().empty())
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

bool AppSession::view_gesture_ready(AppOutcome *outcome, const std::string &what, ViewportSite site) {
    //   相机属于会话，不属于某一份模型：0 份模型的会话里它照样转得动（没有可拾取的东西，那就没有拾取会话）。
    if (timeline_session() == nullptr) {
        outcome->status = "refused";
        outcome->message = what +
                           ": there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                           "without a session there is no camera to move (and no scene camera either)";
        last_error_ = outcome->message;
        return false;
    }
    if (!site.known()) {
        outcome->status = "refused";
        outcome->message =
            what + ": the real widget pixels this call was given are " + std::to_string(site.width) + "x" +
            std::to_string(site.height) +
            " (size zero) - navigation changes the aspect "
            "of the camera matrix and reassembles; without pixels there is no such step (0x0 is always a named refusal,"
            " and a constant is never substituted)";
        last_error_ = outcome->message;
        return false;
    }
    return true;
}

EditorCamera AppSession::editor_camera_seeded() {
    const EditorCamera &current = timeline_session()->editor_camera();
    if (current.active)
        return current;
    const int frame = timeline_session()->display_frame() >= 0 ? timeline_session()->display_frame()
                                                               : timeline_session()->meta().start_frame;
    return editor_camera_from(timeline_session()->scene_camera_only(static_cast<FrameIndex>(frame)).camera);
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
    outcome->view_nav.handled = true;
    if (!step.ok) {
        outcome->status = "refused";
        outcome->message = step.problem;
        last_error_ = outcome->message;
        return finish(std::move(*outcome));
    }
    const EditorCamera &now = timeline_session()->editor_camera();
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
        "; the free view's camera is the editor camera (" + (now.active ? std::string("active") : std::string("?!")) +
        ") - the scene camera (" + std::string("track / default camera") +
        ") did not move by a single byte,"
        " and the export still uses it";
    return finish(std::move(*outcome));
}

AppOutcome AppSession::orbit_view(float dx, float dy, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("orbit", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "orbit", site))
        return finish(std::move(outcome));
    return apply_the_view_gesture(std::move(outcome), EditorCameraGesture::Orbit, dx, dy, 0, site, "-", "middle");
}

AppOutcome AppSession::pan_view(float dx, float dy, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("pan", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "pan", site))
        return finish(std::move(outcome));
    return apply_the_view_gesture(std::move(outcome), EditorCameraGesture::Pan, dx, dy, 0, site, "-", "middle");
}

AppOutcome AppSession::zoom_view(int steps, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("zoom", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "wheel";
    if (!view_gesture_ready(&outcome, "dolly (zoom)", site))
        return finish(std::move(outcome));
    return apply_the_view_gesture(std::move(outcome), EditorCameraGesture::Zoom, 0.0f, 0.0f, steps, site, "-", "wheel");
}

AppOutcome AppSession::navigate_view(const ViewNavigationEvent &event, ViewportSite site, const std::string &action) {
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
    if (!view_gesture_ready(&outcome, "view navigation (" + phase + ":" + button + ")", site)) {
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
    if (event.phase != ViewPointerPhase::Wheel) {
        if (!nav_drag_.active) {
            nav_drag_.active = true;
            nav_drag_.button = event.button;
        }
        nav_drag_.x = event.x;
        nav_drag_.y = event.y;
    }
    const EditorCameraGesture which = gesture == ViewGesture::Pan    ? EditorCameraGesture::Pan
                                      : gesture == ViewGesture::Zoom ? EditorCameraGesture::Zoom
                                                                     : EditorCameraGesture::Orbit;
    return apply_the_view_gesture(std::move(outcome), which, dx, dy, event.steps, site, phase, button);
}

AppOutcome AppSession::apply_the_view_gesture(AppOutcome outcome, EditorCameraGesture gesture, float dx, float dy,
                                              int steps, ViewportSite site, const std::string &phase,
                                              const std::string &button) {
    if (timeline_session()->the_view_is_attached())
        return hold_the_scene_camera(std::move(outcome), gesture, dx, dy, steps, site);
    EditorCamera editor = editor_camera_seeded();
    EditorCameraStep step;
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        step = editor_camera_orbit(&editor, dx, dy);
        break;
    case EditorCameraGesture::Pan:
        step = editor_camera_pan(&editor, dx, dy, site.height);
        break;
    case EditorCameraGesture::Zoom:
        step = editor_camera_zoom(&editor, steps);
        break;
    }
    timeline_session()->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, phase, button);
}

AppOutcome AppSession::hold_the_scene_camera(AppOutcome outcome, EditorCameraGesture gesture, float dx, float dy,
                                             int steps, ViewportSite site) {
    const int live = timeline_session()->display_frame();
    const FrameIndex frame = static_cast<FrameIndex>(live >= 0 ? live : timeline_session()->meta().start_frame);
    const CameraParameters before = timeline_session()->scene_camera_only(frame).camera;
    CameraParameters next = before;
    float world_per_pixel = 0.0f;
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        next = scene_camera_orbit(before, dx, dy);
        break;
    case EditorCameraGesture::Pan: {
        const SceneCameraPan panned = scene_camera_pan(before, dx, dy, site.height);
        next = panned.camera;
        world_per_pixel = panned.world_per_pixel;
        break;
    }
    case EditorCameraGesture::Zoom:
        next = scene_camera_zoom(before, steps);
        break;
    }
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = editor_camera_gesture_name(gesture);
    outcome.view_nav.dx = dx;
    outcome.view_nav.dy = dy;
    outcome.view_nav.steps = steps;
    outcome.view_nav.handled = true;
    GestureOverride candidate = timeline_session()->gesture_override();
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = next;
    candidate.put_camera(entry);
    timeline_session()->set_gesture_override(candidate);
    outcome.view_nav.changed =
        gesture == EditorCameraGesture::Zoom ? before.distance != next.distance : (dx != 0.0f || dy != 0.0f);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        std::string("view navigation (") + editor_camera_gesture_name(gesture) +
        ", the view is attached to the scene camera): " +
        (gesture == EditorCameraGesture::Orbit
             ? ("angle (" + vec3_text(before.angle) + ") -> (" + vec3_text(next.angle) + ") (" + number_text(dx) +
                ", " + number_text(dy) + " pixels; the eye turns about the camera's own look-at)")
         : gesture == EditorCameraGesture::Pan
             ? ("look-at (" + vec3_text(before.look_at) + ") -> (" + vec3_text(next.look_at) + ") (" + number_text(dx) +
                ", " + number_text(dy) + " pixels; one pixel = " + number_text(world_per_pixel) + " MMD units)")
             : ("distance " + number_text(before.distance) + " -> " + number_text(next.distance) + " (scrolled " +
                std::to_string(steps) + " notches)")) +
        "; it is held as the gesture override on the scene camera (no key, no undo entry, nothing in the project"
        " file); Return lands this frame's framing as one camera key";
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_bone_pixel(int bone, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("pixel_of", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = "-";
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message =
            "bone pixel (pixel-of:" + std::to_string(bone) +
            "): this scene holds no model - a bone's world position is a bone's, and without an evaluated skeleton"
            " there is no pixel to project";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoSession::BonePixelProjection projection = gizmo().project_bone_pixel(bone, site);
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

AppCameraFraming AppSession::camera_framing() const {
    AppCameraFraming out;
    if (timeline_session() == nullptr)
        return out;
    out.has_session = true;
    out.selected = gizmo().selection().camera;
    const int displayed = timeline_session()->display_frame();
    out.frame = displayed >= 0 ? displayed : timeline_session()->meta().start_frame;
    const SceneCamera scene = timeline_session()->scene_camera_only(static_cast<FrameIndex>(out.frame));
    out.source = scene.source;
    out.look_at = scene.camera.look_at;
    out.angle = scene.camera.angle;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
}

AppCameraGizmo AppSession::camera_gizmo(ViewportSite site) const {
    AppCameraGizmo out;
    if (timeline_session() == nullptr) {
        out.problem = "there is no session yet - there is no scene camera and no pixel to put its gizmo on";
        return out;
    }
    out.has_session = true;
    out.selected = gizmo().selection().camera;
    const int displayed = timeline_session()->display_frame();
    out.frame = displayed >= 0 ? displayed : timeline_session()->meta().start_frame;
    const FrameIndex frame = static_cast<FrameIndex>(out.frame);
    const SceneCamera scene = timeline_session()->scene_camera_only(frame);
    out.camera_source = scene.source;
    out.eye = scene.camera.eye;
    out.look_at = scene.camera.look_at;
    out.width = site.width;
    out.height = site.height;
    out.radius = kOuterRadiusLogicalPixels;
    if (!site.known()) {
        out.problem = "the real widget pixels of the viewport did not come with this call (now " +
                      std::to_string(site.width) + "x" + std::to_string(site.height) +
                      "): the gaze dot is a pixel and a radius, so it wants a pair of pixels";
        return out;
    }
    out.drawn = camera_gizmo_of(scene.camera, site.aspect(), out.selected).drawn &&
                the_camera_gizmo_is_drawn(timeline_session()->editor_camera(),
                                          timeline_session()->the_view_is_attached(), overlay_);
    std::string error;
    if (!camera_gaze_pixel(timeline_session()->camera_at(frame).camera, scene.camera.look_at, site.width, site.height,
                           &out.pixel, &error)) {
        out.problem = "[FAIL] camera gizmo: " + error;
        return out;
    }
    out.ok = true;
    return out;
}

AppViewCamera AppSession::view_camera(ViewportSite site) const {
    AppViewCamera view;
    if (timeline_session() == nullptr)
        return view;
    view.has_session = true;
    view.width = site.width;
    view.height = site.height;
    view.frame = timeline_session()->display_frame();
    const EditorCamera &editor = timeline_session()->editor_camera();
    view.editor_camera = editor.active;
    view.view_attached = timeline_session()->the_view_is_attached();
    view.pivot = editor.pivot;
    view.yaw = editor.yaw;
    view.pitch = editor.pitch;
    view.distance = editor.distance;
    const FrameIndex frame =
        static_cast<FrameIndex>(view.frame >= 0 ? view.frame : timeline_session()->meta().start_frame);
    const SceneCamera current = timeline_session()->camera_at(frame);
    const SceneCamera only = timeline_session()->scene_camera_only(frame);
    view.camera_source = current.source;
    view.scene_camera_source = only.source;
    if (site.known()) {
        const float aspect = site.aspect();
        view.assembly_camera_sha256 = scene_camera_matrix_sha256(current.camera, aspect);
        //   拾取相机是拾取会话的那一架：会话在，这一格就在，与场景里有几份模型无关。
        view.picking_camera_sha256 =
            gizmo().has_session() ? scene_camera_matrix_sha256(gizmo().camera(), aspect) : std::string();
        view.scene_camera_sha256 = scene_camera_matrix_sha256(only.camera, aspect);
        view.cameras_matched =
            !view.assembly_camera_sha256.empty() && view.assembly_camera_sha256 == view.picking_camera_sha256;
    }
    return view;
}

const bool *the_panel_cell(const AppViewFlags *flags, AppPanel panel) {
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

bool *the_panel_cell(AppViewFlags *flags, AppPanel panel) {
    return const_cast<bool *>(the_panel_cell(static_cast<const AppViewFlags *>(flags), panel));
}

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

AppOutcome AppSession::move_view(EditorCameraGesture gesture, float dx, float dy, int steps, ViewportSite site,
                                 const std::string &action) {
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        return orbit_view(dx, dy, site, action);
    case EditorCameraGesture::Pan:
        return pan_view(dx, dy, site, action);
    case EditorCameraGesture::Zoom:
        return zoom_view(steps, site, action);
    }
    return orbit_view(dx, dy, site, action);
}

bool AppSession::view_attached() const {
    return timeline_session() != nullptr && timeline_session()->the_view_is_attached();
}

AppOutcome AppSession::attach_view(bool wanted, bool named, const std::string &action) {
    AppOutcome outcome = begin("attach_view", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "attach view: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) -"
            " there is no scene camera to look through and no editor camera to hand the framing back to";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const bool was = timeline_session()->the_view_is_attached();
    const bool now = named ? wanted : !was;
    if (!timeline_session()->attach_the_view(now)) {
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("attach view: the view is ") + (now ? "already attached" : "already detached") +
                          " - nothing changed (attached=" + (now ? "true" : "false") + ")";
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = "attach";
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    outcome.view_nav.handled = true;
    outcome.view_nav.changed = true;
    const int live = timeline_session()->display_frame();
    const FrameIndex frame = static_cast<FrameIndex>(live >= 0 ? live : timeline_session()->meta().start_frame);
    const SceneCamera scene = timeline_session()->scene_camera_only(frame);
    outcome.message =
        std::string("attach view: attached=") + (now ? "true" : "false") + " - the view now looks through " +
        (now ? ("the scene camera's own framing at frame " + std::to_string(frame) + " (source " + scene.source + ")")
             : "the editor camera, seated on the scene camera's framing at frame " + std::to_string(frame) +
                   " (source " + scene.source + ") so the picture does not jump") +
        "; the mouse gestures write " +
        (now ? "the scene camera (they hold a candidate, Return lands one camera key)"
             : "the editor camera again (immediate, no key)") +
        ". Attaching itself wrote nothing: not one entry of the undo stack, not one byte of the project file";
    return finish(std::move(outcome));
}

std::string the_view_flags_text(const AppViewFlags &views) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    std::string text;
    for (AppPanel panel : kThePanels) {
        const bool *cell = the_panel_cell(&views, panel);
        if (cell == nullptr)
            continue;
        if (!text.empty())
            text += " ";
        text += std::string(app_panel_name(panel)) + "=" + (*cell ? "on" : "off");
    }
    return text;
}

AppOutcome AppSession::switch_panel(AppPanel panel, bool on, const std::string &action) {
    const std::string which = app_panel_name(panel);
    AppOutcome outcome = begin("switch_panel", action);
    bool *flag = the_panel_cell(&views_, panel);
    if (flag == nullptr) {
        outcome.status = "refused";
        outcome.message = "view " + quote(which) + " has no cell in this session (that is a defect, not a typo)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    *flag = on;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "view " + quote(which) + " -> " + (on ? "on" : "off") + " (the panel is " +
                      (on ? "shown" : "hidden") + "); the four panel cells are " + the_view_flags_text(views_);
    return finish(std::move(outcome));
}

AppOutcome AppSession::render_display(const cpu_render::DisplayOptions &wanted, bool overlay,
                                      const std::string &action) {
    AppOutcome outcome = begin("render_display", action);
    display_ = wanted;
    overlay_ = overlay;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "display: gizmo=" + std::string(display_.gizmo ? "on" : "off") +
                      " grid=" + (display_.grid ? "on" : "off") + " axes=" + (display_.axes ? "on" : "off") +
                      " overlay=" + (overlay_ ? "on" : "off");
    return finish(std::move(outcome));
}

}
}
