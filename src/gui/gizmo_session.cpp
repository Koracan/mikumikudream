// 票 16：选择与操作器会话的实现（设计写在 gizmo_session.h 的文件头）。
//
// 这个文件就是"GUI 只负责喂鼠标"里的那条链：像素 -> 射线（gui/selection.h 的唯一实现）->
// 纯函数（gui/gizmo.h）-> 写回请求（gui/edit_seam.h 的唯一缝）。**没有**第二条算法。
#include "gui/gizmo_session.h"

#include "gui/viewport_scene.h"   // 票 34：只是为了 log 里那句人话与 viewport_default_camera 的历史注释
#include "io/json_writer.h"
#include "operators/registry.h"     // log_line（日志前缀的唯一实现）

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

std::string float_text(float value) { return json::number(value); }

Vec3 world_translation(const Mat4 &matrix) {
    return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]};
}

// 相机的前向（世界，单位）：从左手系 view 的刚体逆（= 世界矩阵）取 +Z —— 与 eval/camera.h 的
// "相机看向 +Z" 同一条约定，不另写一份投影。
Vec3 camera_forward(const CameraParameters &camera, float aspect) {
    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    const Mat4 world = mat4_inverse_rigid(cvp.view);
    return normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));
}

bool parse_float_text(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_int_text(const std::string &text, int *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = static_cast<int>(value);
    return true;
}

std::vector<std::string> split(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::string current;
    for (char c : text) {
        if (c == separator) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(c);
        }
    }
    parts.push_back(current);
    return parts;
}

bool parse_pixel(const std::string &text, float *x, float *y, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 2) {
        *error = "'" + text + "' 不是一对像素（语法：<x>,<y>，例如 402.5,318）";
        return false;
    }
    if (!parse_float_text(parts[0], x) || !parse_float_text(parts[1], y)) {
        *error = "'" + text + "' 里的坐标不是十进制数（语法：<x>,<y>）";
        return false;
    }
    return true;
}

bool env_bool(const char *name, bool *out) {
    const char *text = std::getenv(name);
    if (text == nullptr || *text == '\0') return false;
    if (std::strcmp(text, "1") == 0 || std::strcmp(text, "true") == 0) { *out = true; return true; }
    if (std::strcmp(text, "0") == 0 || std::strcmp(text, "false") == 0) { *out = false; return true; }
    return false;
}

std::string vec3_values_to_text(const Vec3 &value) {
    return float_text(value.x) + ", " + float_text(value.y) + ", " + float_text(value.z);
}

// 16 个 float 的逗号串（调用方自己补方括号）。精度与 --viewport-dump / camera_dump --aspect 相同
//（json::number = %.9g ⇒ float32 逐位往返），所以两边的矩阵文本可以**逐字**比较（票 34 的第 1 条）。
std::string matrix_json(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += float_text(matrix.m[i]);
    }
    return out;
}

}  // namespace

bool parse_gizmo_op(const std::string &text, GizmoOp *op, std::string *error) {
    const std::vector<std::string> parts = split(text, ':');
    if (parts.empty() || parts[0].empty()) {
        *error = "空的 op（只认 pick / select / drag）";
        return false;
    }
    if (parts[0] == "pick") {
        if (parts.size() != 2) {
            *error = "pick 的语法是 pick:<x>,<y>（拿到 " + std::to_string(parts.size() - 1) +
                     " 段；提示：像素里不能有 ':'）";
            return false;
        }
        op->kind = GizmoOp::Kind::Pick;
        return parse_pixel(parts[1], &op->px, &op->py, error);
    }
    if (parts[0] == "select") {
        if (parts.size() != 2) {
            *error = "select 的语法是 select:<骨下标>";
            return false;
        }
        op->kind = GizmoOp::Kind::SelectBone;
        if (!parse_int_text(parts[1], &op->bone)) {
            *error = "select 的骨下标 '" + parts[1] + "' 不是十进制整数";
            return false;
        }
        if (op->bone < 0) {
            *error = "select 的骨下标必须 >= 0（拿到 " + std::to_string(op->bone) + "）";
            return false;
        }
        return true;
    }
    if (parts[0] == "drag") {
        if (parts.size() != 7) {
            *error = "drag 的语法是 drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>"
                     "（按 ':' 切成 7 段，拿到 " + std::to_string(parts.size()) + " 段；handle 见 " +
                     gizmo_handle_list() + "；space=world|local；constraint=axis|plane|view；snap=0 表示不吸附）";
            return false;
        }
        op->kind = GizmoOp::Kind::Drag;
        if (!parse_gizmo_handle(parts[1], &op->handle)) {
            *error = "认不出来的手柄 '" + parts[1] + "'（只认 " + gizmo_handle_list() + "）";
            return false;
        }
        if (!parse_gizmo_space(parts[2], &op->space)) {
            *error = "认不出来的轴系 '" + parts[2] + "'（只认 world / local）";
            return false;
        }
        if (!parse_gizmo_constraint(parts[3], &op->constraint)) {
            *error = "认不出来的约束模式 '" + parts[3] + "'（只认 axis / plane / view）";
            return false;
        }
        if (!parse_float_text(parts[4], &op->snap) || op->snap < 0.0f) {
            *error = "吸附步长 '" + parts[4] + "' 不是非负十进制数";
            return false;
        }
        std::string why;
        if (!parse_pixel(parts[5], &op->x0, &op->y0, &why) ||
            !parse_pixel(parts[6], &op->x1, &op->y1, &why)) {
            *error = "drag 的两对像素有问题：" + why;
            return false;
        }
        return true;
    }
    *error = "认不出来的 op '" + parts[0] + "'（只认 pick / select / drag）";
    return false;
}

GizmoSession::GizmoSession() = default;
GizmoSession::~GizmoSession() = default;

void GizmoSession::note(const std::string &line) { log_.push_back(line); }

bool GizmoSession::open(const GizmoSessionRequest &request, std::string *error) {
    request_ = request;
    const auto fail = [error](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    if (request_.model_path.empty()) {
        return fail("需要 --model <pmx>：拾取的是求值器算出来的骨架世界位置与蒙皮顶点，没有模型就没有它们");
    }
    if (request_.width <= 0 || request_.height <= 0) {
        return fail("--viewport-size 的宽高都必须 > 0（拿到 " + std::to_string(request_.width) + "x" +
                    std::to_string(request_.height) + "）");
    }
    if (!(request_.radius > 0.0f)) {
        return fail("--gizmo-radius 必须 > 0（拿到 " + float_text(request_.radius) + "）");
    }
    if (request_.ops.empty()) {
        return fail("一个 --gizmo-op 都没给：拾取/拖拽要跑什么，得说出来（语法见 --help）");
    }

    TimelineRequest timeline;
    timeline.model_path = request_.model_path;
    timeline.motion_path = request_.motion_path;
    timeline.start_frame = request_.start_frame;
    timeline.end_frame = request_.end_frame;
    timeline.profile = request_.profile;
    timeline.substeps = request_.substeps;
    timeline.frame_cache = true;
    std::string timeline_error;
    if (!timeline_.open(timeline, &timeline_error)) return fail("开不了求值会话：" + timeline_error);
    for (const std::string &line : timeline_.meta().log) note(line);

    // ★ 票 34：拾取的相机 = **会话相机**（有相机轨就取那一帧；没有才退回默认相机）★
    // 它由 gui/session_camera.h 的唯一实现算出来，视口用的是同一个函数 —— 本类**不存**它
    //（camera_view() 每次现算：帧号变了结果就变，存一份必然漂）。
    const SessionCamera first_frame = camera_view();
    note("[INFO] gizmo: model '" + timeline_.meta().model_name + "', frames " +
         std::to_string(timeline_.meta().start_frame) + ".." + std::to_string(timeline_.meta().end_frame) +
         "（拾取到第 " + std::to_string(request_.frame) + " 帧）");
    note("[INFO] gizmo: 会话相机 source=" + first_frame.source + " from_track=" +
         (first_frame.from_track ? "true" : "false") + " frame=" + std::to_string(request_.frame) +
         "（票 34：视口与拾取用的是**同一台**会话相机 —— 有相机轨就取那一帧，没有才退回默认相机；"
         "采样只有一份 eval/motion_sampler.h 的 sample_camera()）" + " look_at=" +
         vec3_values_to_text(first_frame.camera.look_at) + " distance=" +
         float_text(first_frame.camera.distance) + " fov=" +
         float_text(first_frame.camera.fov_degrees) + " eye=" +
         vec3_values_to_text(first_frame.camera.eye) + " 前向=" +
         vec3_values_to_text(camera_forward(first_frame.camera, viewport_aspect())));
    if (!first_frame.from_track) {
        note("[WARN] gizmo: 动作里**一个相机键都没有** ⇒ 拾取用 VMD 相机**键的默认值**"
             "（viewport_default_camera：look_at=(0,10,0) distance=-45 fov=30）。这不是「读到了默认相机」，"
             "是「没读到相机」—— source 与这一行都在说这件事（票 14 §13.7 的同一条记账）。");
    }
    note("[INFO] gizmo: 视口 " + std::to_string(request_.width) + "x" + std::to_string(request_.height) +
         " aspect=" + float_text(viewport_aspect()) + "，骨骼胶囊半径 " + float_text(request_.radius) +
         " 单位（dump 与判定都用这一个数）");
    note("[INFO] gizmo: 写回只走算子 '" + std::string(kEditOperatorName) +
         "'（唯一的写回缝，gui/edit_seam.h）；GUI 侧没有第二条改数据的路");
    return true;
}

bool GizmoSession::ensure_frame(std::string *error) {
    if (evaluated_frame_ == request_.frame) return true;
    timeline_.go_to(static_cast<FrameIndex>(request_.frame));
    if (!timeline_.last_error().empty()) {
        if (error != nullptr) *error = timeline_.last_error();
        return false;
    }
    evaluated_frame_ = request_.frame;
    return true;
}

// ★ 票 34：会话相机的唯一出口（本类）★
// 轨道 = TimelineSession 的场景（core/scene.h 的 Scene::camera_keyframes，场景级；装载时来自
// --motion 的相机段 —— 见 TimelineSession::open），帧 = 本会话的 request_.frame（本会话的每一个 op
// 都在这一帧上求值）。两样都只是**输入**：这里不存相机。
SessionCamera GizmoSession::camera_view() const {
    return session_camera_at(timeline_.scene().camera_keyframes, timeline_.camera_source(),
                             static_cast<FrameIndex>(request_.frame));
}

CameraParameters GizmoSession::camera() const { return camera_view().camera; }
std::string GizmoSession::camera_source() const { return camera_view().source; }
bool GizmoSession::camera_from_track() const { return camera_view().from_track; }

bool GizmoSession::pixel_ray(float px, float py, Ray *out, std::string *error) const {
    const float aspect = viewport_aspect();
    const CameraParameters camera = camera_view().camera;   // 现算一份（存下来就是第二份相机）
    if (!viewport_pixel_ray(camera, aspect, request_.width, request_.height, px, py, out, error)) {
        if (error != nullptr) *error = "[FAIL] gizmo: 建不出像素 (" + float_text(px) + ", " +
                                       float_text(py) + ") 的射线：" + *error;
        return false;
    }
    return true;
}

GizmoOpResult GizmoSession::prepare_result(const char *kind, int index) const {
    GizmoOpResult result;
    result.index = index;
    result.kind = kind;
    result.frame = request_.frame;
    result.handle = gizmo_handle_name(drag_spec_.handle);
    result.space = gizmo_space_name(drag_spec_.space);
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    return result;
}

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
    const Scene &scene = timeline_.scene();
    const ModelEvaluation &eval = timeline_.evaluator().results().front();
    // ★ 票 34：拾取用**会话相机**（与视口同一台）★ —— 现算一份，不存第二份。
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
    if (!drag_armed_) return result;   // 只是拾取（票面第 1 条）

    if (selection_.bones.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: 像素 (" + float_text(px) + ", " + float_text(py) +
                       ") 下没有可拾取的骨（候选 " + std::to_string(pick.pickable_count) + " 根、命中 " +
                       std::to_string(pick.hit_count) + " 根）：拖拽要先拾取骨骼（票面第 1 条）。";
        return result;
    }

    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BonePose &pose = eval.bones[static_cast<std::size_t>(selected)];
    drag_start_ = GizmoTransform{pose.translate, pose.rotate};
    transform_ = drag_start_;

    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = drag_spec_.handle;
    drag_request_.space = drag_spec_.space;
    drag_request_.constraint = drag_spec_.constraint;
    drag_request_.snap = drag_spec_.snap;
    drag_request_.pivot = world_translation(pose.world);
    drag_request_.start = drag_start_;
    drag_request_.start_ray = ray;
    // 前向由**同一台**会话相机算（票 34）：drag_request_ 里这一份是一次拖拽的**输入快照**，
    // 不是「当前相机」的第二个家（那条由 camera_view() 每次按需给）。
    drag_request_.view_forward = camera_forward(camera, viewport_aspect());
    if (drag_spec_.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < eval.bones.size()) {
            drag_request_.basis =
                quat_normalize(quat_from_mat4(eval.bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    if (const char *flip = std::getenv("MMDM_GIZMO_FLIP_AXIS")) {
        drag_request_.flip_axis = flip;
        note("[WARN] gizmo: $MMDM_GIZMO_FLIP_AXIS=" + std::string(flip) +
             " 已注入：那根手柄的轴被取反（票 16 的反证：轴搞反必须红）。这是**测试注入**，不是正常路径。");
    }
    bool ignore = false;
    env_bool("MMDM_GIZMO_IGNORE_CONSTRAINT", &ignore);
    drag_request_.ignore_constraint = ignore;
    if (ignore) {
        note("[WARN] gizmo: $MMDM_GIZMO_IGNORE_CONSTRAINT=1 已注入：约束模式被忽略（一律按 Axis 走）"
             "（票 16 的反证：忽略约束模式必须红）。这是**测试注入**，不是正常路径。");
    }

    dragging_ = true;
    drag_violated_ = false;
    result.pivot = drag_request_.pivot;
    result.basis = drag_request_.basis;
    result.view_forward = drag_request_.view_forward;
    result.start_transform = drag_start_;
    result.snap = drag_request_.snap;
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.axis_name = gizmo_handle_name(drag_request_.handle);
    note("[INFO] gizmo: 拖拽开始 bone #" + std::to_string(selected) + " '" + result.bone_name +
         "' handle=" + gizmo_handle_name(drag_request_.handle) + " space=" +
         gizmo_space_name(drag_request_.space) + " constraint=" +
         gizmo_constraint_name(drag_request_.constraint) + " pivot=(" + vec3_values_to_text(drag_request_.pivot) +
         ") 起始变换 translate=(" + vec3_values_to_text(drag_start_.translate) + ") rotate=(" +
         float_text(drag_start_.rotate.x) + ", " + float_text(drag_start_.rotate.y) + ", " +
         float_text(drag_start_.rotate.z) + ", " + float_text(drag_start_.rotate.w) + ")");
    return result;
}

GizmoOpResult GizmoSession::move(float px, float py) {
    GizmoOpResult result = prepare_result("move", -1);
    result.px2 = px;
    result.py2 = py;
    if (!dragging_) {
        result.error = "[FAIL] gizmo: 没有正在进行的拖拽 —— move 之前必须先 press 一个手柄（GizmoSession 的状态机）";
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
    note("[INFO] gizmo: 拖拽更新 像素(" + float_text(px) + ", " + float_text(py) + ") axis=" +
         outcome.axis_name + " amount=" + float_text(outcome.amount) +
         (outcome.snapped ? "（已吸附）" : "") + " -> transform_sha256=" + result.transform_sha256);
    return result;
}

GizmoOpResult GizmoSession::release() {
    GizmoOpResult result = prepare_result("release", -1);
    if (!dragging_) {
        result.error = "[FAIL] gizmo: 没有正在进行的拖拽 —— release 之前必须先 press";
        return result;
    }
    dragging_ = false;
    if (selection_.bones.empty()) {
        result.error = "[FAIL] gizmo: release 时没有选中的骨（状态机错位）";
        return result;
    }
    const int selected = selection_.bones.front();
    const Scene &scene = timeline_.scene();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const std::string bone_name = skeleton.bones[static_cast<std::size_t>(selected)].name;

    EditRequest edit;
    edit.frame = request_.frame;
    edit.bone = selected;
    edit.bone_name = bone_name;
    edit.transform = transform_;
    edit.model_path = request_.model_path;
    edit.motion_path = request_.motion_path;
    // ★ 唯一写回点 ★：可变 Scene 只交给写回缝，别处一律 const。
    result.edit = apply_edit_request(timeline_.scene_for_write_back(), edit);
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.bone = selected;
    result.bone_name = bone_name;
    result.amount = move_amount_;
    result.snapped = move_snapped_;
    result.axis_name = move_axis_name_;
    result.axis_vector = move_axis_vector_;
    result.ok = !drag_violated_;
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    note("[INFO] gizmo: 拖拽收尾 bone #" + std::to_string(selected) + " '" + bone_name +
         "' transform_sha256=" + result.transform_sha256 + "；写回缝：算子 '" +
         result.edit.operator_name + "' found=" + (result.edit.operator_found ? "1" : "0") +
         " status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
         "（编辑数据摘要 " + result.edit.before_sha256 + " -> " + result.edit.after_sha256 + "）");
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
    if (op.kind == GizmoOp::Kind::Pick) {
        disarm_drag();   // 纯拾取：不备手柄
        GizmoOpResult result = press(op.px, op.py);
        result.index = index;
        result.kind = "pick";
        return result;
    }
    if (op.kind == GizmoOp::Kind::SelectBone) {
        GizmoOpResult result = prepare_result("select_bone", index);
        std::string error;
        if (!ensure_frame(&error)) {
            result.error = error;
            return result;
        }
        const DeformSkeleton &skeleton = timeline_.scene().models[0].skeleton;
        if (static_cast<std::size_t>(op.bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: select 的骨下标 " + std::to_string(op.bone) +
                           " 越界（这个模型有 " + std::to_string(skeleton.bones.size()) + " 根骨）";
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
    // drag = press（拾取 + 开始拖拽） + move + release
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
    if (combined.bone < 0) {
        combined.bone = press.bone;
        combined.bone_name = press.bone_name;
        combined.source = press.source;
        combined.t = press.t;
    }
    return combined;
}

GizmoRun run_gizmo_session(const GizmoSessionRequest &request) {
    GizmoRun run;
    run.model_path = request.model_path;
    run.motion_path = request.motion_path;
    run.frame = request.frame;
    run.start_frame = request.start_frame;
    run.width = request.width;
    run.height = request.height;
    run.aspect = (request.width > 0 && request.height > 0)
                     ? static_cast<float>(request.width) / static_cast<float>(request.height)
                     : 1.6f;
    run.radius = request.radius;
    run.profile = request.profile;

    GizmoSession session;
    std::string error;
    if (!session.open(request, &error)) {
        run.error = error;
        run.log = session.log();
        return run;
    }
    run.model_name = session.meta().model_name;
    run.end_frame = session.meta().end_frame;
    run.profile = session.meta().profile;
    // ★ 票 34：会话相机（有相机轨 ⇒ 那一帧；没有 ⇒ 默认相机）。矩阵用**这一跑**的 aspect 算，
    // 因此与 --viewport-dump 的 view/projection 可以在 Python 里逐位对账（票面第 1/3 条）。
    run.camera = session.camera();
    run.camera_source = session.camera_source();
    run.camera_from_track = session.camera_from_track();
    run.camera_matrices = camera_view_projection(run.camera, run.aspect);
    run.camera_matrix_sha256 = session_camera_matrix_sha256(run.camera, run.aspect);

    run.edit_before_sha256 = scene_edit_digest(session.scene());
    std::string first_error;
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOpResult result = session.run_op(request.ops[i], static_cast<int>(i));
        if (!result.ok && first_error.empty()) first_error = result.error;
        if (result.edit.bypassed && run.violation.empty()) run.violation = result.edit.problem;
        run.results.push_back(result);
    }
    run.edit_after_sha256 = scene_edit_digest(session.scene());
    run.edit_unchanged = (run.edit_before_sha256 == run.edit_after_sha256);
    run.log = session.log();
    run.ok = true;
    if (!first_error.empty()) {
        run.error = first_error;
        run.ok = false;
    }
    return run;
}

std::string gizmo_run_json(const GizmoRun &run) {
    std::string out = "{";
    out += "\"schema\":\"" + std::string(kGizmoSchema) + "\"";
    out += ",\"model\":" + json::quote(run.model_path);
    out += ",\"motion\":" + json::quote(run.motion_path);
    out += ",\"model_name\":" + json::quote(run.model_name);
    out += ",\"frame\":" + json::integer(run.frame);
    out += ",\"start\":" + json::integer(run.start_frame);
    out += ",\"end\":" + json::integer(run.end_frame);
    out += ",\"profile\":" + json::quote(run.profile);
    out += ",\"viewport\":{\"width\":" + json::integer(run.width) + ",\"height\":" +
           json::integer(run.height) + ",\"aspect\":" + json::number(run.aspect) + "}";
    out += ",\"radius\":" + json::number(run.radius);
    out += ",\"camera_source\":" + json::quote(run.camera_source);
    out += ",\"camera_from_track\":" + std::string(run.camera_from_track ? "true" : "false");
    out += ",\"camera_matrix_sha256\":" + json::quote(run.camera_matrix_sha256);
    out += ",\"camera\":{\"frame\":" + json::integer(run.camera.frame);
    out += ",\"look_at\":[" + json::number(run.camera.look_at.x) + "," + json::number(run.camera.look_at.y) +
           "," + json::number(run.camera.look_at.z) + "]";
    out += ",\"angle\":[" + json::number(run.camera.angle.x) + "," + json::number(run.camera.angle.y) +
           "," + json::number(run.camera.angle.z) + "]";
    out += ",\"distance\":" + json::number(run.camera.distance);
    out += ",\"fov_degrees\":" + json::number(run.camera.fov_degrees);
    out += ",\"perspective\":" + std::string(run.camera.perspective ? "true" : "false");
    out += ",\"eye\":[" + json::number(run.camera.eye.x) + "," + json::number(run.camera.eye.y) + "," +
           json::number(run.camera.eye.z) + "]";
    // 票 34：矩阵也打出来 —— 「视口 == 拾取」与「与 camera_dump --aspect 逐位相同」这两条都拿它对账。
    out += ",\"view\":[" + matrix_json(run.camera_matrices.view) + "]";
    out += ",\"projection\":[" + matrix_json(run.camera_matrices.projection) + "]}";
    out += ",\"write_back_operator\":" + json::quote(kEditOperatorName);
    out += ",\"edit_before_sha256\":" + json::quote(run.edit_before_sha256);
    out += ",\"edit_after_sha256\":" + json::quote(run.edit_after_sha256);
    out += ",\"edit_unchanged\":" + std::string(run.edit_unchanged ? "true" : "false");
    out += ",\"results\":[";
    for (std::size_t i = 0; i < run.results.size(); i++) {
        const GizmoOpResult &result = run.results[i];
        if (i != 0) out += ",";
        out += "{\"index\":" + json::integer(result.index);
        out += ",\"kind\":" + json::quote(result.kind);
        out += ",\"frame\":" + json::integer(result.frame);
        out += ",\"ray\":{\"origin\":[" + json::number(result.ray.origin.x) + "," +
               json::number(result.ray.origin.y) + "," + json::number(result.ray.origin.z) +
               "],\"direction\":[" + json::number(result.ray.direction.x) + "," +
               json::number(result.ray.direction.y) + "," + json::number(result.ray.direction.z) + "]}";
        out += ",\"px\":" + json::number(result.px);
        out += ",\"py\":" + json::number(result.py);
        out += ",\"px2\":" + json::number(result.px2);
        out += ",\"py2\":" + json::number(result.py2);
        out += ",\"ok\":" + std::string(result.ok ? "true" : "false");
        out += ",\"picked\":" + std::string(result.picked ? "true" : "false");
        out += ",\"bone\":" + json::integer(result.bone);
        out += ",\"bone_name\":" + json::quote(result.bone_name);
        out += ",\"source\":" + json::quote(result.source);
        out += ",\"t\":";
        out += (result.t >= 0.0f) ? json::number(result.t) : std::string("null");
        out += ",\"candidate_count\":" + json::integer(static_cast<long long>(result.candidates));
        out += ",\"hit_count\":" + json::integer(static_cast<long long>(result.hits));
        out += ",\"candidates\":" + pick_candidates_json(result.pick_detail);
        out += ",\"handle\":" + json::quote(result.handle);
        out += ",\"space\":" + json::quote(result.space);
        out += ",\"constraint\":" + json::quote(result.constraint);
        out += ",\"axis\":" + json::quote(result.axis_name);
        out += ",\"amount\":" + json::number(result.amount);
        out += ",\"snapped\":" + std::string(result.snapped ? "true" : "false");
        out += ",\"transform\":" + gizmo_transform_json(result.transform);
        out += ",\"drag\":{\"pivot\":[" + json::number(result.pivot.x) + "," +
               json::number(result.pivot.y) + "," + json::number(result.pivot.z) + "]";
        out += ",\"basis\":[" + json::number(result.basis.x) + "," + json::number(result.basis.y) + "," +
               json::number(result.basis.z) + "," + json::number(result.basis.w) + "]";
        out += ",\"view_forward\":[" + json::number(result.view_forward.x) + "," +
               json::number(result.view_forward.y) + "," + json::number(result.view_forward.z) + "]";
        out += ",\"start\":" + gizmo_transform_json(result.start_transform);
        out += ",\"snap\":" + json::number(result.snap);
        out += ",\"axis_vector\":[" + json::number(result.axis_vector.x) + "," +
               json::number(result.axis_vector.y) + "," + json::number(result.axis_vector.z) + "]}";
        out += ",\"transform_sha256\":" + json::quote(result.transform_sha256);
        out += ",\"edit\":" + edit_outcome_json(result.edit);
        out += ",\"error\":" + json::quote(result.error);
        out += "}";
    }
    out += "]";
    out += ",\"error\":" + json::quote(run.error);
    out += ",\"violation\":" + json::quote(run.violation);
    out += "}";
    return out;
}

std::string gizmo_run_summary(const GizmoRun &run) {
    std::string out;
    for (const GizmoOpResult &result : run.results) {
        std::string line;
        if (!result.ok) {
            line = log_line(LogLevel::Fail, "gizmo op " + std::to_string(result.index) + " " + result.kind +
                                               ": " + result.error);
        } else if (result.kind == "pick" || (result.kind == "drag" && !result.transform_sha256.empty())) {
            std::string pick_text;
            if (result.picked && !result.source.empty()) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "' via " +
                            result.source + " t=" + float_text(result.t);
            } else if (result.picked) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'";
            } else if (!result.bone_name.empty()) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'";
            } else {
                pick_text = "未命中";
            }
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " " + result.kind +
                                             ": " + pick_text + "（候选 " +
                                             std::to_string(result.candidates) + " 根、命中 " +
                                             std::to_string(result.hits) + " 根）" +
                                             (result.transform_sha256.empty()
                                                  ? std::string()
                                                  : (" transform_sha256=" + result.transform_sha256 +
                                                     " 写回[算子 " + result.edit.operator_name + " found=" +
                                                     (result.edit.operator_found ? "1" : "0") + " status=" +
                                                     result.edit.status + " wrote_edit=" +
                                                     (result.edit.wrote_edit ? "1" : "0") + "]")));
        } else {
            line = log_line(LogLevel::Info, "gizmo op " + std::to_string(result.index) + " " + result.kind +
                                                ": ok");
        }
        if (!out.empty()) out += "\n";
        out += line;
    }
    for (const std::string &log : run.log) {
        if (!out.empty()) out += "\n";
        out += log;
    }
    return out;
}

}  // namespace gui
}  // namespace mmdm
