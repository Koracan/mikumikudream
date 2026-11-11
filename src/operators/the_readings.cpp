#include "operators/the_readings.h"

#include "core/env.h"
#include "core/stop_request.h"
#include "session/bone_overlay.h"
#include "session/gizmo.h"
#include "session/readings.h"
#include "session/scene_camera.h"
#include "session/selection.h"
#include "session/timeline.h"
#include "session/viewport_scene.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <system_error>
#include <thread>
#include <vector>

namespace mmdm {
namespace session {
namespace {

std::string the_export_hold_dir() {
    const char *const hold = mmdm::environment("MMDM_EXPORT_HOLD");
    return (hold == nullptr || *hold == '\0') ? std::string() : std::string(hold);
}

//  A held reading simulates an outside world keeping the flight where it is: the reader that first
//  sees a frame parks until the go file appears, the export is cancelled, or a kill asks the running call to stop.
template <typename CancelRequested>
void hold_here_until_the_criterion_says_go(const std::string &dir, bool *held,
                                           const CancelRequested &cancel_requested) {
    if (dir.empty() || *held)
        return;
    *held = true;
    const std::filesystem::path root = std::filesystem::u8path(dir);
    std::error_code error;
    std::filesystem::create_directories(root, error);
    const std::string go_path = (root / "go").u8string();
    {
        std::ofstream marker(root / "held", std::ios::binary | std::ios::trunc);
    }
    std::fprintf(stderr,
                 "[WARN] $MMDM_EXPORT_HOLD=%s is set: the first progress reading of an export parks its reader"
                 " until %s appears (a simulation of an outside world holding the flight where it is,"
                 " not a normal path; it changes no answer, no product byte and no exit code).\n",
                 dir.c_str(), go_path.c_str());
    std::fflush(stderr);
    for (;;) {
        if (std::filesystem::exists(root / "go", error))
            return;
        if (cancel_requested())
            return;
        //  一次 kill 的请停旗子：等一个可判事件的那一处收场，与解释器那条中断同一件事的另一半。
        if (mmdm::the_running_call_was_asked_to_stop())
            return;
        std::this_thread::yield();
    }
}

AppCameraFraming the_camera_framing(const AppSession &session) {
    AppCameraFraming out;
    out.selected = session.gizmo().selection().on_the_scene_camera;
    const int displayed = session.timeline_session().display_frame();
    out.frame = displayed >= 0 ? displayed : session.timeline_session().meta().start_frame;
    const SceneCamera scene = session.timeline_session().scene_camera_only(static_cast<FrameIndex>(out.frame));
    out.source = scene.source;
    out.look_at = scene.camera.look_at;
    out.angle = scene.camera.angle;
    out.distance = scene.camera.distance;
    out.fov_degrees = scene.camera.fov_degrees;
    out.perspective = scene.camera.perspective;
    return out;
}

AppViewCamera the_view_camera(const AppSession &session, const GizmoGesture &gesture, ViewportSite site) {
    AppViewCamera view;
    view.width = site.width;
    view.height = site.height;
    view.frame = session.timeline_session().display_frame();
    const EditorCamera &editor = session.timeline_session().editor_camera();
    view.editor_camera = editor.active;
    view.view_attached = session.timeline_session().the_view_is_attached();
    view.pivot = editor.pivot;
    view.yaw = editor.yaw;
    view.pitch = editor.pitch;
    view.distance = editor.distance;
    const FrameIndex frame =
        static_cast<FrameIndex>(view.frame >= 0 ? view.frame : session.timeline_session().meta().start_frame);
    const SceneCamera current = session.timeline_session().camera_at(frame);
    const SceneCamera only = session.timeline_session().scene_camera_only(frame);
    view.camera_source = current.source;
    view.scene_camera_source = only.source;
    if (site.known()) {
        const float aspect = site.aspect();
        view.assembly_camera_sha256 = scene_camera_matrix_sha256(current.camera, aspect);
        //   拾取相机是拾取会话的那一架：会话在，这一格就在，与场景里有几份模型无关。
        view.picking_camera_sha256 = scene_camera_matrix_sha256(session.gizmo().camera(gesture), aspect);
        view.scene_camera_sha256 = scene_camera_matrix_sha256(only.camera, aspect);
        view.cameras_matched =
            !view.assembly_camera_sha256.empty() && view.assembly_camera_sha256 == view.picking_camera_sha256;
    }
    return view;
}

//  面板那七格的开合读的是这一门手势成不成立：与按 g / r 那条手势、与面板落笔那条拒绝是同一个判定。
void name_the_cells_this_bone_can_hold(const AppSession &session, int bone, AppPose *pose) {
    const std::size_t model = the_current_model(session.timeline_session()).index;
    if (bone < 0 || model >= session.timeline_session().models())
        return;
    const ModelAsset *asset = session.timeline_session().asset_of(model);
    if (asset == nullptr)
        return;
    const DeformSkeleton &skeleton = asset->skeleton;
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return;
    const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
    pose->can_translate = the_gesture_applies_to(one, false);
    pose->can_rotate = the_gesture_applies_to(one, true);
}

AppPose the_pose(AppSession &session, GizmoGesture &gesture) {
    AppPose pose;
    //   差的可以是模型，不是会话：0 份模型的会话照样走到这里。
    if (session.timeline_session().models() == 0) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const int bone = session.gizmo().selected_bone();
    if (bone < 0) {
        pose.problem =
            "no bone selected (click a bone in the viewport, or a bone row in the structure view; the model row is the MODEL)";
        return pose;
    }
    const int frame = session.timeline_session().display_frame();
    std::string error;
    const GizmoPoseFields fields = session.gizmo().pose_fields(gesture, bone, frame, &error);
    pose.frame = frame;
    pose.bone = bone;
    name_the_cells_this_bone_can_hold(session, bone, &pose);
    if (!fields.ok) {
        pose.problem = fields.problem.empty() ? error : fields.problem;
        return pose;
    }
    pose.ok = true;
    pose.bone_name = fields.bone_name;
    pose.tx = fields.tx;
    pose.ty = fields.ty;
    pose.tz = fields.tz;
    pose.rx = fields.rx;
    pose.ry = fields.ry;
    pose.rz = fields.rz;
    pose.rw = fields.rw;
    return pose;
}

AppPose the_pose_if_computed(AppSession &session, GizmoGesture &gesture) {
    //   控件那一侧刷新时走这条：这一帧没算过就报"还没算"，绝不用一次求值把世界推过去。
    AppPose pose;
    //   差的可以是模型，不是会话：0 份模型的会话照样走到这里。
    if (session.timeline_session().models() == 0) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const int bone = session.gizmo().selected_bone();
    if (bone < 0) {
        pose.problem =
            "no bone selected (click a bone in the viewport, or a bone row in the structure view; the model row is the MODEL)";
        return pose;
    }
    const int frame = session.timeline_session().display_frame();
    pose.frame = frame;
    pose.bone = bone;
    name_the_cells_this_bone_can_hold(session, bone, &pose);
    if (session.gizmo().evaluated_frame(gesture) != frame) {
        pose.problem = "this frame has not been computed yet (the picture is assembled for it later; the fields"
                       " show the last computed frame until then)";
        return pose;
    }
    std::string error;
    const GizmoPoseFields fields = session.gizmo().pose_fields(gesture, bone, frame, &error);
    if (!fields.ok) {
        pose.problem = fields.problem.empty() ? error : fields.problem;
        return pose;
    }
    pose.ok = true;
    pose.bone_name = fields.bone_name;
    pose.tx = fields.tx;
    pose.ty = fields.ty;
    pose.tz = fields.tz;
    pose.rx = fields.rx;
    pose.ry = fields.ry;
    pose.rz = fields.rz;
    pose.rw = fields.rw;
    return pose;
}

AppMorphWeight the_morph_weight(AppSession &session, const GizmoGesture &gesture, const std::vector<int> &selected) {
    AppMorphWeight out;
    if (session.timeline_session().models() == 0) {
        out.problem = "this scene holds no model - a morph weight is one model's morph at this frame, so there is"
                      " no weight to read here (import a PMX, or open a project that carries one)";
        return out;
    }
    if (selected.empty()) {
        out.problem = "no morph selected (click a morph row in the structure view)";
        return out;
    }
    out.selected = true;
    out.index = selected.back();
    const std::size_t model = the_current_model(session.timeline_session()).index;
    out.morph = session.timeline_session().asset_of(model)->morphs[static_cast<std::size_t>(out.index)].name;
    out.frame = session.timeline_session().display_frame();
    if (session.gizmo().evaluated_frame(gesture) != out.frame) {
        out.problem = "this frame has not been computed yet (the weight this panel shows is the number the picture"
                      " reads, so it comes from the evaluation of that frame)";
        return out;
    }
    const std::vector<ModelEvaluation> &poses = session.timeline_session().evaluator().results();
    if (model >= poses.size() || static_cast<std::size_t>(out.index) >= poses[model].morph_weights.size()) {
        out.problem = "the evaluated pose of frame " + std::to_string(out.frame) + " carries no weight for morph #" +
                      std::to_string(out.index);
        return out;
    }
    out.ok = true;
    out.weight = poses[model].morph_weights[static_cast<std::size_t>(out.index)];
    return out;
}

} // namespace

AppExportProgressReport the_export_progress(const AppSession &session) {
    const AppExportProgressReport report = session.export_progress_snapshot();
    if (!report.started)
        return report;
    std::shared_ptr<AppExportMailbox> mailbox;
    {
        std::lock_guard<std::mutex> lock(session.export_mutex_);
        mailbox = session.export_last_;
    }
    if (!mailbox)
        return report;
    hold_here_until_the_criterion_says_go(the_export_hold_dir(), &session.export_hold_taken_,
                                          [&mailbox]() { return mailbox->cancel.load(); });
    return report;
}

AppAppearance the_appearance(const AppSession &session, ViewportSite site) {
    AppAppearance reading;
    //  只答手里那一张：最近一次装配落进那一格的那一份，一格都不重新装配。
    const AppViewport &assembly = session.the_picture_in_hand();
    //   装配试过没有、它按哪一对像素装的、站哪一帧：这几格是装配自己记下的，答"手里这一张是哪一张"时
    //   它们比"有没有一张"先到 —— 装配失败的那一拍也要说清它试过。
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.width = assembly.width;
    reading.height = assembly.height;
    reading.aspect = assembly.scene.aspect;
    if (!assembly.ok) {
        reading.problem = assembly.problem.empty()
                              ? std::string("there is no picture in hand yet: call beat_viewport first (this"
                                            " reading re-assembles nothing and guesses no empty batch)")
                              : assembly.problem;
        return reading;
    }
    reading.ok = true;
    //  这一张是照哪一版装的：帧号就是上面那一格，相机摘要与"是不是会话此刻那一版"在这里说清。
    reading.camera_matrix_sha256 = assembly.scene.camera_matrix_sha256;
    reading.is_the_session_version = session.the_picture_is_the_session_version(site);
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

AppEvidence the_evidence(const AppSession &session, std::size_t model) {
    AppEvidence evidence;
    const TimelineSession &live = session.timeline_session();
    const EditData &edit = live.edit();
    if (model >= edit.models()) {
        evidence.problem = "this scene holds " + std::to_string(edit.models()) +
                           " model instance(s) and this reading names none of them";
        return evidence;
    }
    const ModelAsset *asset = live.asset_of(model);
    evidence.model = model;
    evidence.model_identity = live.model_identity_cell(model);
    evidence.bones = asset->skeleton.bones.size();
    const EditProductEvidence product = live.product_evidence_now(model);
    evidence.product_ok = product.ok;
    evidence.product_bytes = product.bytes;
    evidence.product_sha256 = product.sha256;
    evidence.bone_keys = product.bone_keys;
    evidence.morph_keys = product.morph_keys;
    evidence.camera_keys = product.camera_keys;
    evidence.problem = product.problem;
    return evidence;
}

AppCameraGizmo the_camera_gizmo(const AppSession &session, const GizmoGesture &gesture, ViewportSite site) {
    AppCameraGizmo out;
    out.selected = session.gizmo().selection().on_the_scene_camera;
    const int displayed = session.timeline_session().display_frame();
    out.frame = displayed >= 0 ? displayed : session.timeline_session().meta().start_frame;
    const FrameIndex frame = static_cast<FrameIndex>(out.frame);
    const SceneCamera scene = session.timeline_session().scene_camera_only(frame);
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
                the_camera_gizmo_is_drawn(session.timeline_session().editor_camera(),
                                          session.timeline_session().the_view_is_attached(),
                                          session.timeline_session().view().overlay());
    std::string error;
    if (!camera_gaze_pixel(session.timeline_session().camera_at(frame).camera, scene.camera.look_at, site.width,
                           site.height, &out.pixel, &error)) {
        out.problem = "[FAIL] camera gizmo: " + error;
        return out;
    }
    out.ok = true;
    return out;
}

AppGizmoReading the_handles(AppSession &session, GizmoGesture &gesture, ViewportSite site) {
    AppGizmoReading reading;
    reading.handles = session.gizmo().drawn_handles(gesture, site);
    reading.view = the_view_camera(session, gesture, site);
    reading.camera = the_camera_gizmo(session, gesture, site);
    reading.edit_digest = session.gizmo().timeline().edit_digest_now();
    reading.dragging = session.gizmo().dragging(gesture);
    return reading;
}

AppProperties the_properties(AppSession &session, GizmoGesture &gesture) {
    AppProperties reading;
    reading.pose = the_pose(session, gesture);
    reading.computed = the_pose_if_computed(session, gesture);
    reading.morph = the_morph_weight(session, gesture, session.selected_morph_indices());
    reading.camera = the_camera_framing(session);
    return reading;
}

}
}
