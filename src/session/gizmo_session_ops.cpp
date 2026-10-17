#include "session/gizmo_session.h"

#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"     // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"     // log_line（日志前缀的唯一实现）

#include <cmath>
#include <cstdlib>
#include <cstring>


#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace gui {

using namespace mmdm::gui::gizmo_session_detail;

GizmoOpResult GizmoSession::press(float px, float py) {
    GizmoOpResult result = prepare_result(drag_armed_ ? "press" : "pick", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }

    result.ray = ray;
    const Scene &scene = timeline().scene();
    const ModelEvaluation &eval = timeline().evaluator().results().front();
    const CameraParameters camera = camera_view().camera;
    const PickResult pick =
        pick_bone(scene, eval, camera, request_.width, request_.height, px, py, request_.radius);
    result.candidates = pick.pickable_count;
    result.hits = pick.hit_count;
    result.pick_detail = pick.candidates;
    result.picked = pick.decision.hit;
    result.bone = pick.decision.bone;
    result.bone_name = pick.decision.name;
    result.source = pick.decision.source;
    result.t = pick.decision.t;
    if (!pick.error.empty()) {   // 含注入命中的不变量失败（violation）
        result.error = pick.error;
        return result;
    }
    selection_.model = 0;
    selection_.bones.clear();
    if (pick.decision.hit) selection_.bones.push_back(pick.decision.bone);
    result.ok = true;
    if (!drag_armed_) return result;   // 只是拾取，不进入拖拽

    if (selection_.bones.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: pixel (" + float_text(px) + ", " + float_text(py) +
                       ") has no pickable bone (" + std::to_string(pick.pickable_count) + " candidates, " +
                       std::to_string(pick.hit_count) + " hits): a drag must pick the skeleton bone first.";
        return result;
    }

    if (!begin_drag(drag_spec_, ray, &result)) return result;
    result.ok = true;
    return result;
}

bool GizmoSession::begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr) return false;
    if (selection_.bones.empty()) {
        result->error = "[FAIL] gizmo: no bone is selected at begin_drag (the state machine is out of step)";
        return false;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result->error = "[FAIL] gizmo: the session has no model instance";
        return false;
    }
    //   手柄的枢轴与轴系取的是**物理写回之前**那一遍（edit_pose_pass）：键空间那一层的世界姿态，
    //   与"画的那一份"（results()，物理写回之后）是两回事 —— 实时与导出在那上面本来就不同。
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    if (edit_poses.empty()) {
        result->error = "[FAIL] gizmo: the evaluator has no result yet (this frame has not been evaluated)";
        return false;
    }
    const std::vector<ModelEvaluation> &eval = edit_poses;
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BonePose &pose = eval[0].bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];
    drag_spec_ = spec;              // release() 从这里取"这一次拖拽覆盖了哪个分量"（平移 / 旋转）
    //（正是 センター 的静置 y）—— "我往右拖，模型同时往上飘"，而"看见什么就得到什么"是这个闭环的**唯一理由**。
    drag_start_ = GizmoTransform{key_space_translation(pose), key_space_rotation(pose)};
    transform_ = drag_start_;

    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = spec.handle;
    drag_request_.space = spec.space;
    drag_request_.constraint = spec.constraint;
    drag_request_.snap = spec.snap;
    drag_request_.pivot = world_translation(pose.world);
    drag_request_.start = drag_start_;
    drag_request_.start_ray = ray;
    drag_request_.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    if (spec.space == GizmoSpace::Local) {
        if (selected_bone.parent >= 0 && static_cast<std::size_t>(selected_bone.parent) < eval[0].bones.size()) {
            drag_request_.basis = quat_normalize(
                quat_from_mat4(eval[0].bones[static_cast<std::size_t>(selected_bone.parent)].world));
        }
    }
    //   缝的名字在这里写**一次**：同一句文本进两处 —— 转录（人读的那一行）与答案（deviation 句里
    //   "this run was told to open: ..."）。分成两份就会漂：一处改了名字，另一处还在说旧名字，而判据
    //   读的是答案。
    std::string injected_seams;
    if (const char *flip = std::getenv("MMDM_GIZMO_FLIP_AXIS")) {
        drag_request_.flip_axis = flip;
        const std::string seam = "$MMDM_GIZMO_FLIP_AXIS=" + std::string(flip);
        injected_seams += seam;
        note("[WARN] gizmo: " + seam +
             " is injected: the axis of that handle is negated (counter-proof: a swapped axis must go red). This is a TEST INJECTION, not a normal path.");
    }
    bool ignore = false;
    env_bool("MMDM_GIZMO_IGNORE_CONSTRAINT", &ignore);
    drag_request_.ignore_constraint = ignore;
    if (ignore) {
        const std::string seam = "$MMDM_GIZMO_IGNORE_CONSTRAINT=1";
        if (!injected_seams.empty()) injected_seams += " and ";
        injected_seams += seam;
        note("[WARN] gizmo: " + seam + " is injected: the constraint mode is ignored (always Axis)"
        " (counter-proof: ignoring the constraint mode must go red). This is a TEST INJECTION, not a normal path.");
    }
    drag_request_.injected_seams = injected_seams;

    dragging_ = true;
    drag_violated_ = false;
    result->pivot = drag_request_.pivot;
    result->basis = drag_request_.basis;
    result->view_forward = drag_request_.view_forward;
    result->start_transform = drag_start_;
    result->snap = drag_request_.snap;
    result->transform = transform_;
    result->transform_sha256 = gizmo_transform_sha256(transform_);
    result->axis_name = gizmo_handle_name(drag_request_.handle);
    note("[INFO] gizmo: drag start bone #" + std::to_string(selected) + " '" + result->bone_name +
         "' handle=" + gizmo_handle_name(drag_request_.handle) + " space=" +
         gizmo_space_name(drag_request_.space) + " constraint=" +
         gizmo_constraint_name(drag_request_.constraint) + " pivot=(" + vec3_values_to_text(drag_request_.pivot) +
         ") initial transform translate=(" + vec3_values_to_text(drag_start_.translate) + ") rotate=(" +
         float_text(drag_start_.rotate.x) + ", " + float_text(drag_start_.rotate.y) + ", " +
         float_text(drag_start_.rotate.z) + ", " + float_text(drag_start_.rotate.w) + ")");
    return true;
}

GizmoHandleHit GizmoSession::hit_test(float px, float py, GizmoHandleMode mode, std::string *error) {
    GizmoHitRequest request;
    if (request_.width <= 0 || request_.height <= 0) {
        GizmoHandleHit failed;
        failed.attempted = true;
        failed.px = px;
        failed.py = py;
        failed.error = "[FAIL] gizmo: the pixels used for handle hitting are " + std::to_string(request_.width) + "x" +
                       std::to_string(request_.height) + " (both width and height must be > 0) - without pixels there is no screen geometry;"
                       " the only source on the window path is the viewport widget's own width()/height().";
        if (error != nullptr) *error = failed.error;
        return failed;
    }
    const CameraViewProjection matrices = camera_view_projection(camera_view().camera, viewport_aspect());
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = request_.width;
    request.height = request_.height;
    request.mode = mode;
    const auto fail = [error](GizmoHandleHit hit) {
        hit.ok = false;
        if (error != nullptr) *error = hit.error;
        return hit;
    };
    if (selection_.bones.empty()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of that bone,"
                    " pick/select a bone first and only then grab a handle (without a bone there is no which-one-was-clicked)";
        return fail(hit);
    }
    //   手柄落点与局部空间的基读的是**物理写回之前**那一遍（edit_pose_pass）：与起拖那一处**同一份**
    //   姿态 —— 两处各读各的（一处读画的那一份、一处读编辑那一份）不会让任何判据变红，只会让抓取的
    //   手柄落在另一个地方。命中测试本身用的就是这一份枢轴与基。
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    if (edit_poses.empty()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: the evaluator has no result yet (this frame has not been evaluated)";
        return fail(hit);
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: the session has no model instance";
        return fail(hit);
    }
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (static_cast<std::size_t>(selected) >= edit_poses[0].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return fail(hit);
    }
    request.pivot = world_translation(edit_poses[0].bones[static_cast<std::size_t>(selected)].world);
    if (grab_spec_.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < edit_poses[0].bones.size()) {
            request.basis = quat_normalize(
                quat_from_mat4(edit_poses[0].bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    std::string injection_warning;
    if (gizmo_hit_injection_active(&injection_warning)) note(injection_warning);
    const GizmoHandleHit hit = gizmo_hit_handle(request, px, py);
    if (!hit.ok) return fail(hit);
    note("[INFO] gizmo hit: mode=" + std::string(gizmo_handle_mode_name(mode)) + " pixels (" + float_text(px) + ", " +
         float_text(py) + ") bone #" + std::to_string(selected) + " '" + skeleton.bones[static_cast<std::size_t>(selected)].name +
         "' pivot=" + vec3_values_to_text(request.pivot) + " -> " +
         (hit.hit ? ("grabbed " + hit.handle_name + " (distance " + float_text(hit.distance) + " pixels, tolerance " +
                     float_text(hit.tolerance_pixels) + ")")
                  : ("grabbed NO handle at all (the nearest " +
                     (hit.winner_index >= 0 ? (hit.candidates[static_cast<std::size_t>(hit.winner_index)].name +
                                               " is at distance " + float_text(hit.distance) + " pixels > tolerance " +
                                               float_text(hit.tolerance_pixels) + " pixels")
                                            : std::string("- there was no candidate")) + ")")) +
         "; candidates " + std::to_string(hit.candidates.size()) + " bones (" +
         std::to_string(hit.degenerate_count) + " degenerate retirements)");
    if (!hit.violation.empty()) note(hit.violation);
    return hit;
}

GizmoOpResult GizmoSession::press_grab(float px, float py) {
    GizmoOpResult result = prepare_result("press", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    result.ray = ray;
    if (!selection_.bones.empty()) {
        const GizmoHandleHit hit = hit_test(px, py, grab_mode_, &error);
        result.handle_hit = hit;
        if (!hit.ok || !hit.error.empty()) {   // 例：注入命中的不变量失败 —— 当场点名，不装作没发生
            result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
            return result;
        }
        if (hit.hit) {
            GizmoDragSpec spec = grab_spec_;
            spec.handle = hit.handle;   // 手柄由**屏幕空间命中**决定 （不是 UI/脚本点名）
            const int selected = selection_.bones.front();
            result.bone = selected;
            result.bone_name = timeline().scene().models[0].skeleton.bones[static_cast<std::size_t>(selected)].name;
            if (!begin_drag(spec, ray, &result)) return result;
            result.ok = true;
            return result;
        }
    }
    disarm_drag();
    GizmoOpResult picked = press(px, py);
    picked.kind = "press";
    picked.handle_hit = result.handle_hit;   // 可能没跑过命中（还没有选中的骨）—— attempted 会如实说
    return picked;
}

GizmoOpResult GizmoSession::move(float px, float py) {
    GizmoOpResult result = prepare_result("move", -1);
    result.px2 = px;
    result.py2 = py;
    if (!dragging_) {
        result.error = "[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move (the state machine of GizmoSession)";
        return result;
    }
    Ray ray;
    std::string error;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    const GizmoDragOutcome outcome = gizmo_drag(drag_request_, ray);
    if (!outcome.ok) {
        result.error = outcome.error;
        return result;
    }
    transform_ = outcome.transform;
    result.ok = true;
    move_amount_ = outcome.amount;
    move_snapped_ = outcome.snapped;
    move_axis_name_ = outcome.axis_name;
    move_axis_vector_ = outcome.axis;
    result.axis_vector = outcome.axis;
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.constraint = gizmo_constraint_name(outcome.used_constraint);
    if (!outcome.violation.empty()) {
        drag_violated_ = true;
        result.ok = false;
        result.error = outcome.violation;
        return result;
    }
    note("[INFO] gizmo: drag update pixel(" + float_text(px) + ", " + float_text(py) + ") axis=" +
         outcome.axis_name + " amount=" + float_text(outcome.amount) +
         (outcome.snapped ? " (snapped)" : "") + " -> transform_sha256=" + result.transform_sha256);
    return result;
}

GizmoOpResult GizmoSession::release() {
    EditGesture gesture(timeline().undo_stack(), "drag-release");
    GizmoOpResult result = prepare_result("release", -1);
    if (!dragging_) {
        result.error = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    dragging_ = false;
    if (selection_.bones.empty()) {
        result.error = "[FAIL] gizmo: no bone is selected at release (the state machine is out of step)";
        return result;
    }
    const int selected = selection_.bones.front();
    const Scene &scene = timeline().scene();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const std::string bone_name = skeleton.bones[static_cast<std::size_t>(selected)].name;

    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.bone = selected;
    result.bone_name = bone_name;
    result.frame = request_.frame;
    result.pose_before_sha256 = pose_digest_at(request_.frame, selected, &result.bone_world_before);
    capture_upload_before(result);

    const bool rotates = gizmo_handle_is_rotate(drag_spec_.handle);
    const TakeoverSubject subject = takeover_subject_of(bone_name, request_.frame);
    result.takeover_considered = subject.is_ik_bone;
    result.takeover_ik_off = subject.is_ik_bone && !subject.ik_on_at_frame;
    if (subject.is_ik_bone && rotates) {
        refuse_takeover(result, rotate_handle_refusal_text(skeleton, subject.ik_bone, static_cast<FrameIndex>(request_.frame)));
        fill_range_after_edit(result);   // no-op：upload_after 与 before 必须逐位相同（那是"画面没动"的字据）
        return result;
    }
    if (subject.is_ik_bone && !subject.ik_on_at_frame) {
        refuse_takeover(result, subject.ik_off_message);
        fill_range_after_edit(result);
        return result;
    }
    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = request_.frame;
    edit.bone = selected;
    edit.bone_name = bone_name;
    edit.transform = transform_;
    edit.has_translation = !rotates;
    edit.has_rotation = rotates;
    result.edit_transform_given = true;
    result.edit_transform = edit.transform;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;
    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, request_.frame, view);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note("[INFO] gizmo: this grab is on an IK BONE THE MODEL ITSELF CARRIES ('" + bone_name +
             "'), but this session's graph has no such chain => only the key is written, no takeover marker (without a graph there is no takeover at all;"
             "--ik-graph is the entry point of that graph)");
    }
    fill_range_after_edit(result);
    result.amount = move_amount_;
    result.snapped = move_snapped_;
    result.axis_name = move_axis_name_;
    result.axis_vector = move_axis_vector_;
    result.ok = !drag_violated_ && result.edit.ok && (result.takeover_attempted ? result.takeover.ok : true);
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    note("[INFO] gizmo: drag end bone #" + std::to_string(selected) + " '" + bone_name +
         "' transform_sha256=" + result.transform_sha256 + "; write-back seam: operator '" +
         result.edit.operator_name + "' found=" + (result.edit.operator_found ? "1" : "0") +
         " status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
         " (edit data digest " + result.edit.before_sha256 + " -> " + result.edit.after_sha256 + ")");
    if (result.edit.bypassed) {
        result.ok = false;
        result.error = result.edit.problem;
    }
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty()) note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_op(const GizmoOp &op, int index) {
    GizmoOpResult result = run_op_inner(op, index);
    fill_stack_fields(result);
    return result;
}

void GizmoSession::fill_stack_fields(GizmoOpResult &result) const {
    const EditStack &stack = timeline().undo_stack();
    result.undo_depth = stack.depth();
    result.undo_cursor = stack.cursor();
    result.undo_top = stack.top_serialized();
    result.undo_record_calls = stack.record_calls();
    result.undo_dangling_deltas = stack.dangling_deltas();
}

GizmoOpResult GizmoSession::run_op_inner(const GizmoOp &op, int index) {
    if (op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo) return run_undo_op(op, index);
    if (op.kind == GizmoOp::Kind::Pick) {
        disarm_drag();   // 纯拾取：不备手柄
        GizmoOpResult result = press(op.px, op.py);
        result.index = index;
        result.kind = "pick";
        return result;
    }
    if (op.kind == GizmoOp::Kind::SelectBone) {
        GizmoOpResult result = prepare_result("select_bone", index);
        //   选一根骨要的是**骨架**（下标与名字），不是"求值器停在哪一帧上"：从前这里先走
        //   ensure_frame()，而它走的是 go_to() 那条路 —— 副作用是把**会话的显示帧**挪到这一帧。
        //   于是"选骨"这条什么都没改的命令既会让下一个要画的那一方替它重放世界，也会把"你站的
        //   那一帧"改掉。要画的那一方自己会算它要的那一帧（装配那条路），所以这里只确认会话在。
        if (!has_session()) {
            result.error = "[FAIL] gizmo: there is no session yet - selecting a bone reads the skeleton of the open model";
            return result;
        }
        const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
        if (static_cast<std::size_t>(op.bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: the bone index of select " + std::to_string(op.bone) +
                           " is out of range (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
            return result;
        }
        selection_.model = 0;
        selection_.bones.clear();
        selection_.bones.push_back(op.bone);
        result.ok = true;
        result.bone = op.bone;
        result.bone_name = skeleton.bones[static_cast<std::size_t>(op.bone)].name;
        return result;
    }
    if (op.kind == GizmoOp::Kind::Scrub) return run_scrub_op(op, index);
    if (op.kind == GizmoOp::Kind::SetKey || op.kind == GizmoOp::Kind::DeleteKey) {
        return run_edit_op(op, index);
    }
    if (op.kind == GizmoOp::Kind::Hit) return run_hit_op(op, index);
    if (op.kind == GizmoOp::Kind::Grab) return run_grab_op(op, index);
    if (op.kind == GizmoOp::Kind::KeyPose) return run_keypose_op(op, index);
    GizmoDragSpec spec;
    spec.handle = op.handle;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    set_drag_spec(spec);
    GizmoOpResult result = press(op.x0, op.y0);
    result.index = index;
    result.kind = "drag";
    if (!result.ok) {
        disarm_drag();
        return result;
    }
    const GizmoOpResult moved = move(op.x1, op.y1);
    if (!moved.ok) {
        dragging_ = false;
        disarm_drag();
        GizmoOpResult failed = result;
        failed.ok = false;
        failed.error = moved.error;
        failed.px2 = op.x1;
        failed.py2 = op.y1;
        return failed;
    }
    const GizmoOpResult released = release();
    disarm_drag();
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
}

GizmoOpResult GizmoSession::run_scrub_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("scrub", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const TimelineFrameSample &sample = timeline().go_to(static_cast<FrameIndex>(op.edit_frame));
    result.pose_after_sha256 = sample.frames.pose_sha256;
    result.max_frame_before = static_cast<int>(timeline().motion_end());
    result.timeline_end_before = static_cast<int>(timeline().timeline_end());
    result.max_frame_after = result.max_frame_before;
    result.timeline_end_after = result.timeline_end_before;
    result.ok = true;
    note("[INFO] gizmo: scrubbed to frame " + std::to_string(op.edit_frame) + ", pose_sha256=" +
         result.pose_after_sha256 + " (motion end frame " + std::to_string(timeline().motion_end()) +
         ", timeline end frame " + std::to_string(timeline().timeline_end()) + ")");
    return result;
}

GizmoOpResult GizmoSession::run_undo_op(const GizmoOp &op, int index) {
    const bool redo = (op.kind == GizmoOp::Kind::Redo);
    GizmoOpResult result = prepare_result(redo ? "redo" : "undo", index);
    const EditStack &stack = timeline().undo_stack();
    const UndoEntry *entry = redo ? stack.entry_below() : stack.entry_above();
    int target_frame = request_.frame;
    UndoSubject subject;
    if (entry != nullptr) {
        subject = undo_subject(*entry);
        if (subject.present) target_frame = static_cast<int>(subject.frame);
    }
    result.frame = target_frame;
    std::string error;
    if (!evaluate_at(target_frame, &error)) {
        note("[INFO] gizmo: " + std::string(redo ? "redo" : "undo") + " cannot be read before undoing: frame " +
             std::to_string(target_frame) + " (" + error +
             ") - the pose copy from before the undo is left empty (that is exactly what this step repairs), it is read after the undo");
    } else {
        if (subject.present && !subject.bone.empty() && !timeline().scene().models.empty()) {
            const BoneIndex bone = timeline().scene().models[0].skeleton.find(subject.bone);
            result.bone = static_cast<int>(bone);
            result.bone_name = subject.bone;
            if (bone >= 0) {
                result.pose_before_sha256 =
                    pose_digest_at(target_frame, result.bone, &result.bone_world_before);
            }
        }
        capture_upload_before(result);
    }

    const UndoOutcome outcome = redo ? timeline().redo() : timeline().undo();
    result.undo_attempted = outcome.attempted;
    result.undo_ok = outcome.ok;
    result.undo_problem = outcome.problem;
    result.undo_label = outcome.label;
    result.undo_deltas = outcome.deltas;
    result.undo_depth_before = outcome.depth_before;
    result.undo_depth_after = outcome.depth_after;
    result.undo_cursor_before = outcome.cursor_before;
    result.undo_cursor_after = outcome.cursor_after;
    result.undo_top_before = outcome.top_before;
    result.undo_top_after = outcome.top_after;
    result.restore_problem = outcome.restore_problem;
    // 产物那两格不从这里拿：恢复那条路不编产物（谁点名谁编，见 fill_probe_product_evidence）。
    result.graph_sha_before = outcome.graph_sha256_before;
    result.graph_sha_after = outcome.graph_sha256_after;
    result.graph_slot_before = outcome.graph_sha256_before.empty() ? std::string("graph=absent")
                                                                   : ("graph=" + outcome.graph_sha256_before);
    result.graph_slot_after = outcome.graph_sha256_after.empty() ? std::string("graph=absent")
                                                                 : ("graph=" + outcome.graph_sha256_after);
    result.graph_restored = outcome.graph_restored;
    result.graph_problem = outcome.graph_problem;
    result.range_recomputed = outcome.ok;
    result.max_frame_before = static_cast<int>(outcome.range.max_frame_before);
    result.max_frame_after = static_cast<int>(outcome.range.max_frame_after);
    result.timeline_end_before = static_cast<int>(outcome.range.timeline_end_before);
    result.timeline_end_after = static_cast<int>(outcome.range.timeline_end_after);
    result.cache_entries_dropped = outcome.range.cache_entries_dropped;
    result.stale_max_frame_before = outcome.range.stale_before;
    result.stale_max_frame_after = outcome.range.stale_after;
    for (const std::string &line : split(outcome.log, '\n')) {
        if (!line.empty()) note(line);
    }
    if (!outcome.ok) {
        result.ok = false;
        result.error = outcome.problem;
        note(std::string("[FAIL] gizmo: ") + (redo ? "redo" : "undo") + " did not happen:" + outcome.problem);
        return result;
    }

    evaluated_frame_ = -1;
    if (result.bone >= 0) {
        result.pose_after_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_after);
    }
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    note(std::string("[INFO] gizmo: ") + (redo ? "redo" : "undo") + " '" + outcome.label + "' (" +
         std::to_string(outcome.deltas) + " deltas): range max_frame " +
         std::to_string(outcome.range.max_frame_before) + " -> " +
         std::to_string(outcome.range.max_frame_after) + ", timeline end frame " +
         std::to_string(outcome.range.timeline_end_before) + " -> " +
         std::to_string(outcome.range.timeline_end_after) + " (one refresh_after_edit, with " +
         (timeline().world_starts_over() ? "world_frame_=-1" : "the world kept and only this frame recomputed") + ");"
         " stack depth " + std::to_string(outcome.depth_before) + " -> " + std::to_string(outcome.depth_after) +
         ", cursor " + std::to_string(outcome.cursor_before) + " -> " + std::to_string(outcome.cursor_after) +
         "; visible " + std::to_string(target_frame) + " frames pose " + result.pose_before_sha256 + " -> " +
         result.pose_after_sha256 + " changed=" + (result.pose_changed ? "true" : "false") +
         "; the graph half " + (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) +
         " -> " + (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) +
         " (restored through the operator=" + (result.graph_restored ? "true" : "false") +
         (result.graph_problem.empty() ? std::string() : (", named:" + result.graph_problem)) + ")");
    result.ok = true;
    const auto finish_upload = [&]() {
        result.upload_after = upload_evidence(target_frame, request_.width, request_.height);
        result.upload_changed = (result.upload_before.ok && result.upload_after.ok &&
                                 !result.upload_before.digest.empty() &&
                                 result.upload_before.digest != result.upload_after.digest);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            note("[FAIL] gizmo: after the undo the bytes-to-upload cannot be assembled:" + result.upload_after.error);
            return;
        }
        note("[INFO] gizmo: the uploaded bytes frame=" + std::to_string(result.upload_after.frame) + " sha256=" +
             result.upload_before.digest + " -> " + result.upload_after.digest + " changed=" +
             (result.upload_changed ? "true" : "false"));
    };
    finish_upload();
    return result;
}

GizmoOpResult GizmoSession::run_edit_op(const GizmoOp &op, int index) {
    const bool removing = (op.kind == GizmoOp::Kind::DeleteKey);
    EditGesture gesture(timeline().undo_stack(), removing ? "delkey" : "setkey");
    GizmoOpResult result = prepare_result(removing ? "delete_key" : "set_key", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result.error = "[FAIL] gizmo: the session has no model instance";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by the edit '" + op.edit_bone + "' is not in the model (this model has " +
                       std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    const TakeoverSubject subject =
        removing ? TakeoverSubject{} : takeover_subject_of(op.edit_bone, op.edit_frame);
    result.takeover_considered = subject.is_ik_bone;
    result.takeover_ik_off = subject.is_ik_bone && !subject.ik_on_at_frame;
    if (subject.is_ik_bone && !subject.ik_on_at_frame) {
        refuse_takeover(result, subject.ik_off_message);
        fill_range_after_edit(result);
        return result;
    }

    EditRequest edit;
    edit.kind = removing ? EditKind::Delete : EditKind::Set;
    edit.frame = op.edit_frame;
    edit.bone = result.bone;
    edit.bone_name = op.edit_bone;
    edit.transform = op.edit_transform;
    edit.has_translation = !removing;
    edit.has_rotation = !removing;
    result.edit_transform_given = true;
    result.edit_transform = edit.transform;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, op.edit_frame, view);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note("[INFO] gizmo: this key write lands on an IK BONE THE MODEL ITSELF CARRIES ('" + op.edit_bone +
             "'), but this session's graph has no such chain => only the key is written, no takeover marker (without a graph there is no takeover at all)");
    }
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed &&
                (result.takeover_attempted ? result.takeover.ok : true);
    // 只念 edit.problem 会让 rc 停在 0（实测踩过：绕开算子改图的那一跑 rc=0、只有 violation）。
    if (result.ok) {
        result.error.clear();
    } else if (result.takeover_attempted && !result.takeover.ok) {
        result.error = "[FAIL] gizmo: the graph half did not happen (takeover marker):" + result.takeover.problem;
    } else {
        result.error = result.edit.problem;
    }
    note(std::string("[INFO] gizmo: ") + (removing ? "delete key" : "write key") + " bone #" +
         std::to_string(result.bone) + " '" + result.bone_name + "' frame=" + std::to_string(op.edit_frame) +
         "; write-back seam: operator '" + result.edit.operator_name + "' found=" +
         (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty()) note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_keypose_op(const GizmoOp &op, int index) {
    EditGesture gesture(timeline().undo_stack(), "keypose");
    GizmoOpResult result = prepare_result("keypose", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result.error = "[FAIL] gizmo: the session has no model instance";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by keypose '" + op.edit_bone + "' is not in the model (this model has " +
                       std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    //   打键打的是**键空间那一层的数**（edit_pose_pass：物理写回之前那一遍）—— 与手柄那两处同一份，
    //   于是"同一个姿态在两种模式下打出同一批字节"不是一句约定。
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        result.error = "[FAIL] gizmo: keypose cannot get the evaluated result of frame " + std::to_string(op.edit_frame) + "";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space;
    //  差 16.339 —— 实测踩过，姿态会整整跳 16.3 个单位）
    key_space.translate = key_space_translation(pose);   // 平移的键空间值（带付与量是错的）
    key_space.rotate = key_space_rotation(pose);
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);

    result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = op.edit_frame;
    edit.bone = result.bone;
    edit.bone_name = op.edit_bone;
    edit.transform = key_space;
    edit.has_translation = true;
    edit.has_rotation = true;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = true;
    result.edit_has_rotation = true;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: keypose bone #" + std::to_string(result.bone) + " '" + result.bone_name + "' frame=" +
         std::to_string(op.edit_frame) + " seen pose translate=(" +
         vec3_values_to_text(pose.translate) + ") -> key space numbers (" + vec3_values_to_text(key_space.translate) +
         ")" + " (bone origin (" + vec3_values_to_text(selected_bone.origin) + "), rest local translation (" +
         vec3_values_to_text(rest_local_translation(skeleton, bone)) +
         "), the key space takes the animated translation; write-back seam:" +
         " the operator '" + result.edit.operator_name + "' status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty()) note(line);
    }
    return result;
}

GizmoPoseFields GizmoSession::pose_fields(int bone, int frame, std::string *error) {
    GizmoPoseFields fields;
    fields.frame = frame;
    fields.bone = bone;
    const auto fail = [&](const std::string &why) {
        fields.ok = false;
        fields.problem = why;
        if (error != nullptr) *error = why;
        return fields;
    };
    if (timeline_ == nullptr) return fail("[FAIL] gizmo: there is no session yet - the pose is computed by the evaluator");
    std::string why;
    if (!evaluate_at(frame, &why)) return fail(why);
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) return fail("[FAIL] gizmo: the session has no model instance");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        return fail("[FAIL] gizmo: the bone index " + std::to_string(bone) + " is out of range (this model has " +
                    std::to_string(skeleton.bones.size()) + " bones)");
    }
    //   面板上显示的那几个数就是**键空间那一层**的数（见 pose_component_decls 的七个分量）：读的是
    //   物理写回之前那一遍（edit_pose_pass），与拿它去改数的那一处同源。
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(frame) + "");
    }
    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    const Vec3 translate = key_space_translation(pose);
    const Quat rotate = key_space_rotation(pose);
    fields.tx = translate.x;
    fields.ty = translate.y;
    fields.tz = translate.z;
    fields.rx = rotate.x;
    fields.ry = rotate.y;
    fields.rz = rotate.z;
    fields.rw = rotate.w;
    fields.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    fields.ok = true;
    return fields;
}

std::string GizmoSession::selected_bone_name() const {
    if (timeline_ == nullptr || selection_.bones.empty()) return std::string();
    const Scene &scene = timeline().scene();
    const int bone = selection_.bones.front();
    if (scene.models.empty() || bone < 0 ||
        static_cast<std::size_t>(bone) >= scene.models[0].skeleton.bones.size()) {
        return std::string();
    }
    return scene.models[0].skeleton.bones[static_cast<std::size_t>(bone)].name;
}

void GizmoSession::clear_selection() { selection_ = GizmoSelection{}; }

GizmoOpResult GizmoSession::edit_pose_component(const GizmoPoseEditRequest &request, int index) {
    GizmoOpResult result = prepare_result("panel_edit", index);
    result.frame = request.frame;
    const auto fail = [&](const std::string &why) {
        result.ok = false;
        result.error = why;
        return result;
    };
    if (timeline_ == nullptr) return fail("[FAIL] gizmo: there is no session yet - changing a number writes into a motion");
    //   名字 -> 槽位只有一份实现（eval/pose_components.h）：拒绝文本列出的就是那一份表。
    const int slot = pose_component_slot(request.component);
    if (slot < 0) {
        return fail("[FAIL] gizmo: the component name '" + request.component + "' is not recognised (only " +
                    pose_component_names_text(" / ") + ")");
    }
    EditGesture gesture(timeline().undo_stack(), "panel-edit");
    std::string error;
    if (!evaluate_at(request.frame, &error)) return fail(error);
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) return fail("[FAIL] gizmo: the session has no model instance");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(request.bone_name);
    if (bone < 0) {
        return fail("[FAIL] gizmo: the bone named by the number change '" + request.bone_name + "' is not in the model (this model has " +
                    std::to_string(skeleton.bones.size()) + " bones)");
    }
    //   属性面板改的是**键空间那一层的数**：与拖拽那条路取的是同一份姿态（edit_pose_pass = 物理写回
    //   之前那一遍）—— 于是同一次编辑在两种模式下写出的字节逐位相同。
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(request.frame) + "");
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = request.bone_name;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space{key_space_translation(pose), key_space_rotation(pose)};
    //   槽位取字段：表里前 pose_translation_component_count() 个是平移（按槽位就是 x y z），
    //   其余是四元数分量（槽位减掉平移那一段就是 x y z w）—— 那个偏移是**问表**来的，不是写死的 3。
    const int translation_slots = pose_translation_component_count();
    if (slot < translation_slots) {
        float *value = &key_space.translate.x;
        value[slot] = static_cast<float>(request.value);
    } else {
        float *value = &key_space.rotate.x;
        value[slot - translation_slots] = static_cast<float>(request.value);
    }
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);
    result.pose_before_sha256 = pose_digest_at(request.frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = request.frame;
    edit.bone = result.bone;
    edit.bone_name = request.bone_name;
    edit.transform = key_space;
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    edit.has_translation = !rotation_component;
    edit.has_rotation = rotation_component;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);
    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: panel number change bone #" + std::to_string(result.bone) + " '" + result.bone_name +
         "' frame=" + std::to_string(request.frame) + " component " + request.component + " = " +
         float_text(static_cast<float>(request.value)) + " (the pose seen on this frame translate=(" +
         vec3_values_to_text(key_space.translate) + ") rotate=(" + float_text(key_space.rotate.x) + ", " +
         float_text(key_space.rotate.y) + ", " + float_text(key_space.rotate.z) + ", " +
         float_text(key_space.rotate.w) + ")" + "); write-back seam: operator '" + result.edit.operator_name + "' found=" +
         (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty()) note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_hit_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("hit", index);
    result.px = op.px;
    result.py = op.py;
    result.handle = gizmo_handle_mode_name(op.mode);
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    const GizmoHandleHit hit = hit_test(op.px, op.py, op.mode, &error);
    result.handle_hit = hit;
    if (!hit.ok || !hit.error.empty()) {
        result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
        return result;
    }
    result.bone = selected_bone();
    if (result.bone >= 0) {
        result.bone_name = timeline().scene().models[0].skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    }
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::run_grab_op(const GizmoOp &op, int index) {
    GizmoDragSpec spec;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    spec.handle = GizmoHandle::TranslateX;   // 占位：真正的手柄由屏幕空间命中决定
    set_grab_spec(spec, op.mode);
    GizmoOpResult result = press_grab(op.x0, op.y0);
    result.index = index;
    result.kind = "grab";
    result.px = op.x0;
    result.py = op.y0;
    const auto fail = [&](const std::string &why) {
        disarm_grab();
        dragging_ = false;
        result.ok = false;
        result.error = why;
        return result;
    };
    if (!result.ok) {
        disarm_grab();
        return result;
    }
    if (!result.handle_hit.attempted) {
        return fail("[FAIL] gizmo: grab at pixel (" + float_text(op.x0) + ", " + float_text(op.y0) +
                    ") grabbed no handle and picked no bone (" + std::to_string(result.candidates) + " candidates, " +
                    std::to_string(result.hits) + " bones): grab wants the press then grab-handle chain -"
                    " put the pixel on a bone first (selecting it), or put the pixel on a handle.");
    }
    if (!result.handle_hit.hit) {
        const GizmoHitCandidate *nearest = nullptr;
        if (result.handle_hit.winner_index >= 0) {
            nearest = &result.handle_hit.candidates[static_cast<std::size_t>(result.handle_hit.winner_index)];
        }
        return fail("[FAIL] gizmo: grab at pixel (" + float_text(op.x0) + ", " + float_text(op.y0) +
                    ") grabbed no handle at all: the nearest is " +
                    (nearest != nullptr ? (nearest->name + " (distance " + float_text(result.handle_hit.distance) +
                                          " pixels > tolerance " + float_text(result.handle_hit.tolerance_pixels) + " pixels)")
                                        : std::string("- there was not a single candidate")) +
                    ". What grab requires is that the mouse really grabbed that handle (the tolerance and the handle length are both printed in the dump).");
    }
    const GizmoOpResult moved = move(op.x1, op.y1);
    if (!moved.ok) return fail(moved.error);
    const GizmoOpResult released = release();
    disarm_grab();
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.kind = "grab";
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
}

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene) {
    GizmoUploadEvidence evidence;
    evidence.attempted = true;
    evidence.ok = scene.ok;
    evidence.error = scene.error;
    evidence.frame = scene.frame;
    evidence.instances = scene.instances.size();
    //   这一条就是**点名要那几个字节**的那条路：装配不喂哈希、也不记住一份旧值，
    //   所以两枚内容摘要在这里现算 —— 值就是装配出来的那几个 vector 的字节（同一份喂法，
    //   与 --viewport-dump 打出来的那两枚逐位相同）。
    evidence.digest = viewport_scene_digest(scene);
    evidence.vertex_bytes = scene.vertex_bytes;
    evidence.index_bytes = scene.index_bytes;
    evidence.camera_matrix_sha256 = scene.camera_matrix_sha256;
    if (!scene.instances.empty()) {
        const ViewportInstanceData &first = scene.instances.front();
        evidence.instance0_vertex_sha256 = viewport_instance_vertex_sha256(first);
        evidence.instance0_index_sha256 = viewport_instance_index_sha256(first);
        evidence.instance0_vertex_count = first.vertex_count;
        evidence.instance0_index_count = first.indices.size();
        evidence.instance0_transform = instance_transform_text(first.transform);
    }
    return evidence;
}

GizmoOpResult combine_drag_results(const GizmoOpResult &press, const GizmoOpResult &released, int index) {
    GizmoOpResult combined = released;
    combined.index = index;
    combined.kind = "drag";
    combined.picked = press.picked;
    combined.candidates = press.candidates;
    combined.hits = press.hits;
    combined.pick_detail = press.pick_detail;
    combined.ray = press.ray;
    combined.pivot = press.pivot;
    combined.basis = press.basis;
    combined.view_forward = press.view_forward;
    combined.start_transform = press.start_transform;
    combined.snap = press.snap;
    combined.handle_hit = press.handle_hit;
    if (combined.bone < 0) {
        combined.bone = press.bone;
        combined.bone_name = press.bone_name;
        combined.source = press.source;
        combined.t = press.t;
    }
    return combined;
}


}  // namespace gui
}  // namespace mmdm
