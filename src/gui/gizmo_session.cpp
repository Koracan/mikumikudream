#include "gui/gizmo_session.h"

#include "eval/ik_pose.h"        // ★ 票 40：ik_bone_label（骨名的点名文本，与算子同一把尺子）
#include "eval/ik_takeover.h"    // ★ 票 40：接管那一半的**唯一**判定/文本（算子核心的那一份）
#include "eval/motion_sampler.h" // ★ 票 40：ik_switch_on（该帧这条 IK 使能吗的唯一实现，票 37/40）
#include "gui/viewport_scene.h"   // 票 34：只是为了 log 里那句人话与 viewport_default_camera 的历史注释
#include "io/json_writer.h"
#include "operators/registry.h"     // log_line（日志前缀的唯一实现）

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

// "键 = 解算空间的局部平移 - 静置局部平移"这条换算**只在这一个定义下**成立（实测踩过：
Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index) {
    const Bone &bone = skeleton.bones[static_cast<std::size_t>(index)];
    Vec3 parent_origin{};
    if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < skeleton.bones.size()) {
        parent_origin = skeleton.bones[static_cast<std::size_t>(bone.parent)].origin;
    }
    return bone.origin - parent_origin;
}

// 唯一正确的换算就是取动画旋转：不做任何乘除，也不引入任何容差。
Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }

// append_translate 不为 0 时**多带一份付与量**，消费方会**再付与一次** ⇒ 双重付与。实测：
// 等价的说法是「再把付与平移减掉」，但按 float32 去减会留下 ~1.5e-8 的残差（实测），
Vec3 key_space_translation(const BonePose &pose) { return pose.anim_translate; }


std::string ik_off_without_graph_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this motion has that IK SWITCHED OFF at this frame (the judgement is motion_sampler.h's "
           "ik_switch_on -- the only implementation of 'is this IK enabled at this frame'), and a bone only "
           "drives its chain while its IK is enabled: the handle moves on screen and the picture does not "
           "(ticket 19's silent no-op). This session also carries NO constraint graph (no --ik-graph), so "
           "'grab the IK bone = take this frame over' is not available here either. NOTHING was written.";
}

// 为什么它是拒绝而不是"写一条旋转键、再照样接管"：MMD 的 IK 由目标点的**位置**驱动（链跟着 IK 骨的
std::string rotate_handle_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to grab the ROTATE handle of " + ik_bone_label(skeleton, bone) + " at frame " +
           std::to_string(frame) + ": MMD's IK is driven by the GOAL POINT's position (the chain follows that "
           "bone's world position), so rotating it moves no link of the chain -- the key would be written and "
           "the picture would not change by one pixel (the silent no-op measured in ticket 19). Move the goal "
           "with the TRANSLATE handle (or key the translation); NOTHING was written.";
}

std::string float_text(float value) { return json::number(value); }

Vec3 world_translation(const Mat4 &matrix) {
    return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]};
}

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

bool parse_vec3_text(const std::string &text, Vec3 *out, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 3) {
        *error = "'" + text + "' 不是三个十进制数（语法：x,y,z）";
        return false;
    }
    if (!parse_float_text(parts[0], &out->x) || !parse_float_text(parts[1], &out->y) ||
        !parse_float_text(parts[2], &out->z)) {
        *error = "'" + text + "' 里有一个不是十进制数（语法：x,y,z）";
        return false;
    }
    return true;
}

bool parse_quat_text(const std::string &text, Quat *out, std::string *error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 4) {
        *error = "'" + text + "' 不是四个十进制数（语法：x,y,z,w —— 四元数，与 VMD 文件里同序）";
        return false;
    }
    if (!parse_float_text(parts[0], &out->x) || !parse_float_text(parts[1], &out->y) ||
        !parse_float_text(parts[2], &out->z) || !parse_float_text(parts[3], &out->w)) {
        *error = "'" + text + "' 里有一个不是十进制数（语法：x,y,z,w）";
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

std::string matrix_json(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += float_text(matrix.m[i]);
    }
    return out;
}

std::string upload_evidence_json(const GizmoUploadEvidence &evidence) {
    std::string out = "{";
    out += "\"attempted\":" + std::string(evidence.attempted ? "true" : "false");
    out += ",\"ok\":" + std::string(evidence.ok ? "true" : "false");
    out += ",\"frame\":" + json::integer(evidence.frame);
    out += ",\"instances\":" + json::integer(static_cast<long long>(evidence.instances));
    out += ",\"fingerprint\":" + json::quote(evidence.fingerprint);
    out += ",\"vertex_bytes\":" + json::integer(static_cast<long long>(evidence.vertex_bytes));
    out += ",\"index_bytes\":" + json::integer(static_cast<long long>(evidence.index_bytes));
    out += ",\"camera_matrix_sha256\":" + json::quote(evidence.camera_matrix_sha256);
    out += ",\"instance0_vertex_sha256\":" + json::quote(evidence.instance0_vertex_sha256);
    out += ",\"instance0_index_sha256\":" + json::quote(evidence.instance0_index_sha256);
    out += ",\"instance0_vertex_count\":" +
           json::integer(static_cast<long long>(evidence.instance0_vertex_count));
    out += ",\"instance0_index_count\":" +
           json::integer(static_cast<long long>(evidence.instance0_index_count));
    out += ",\"instance0_transform\":" + json::quote(evidence.instance0_transform);
    out += ",\"error\":" + json::quote(evidence.error);
    out += "}";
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
    if (parts[0] == "keypose") {
        if (parts.size() != 3) {
            *error = "keypose 的语法是 keypose:<骨名>:<帧>（按 ':' 切成 3 段，拿到 " +
                     std::to_string(parts.size()) + " 段；骨名里不能有 ':'）";
            return false;
        }
        op->kind = GizmoOp::Kind::KeyPose;
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame)) {
            *error = "'" + parts[2] + "' 不是整数帧号（语法：keypose:<骨名>:<帧>）";
            return false;
        }
        return true;
    }
    if (parts[0] == "hit") {
        if (parts.size() != 3) {
            *error = "hit 的语法是 hit:<mode>:<x>,<y>（按 ':' 切成 3 段，拿到 " +
                     std::to_string(parts.size()) + " 段；mode=" + gizmo_handle_mode_list() +
                     "；像素里不能有 ':'）";
            return false;
        }
        op->kind = GizmoOp::Kind::Hit;
        if (!parse_gizmo_handle_mode(parts[1], &op->mode)) {
            *error = "认不出来的手柄模式 '" + parts[1] + "'（只认 " + gizmo_handle_mode_list() + "）";
            return false;
        }
        return parse_pixel(parts[2], &op->px, &op->py, error);
    }
    if (parts[0] == "grab") {
        if (parts.size() != 7) {
            *error = "grab 的语法是 grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>"
                     "（按 ':' 切成 7 段，拿到 " + std::to_string(parts.size()) + " 段；mode=" +
                     gizmo_handle_mode_list() + "；space=world|local；constraint=axis|plane|view；"
                     "snap=0 表示不吸附）";
            return false;
        }
        op->kind = GizmoOp::Kind::Grab;
        if (!parse_gizmo_handle_mode(parts[1], &op->mode)) {
            *error = "认不出来的手柄模式 '" + parts[1] + "'（只认 " + gizmo_handle_mode_list() + "）";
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
            *error = "grab 的两对像素有问题：" + why;
            return false;
        }
        return true;
    }
    if (parts[0] == "scrub") {
        if (parts.size() != 2) {
            *error = "scrub 的语法是 scrub:<帧>（拿到 " + std::to_string(parts.size() - 1) + " 段）";
            return false;
        }
        op->kind = GizmoOp::Kind::Scrub;
        if (!parse_int_text(parts[1], &op->edit_frame) || op->edit_frame < 0) {
            *error = "scrub 的帧号 '" + parts[1] + "' 不是非负十进制整数";
            return false;
        }
        return true;
    }
    if (parts[0] == "setkey") {
        if (parts.size() != 5) {
            *error = "setkey 的语法是 setkey:<骨名>:<帧>:<tx,ty,tz>:<rx,ry,rz,rw>（按 ':' 切成 5 段，拿到 " +
                     std::to_string(parts.size()) + " 段；骨名里不能有 ':'；四元数与 VMD 文件里同序）";
            return false;
        }
        op->kind = GizmoOp::Kind::SetKey;
        if (parts[1].empty()) {
            *error = "setkey 的骨名是空的";
            return false;
        }
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame) || op->edit_frame < 0) {
            *error = "setkey 的帧号 '" + parts[2] + "' 不是非负十进制整数";
            return false;
        }
        if (!parse_vec3_text(parts[3], &op->edit_transform.translate, error)) return false;
        if (!parse_quat_text(parts[4], &op->edit_transform.rotate, error)) return false;
        return true;
    }
    if (parts[0] == "delkey") {
        if (parts.size() != 3) {
            *error = "delkey 的语法是 delkey:<骨名>:<帧>（按 ':' 切成 3 段，拿到 " + std::to_string(parts.size()) +
                     " 段）";
            return false;
        }
        op->kind = GizmoOp::Kind::DeleteKey;
        if (parts[1].empty()) {
            *error = "delkey 的骨名是空的";
            return false;
        }
        op->edit_bone = parts[1];
        if (!parse_int_text(parts[2], &op->edit_frame) || op->edit_frame < 0) {
            *error = "delkey 的帧号 '" + parts[2] + "' 不是非负十进制整数";
            return false;
        }
        return true;
    }
    if (parts[0] == "undo" || parts[0] == "redo") {
        if (parts.size() != 1) {
            *error = parts[0] + " 没有参数（拿到 " + std::to_string(parts.size() - 1) +
                     " 段）；它撤销/重做的是**上一条手势**（一次手势 = 一步），没有可指定别的东西";
            return false;
        }
        op->kind = (parts[0] == "undo") ? GizmoOp::Kind::Undo : GizmoOp::Kind::Redo;
        return true;
    }
    *error = "认不出来的 op '" + parts[0] +
             "'（只认 pick / select / drag / hit / grab / scrub / setkey / delkey / keypose / undo / redo）";
    return false;
}

GizmoSession::GizmoSession() = default;
GizmoSession::~GizmoSession() = default;

void GizmoSession::note(const std::string &line) { log_.push_back(line); }

void GizmoSession::drain_timeline_log() {
    const std::vector<std::string> &lines = timeline().log();
    for (std::size_t i = timeline_log_seen_; i < lines.size(); i++) note(lines[i]);
    timeline_log_seen_ = lines.size();
}

bool GizmoSession::validate_request(const GizmoSessionRequest &request, bool require_ops, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    if (request.model_path.empty()) {
        return fail("需要 --model <pmx>：拾取的是求值器算出来的骨架世界位置与蒙皮顶点，没有模型就没有它们");
    }
    if (request.width <= 0 || request.height <= 0) {
        return fail("--viewport-size 的宽高都必须 > 0（拿到 " + std::to_string(request.width) + "x" +
                    std::to_string(request.height) + "）");
    }
    if (!(request.radius > 0.0f)) {
        return fail("--gizmo-radius 必须 > 0（拿到 " + float_text(request.radius) + "）");
    }
    if (require_ops && request.ops.empty()) {
        return fail("一个 --gizmo-op 都没给：拾取/拖拽要跑什么，得说出来（语法见 --help）");
    }
    return true;
}

void GizmoSession::release_session() {
    timeline_ = nullptr;
    selection_ = GizmoSelection{};
    evaluated_frame_ = -1;
    dragging_ = false;
    drag_armed_ = false;
    grab_armed_ = false;
}

void GizmoSession::set_viewport_size(int width, int height) {
    request_.width = width > 0 ? width : 0;
    request_.height = height > 0 ? height : 0;
}

void GizmoSession::adopt(TimelineSession &session, const GizmoSessionRequest &request) {
    request_ = request;
    timeline_ = &session;
    log_.clear();
    timeline_log_seen_ = 0;
    selection_ = GizmoSelection{};
    evaluated_frame_ = -1;
    dragging_ = false;
    drag_armed_ = false;
    grab_armed_ = false;
    for (const std::string &line : timeline().meta().log) note(line);

    const SessionCamera first_frame = camera_view();
    note("[INFO] gizmo: model '" + timeline().meta().model_name + "', frames " +
         std::to_string(timeline().meta().start_frame) + ".." + std::to_string(timeline().meta().end_frame) +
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
    if (timeline().has_ik_graph()) {
        note("[INFO] gizmo: 本会话持有**约束图**：" + std::to_string(ik_graph_constraints()) + " 条约束 / " +
             std::to_string(ik_graph_taken_over()) + " 帧接管、文本 sha256=" + ik_graph_sha256() +
             "（ADR-0011 的补记：与 Scene 同级、不进 Scene、不进编辑请求；唯一的写者是算子 " +
             std::string(kTakeoverOperatorName) + " 的交互入口 —— 标记与按记录恢复都在那一个算子里）");
    } else {
        note("[INFO] gizmo: 本会话**没有**约束图（没有 --ik-graph）⇒ 摘要的图那一格是点名的 " +
             timeline().edit_graph_slot() + "，而\"抓 IK 骨 = 接管一帧\"这条手势在这里不成立"
             "（会点名说清楚）；但\"这一帧这条 IK 关着\"的**点名拒绝**与图无关 —— 它是模型的事实"
             "（BoneIk + ik_switch_on）");
    }
    note("[INFO] gizmo: 写回只走算子 '" + std::string(kEditOperatorSetName) + "' / '" +
         std::string(kEditOperatorDeleteName) +
         "'（唯一的写回缝，gui/edit_seam.h；票 33 起走票 32 的 invoke 入口 —— 会话那份 Scene 借用给算子，"
         "产物由会话自己按 eval/vmd_draft.h 的唯一编码器写）；GUI 侧没有第二条改数据的路");
    note("[INFO] gizmo: 会话归一（票 03）：本类**借用**调用方那一份 TimelineSession（唯一的一份 Scene），"
         "edit_digest=" + timeline().edit_digest() +
         "；本类自己**不开**第二份会话（判据：拖一次之后 timeline().edit_digest() 与窗口结论里的 digest "
         "逐字相同；再自建一份 ⇒ 那条当场红）");
}

TimelineRequest timeline_request_of(const GizmoSessionRequest &request) {
    TimelineRequest timeline;
    timeline.model_path = request.model_path;
    timeline.motion_path = request.motion_path;
    timeline.start_frame = request.start_frame;
    timeline.end_frame = request.end_frame;
    timeline.profile = request.profile;
    timeline.substeps = request.substeps;
    timeline.frame_cache = true;
    timeline.ik_graph_path = request.ik_graph_path;   // ★ 票 40：会话持有的约束图（可空）★
    return timeline;
}

bool open_own_gizmo_session(TimelineSession &timeline, GizmoSession &session,
                            const GizmoSessionRequest &request, std::string *error) {
    if (!GizmoSession::validate_request(request, /*require_ops=*/true, error)) return false;
    std::string timeline_error;
    if (!timeline.open(timeline_request_of(request), &timeline_error)) {
        if (error != nullptr) *error = "开不了求值会话：" + timeline_error;
        return false;
    }
    session.adopt(timeline, request);
    return true;
}

bool GizmoSession::open(TimelineSession &session, const GizmoSessionRequest &request, std::string *error) {
    if (!validate_request(request, /*require_ops=*/true, error)) return false;
    adopt(session, request);
    return true;
}

bool GizmoSession::evaluate_at(int frame, std::string *error) {
    if (evaluated_frame_ == frame) return true;
    timeline().go_to(static_cast<FrameIndex>(frame));
    if (!timeline().last_error().empty()) {
        if (error != nullptr) *error = timeline().last_error();
        return false;
    }
    evaluated_frame_ = frame;
    return true;
}

bool GizmoSession::ensure_frame(std::string *error) { return evaluate_at(request_.frame, error); }

SessionCamera GizmoSession::camera_view() const {
    return timeline().camera_at(static_cast<FrameIndex>(request_.frame));
}

CameraParameters GizmoSession::camera() const { return camera_view().camera; }
std::string GizmoSession::camera_source() const { return camera_view().source; }
bool GizmoSession::camera_from_track() const { return camera_view().from_track; }

GizmoSession::BonePixelProjection GizmoSession::project_bone_pixel(int bone) {
    BonePixelProjection out;
    out.bone = bone;
    if (timeline_ == nullptr) {
        out.error = "[FAIL] 骨像素：本会话还没有借到时间轴会话（先装载）—— 没有求值结果就没有世界位置";
        return out;
    }
    std::string error;
    if (!ensure_frame(&error)) {
        out.error = "[FAIL] 骨像素：这一帧求值不出来：" + error;
        return out;
    }
    if (request_.width <= 0 || request_.height <= 0) {
        out.error = "[FAIL] 骨像素：拾取/投影用的像素是 " + std::to_string(request_.width) + "x" +
                    std::to_string(request_.height) + "（宽高都要 > 0）—— 没有像素就没有投影"
                    "（票 07：窗口那条路唯一的来源是视口控件自己的 width()/height()）";
        return out;
    }
    const Scene &scene = timeline().scene();
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (scene.models.empty() || results.empty()) {
        out.error = "[FAIL] 骨像素：会话里没有模型 / 求值器没有结果";
        return out;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= results[0].bones.size() ||
        static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        out.error = "[FAIL] 骨像素：骨下标 " + std::to_string(bone) + " 越界（这个模型有 " +
                    std::to_string(skeleton.bones.size()) + " 根骨）";
        return out;
    }
    const SessionCamera view = camera_view();
    out.frame = request_.frame;
    out.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    out.width = request_.width;
    out.height = request_.height;
    out.camera_source = view.source;
    out.matrices = camera_view_projection(view.camera, viewport_aspect());
    out.camera_matrix_sha256 = session_camera_matrix_sha256(view.camera, viewport_aspect());
    out.world = world_translation(results[0].bones[static_cast<std::size_t>(bone)].world);
    if (!project_world_to_pixel(out.matrices.view, out.matrices.projection, out.width, out.height,
                                out.world, &out.pixel, &error)) {
        out.error = "[FAIL] 骨像素：投影不出来：" + error;
        return out;
    }
    out.look_at = view.camera.look_at;
    if (!project_world_to_pixel(out.matrices.view, out.matrices.projection, out.width, out.height,
                                out.look_at, &out.look_at_pixel, &error)) {
        out.error = "[FAIL] 骨像素：注视点投影不出来：" + error;
        return out;
    }
    out.ok = true;
    return out;
}

bool GizmoSession::pixel_ray(float px, float py, Ray *out, std::string *error) const {
    if (request_.width <= 0 || request_.height <= 0) {
        if (error != nullptr) {
            *error = "[FAIL] gizmo: 拾取用的像素是 " + std::to_string(request_.width) + "x" +
                     std::to_string(request_.height) + "（宽高都要 > 0）—— 没有像素就没有射线。"
                     "窗口那条路唯一的来源是**视口控件自己的 width()/height()**"
                     "（MainWindow::sync_viewport_size() 在每条命令之前交进来，装配与拾取用同一对；"
                     "票 07 撤掉了票 01 那个 1280x800 常数）。";
        }
        return false;
    }
    const float aspect = viewport_aspect();
    const CameraParameters camera = camera_view().camera;   // 现算一份（存下来就是第二份相机）
    if (!viewport_pixel_ray(camera, aspect, request_.width, request_.height, px, py, out, error)) {
        if (error != nullptr) *error = "[FAIL] gizmo: 建不出像素 (" + float_text(px) + ", " +
                                       float_text(py) + ") 的射线：" + *error;
        return false;
    }
    return true;
}

mmdm::BoneSelection GizmoSession::selection_view() const {
    mmdm::BoneSelection view;
    view.model = selection_.model;
    view.bones = selection_.bones;
    return view;
}

GizmoSession::TakeoverSubject GizmoSession::takeover_subject_of(const std::string &bone_name, int frame) const {
    TakeoverSubject subject;
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) return subject;
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(bone_name);
    if (bone < 0) return subject;
    subject.ik_bone = bone;
    subject.is_ik_bone = skeleton.bones[static_cast<std::size_t>(bone)].ik.enabled;
    if (!subject.is_ik_bone) return subject;
    MotionSampler sampler(scene.models[0]);
    SampledMotion sampled;
    sampled.resize(scene.models[0]);
    sampler.sample(static_cast<FrameIndex>(frame), sampled);
    subject.ik_on_at_frame = ik_switch_on(sampled, bone);
    if (timeline().has_ik_graph()) {
        std::size_t constraint = 0;
        BoneIndex resolved = -1;
        std::string error;
        if (ik_takeover_resolve_subject(timeline().ik_graph(), skeleton, bone_name, constraint, resolved, error)) {
            subject.is_graph_chain = true;
            subject.constraint = constraint;
            subject.chain_token = bone_name;   // 用脚本/用户给的那把尺子（骨名）当 --chain
        }
    }
    if (!subject.ik_on_at_frame) {
        subject.ik_off_message =
            subject.is_graph_chain
                ? ik_takeover_ik_off_message(skeleton, timeline().ik_graph(), subject.constraint, bone, static_cast<FrameIndex>(frame))
                : ik_off_without_graph_text(skeleton, bone, static_cast<FrameIndex>(frame));
    }
    return subject;
}

void GizmoSession::refuse_takeover(GizmoOpResult &result, const std::string &why) {
    result.graph_sha_before = timeline().ik_graph_sha256();
    result.graph_sha_after = result.graph_sha_before;
    result.graph_slot_before = timeline().edit_graph_slot();
    result.graph_slot_after = result.graph_slot_before;
    result.takeover_refused = true;
    result.takeover_problem = why;
    result.ok = false;
    result.error = "[FAIL] " + why;
    note("[WARN] gizmo: " + why);
}

void GizmoSession::run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame,
                                   const mmdm::BoneSelection &view) {
    result.takeover_attempted = true;
    result.takeover_chain = subject.chain_token;
    result.graph_sha_before = timeline().ik_graph_sha256();
    result.graph_slot_before = timeline().edit_graph_slot();
    IkTakeoverRequest request;
    request.chain = subject.chain_token;
    request.frame = frame;
    result.takeover = apply_takeover_request(timeline(), request, &view);
    result.graph_sha_after = timeline().ik_graph_sha256();
    result.graph_slot_after = timeline().edit_graph_slot();
    note("[INFO] gizmo: 接管那一半 bone '" + result.bone_name + "' chain='" + subject.chain_token + "' frame=" +
         std::to_string(frame) + "；算子 '" + result.takeover.operator_name + "' found=" +
         (result.takeover.operator_found ? "1" : "0") + " status=" + result.takeover.status + " wrote_edit=" +
         (result.takeover.wrote_edit ? "1" : "0") + "；图文本 sha256 " +
         (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) + " -> " +
         (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) +
         "（接管帧数 " + std::to_string(timeline().has_ik_graph() ? timeline().ik_graph().takeover.size() : 0) +
         "；摘要那一格 " +
         result.graph_slot_before + " -> " + result.graph_slot_after + "）");
    for (const std::string &line : split(result.takeover.log, '\n')) {
        if (!line.empty()) note(line);
    }
    if (!result.takeover.ok) {
        result.ok = false;
        result.error = "[FAIL] gizmo: 图那一半没做成（接管标记）：" + result.takeover.problem;
        note(result.error);
    }
}

std::string GizmoSession::pose_fingerprint_at(int frame, int bone, std::string *bone_world) {
    const TimelineFrameSample &sample = timeline().go_to(static_cast<FrameIndex>(frame));
    if (bone_world != nullptr) {
        Mat4 world = Mat4{};
        const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
        if (!results.empty() && bone >= 0 &&
            static_cast<std::size_t>(bone) < results[0].bones.size()) {
            world = results[0].bones[static_cast<std::size_t>(bone)].world;
        }
        *bone_world = matrix_json(world);
    }
    return sample.frames.pose_sha256;
}

void GizmoSession::fill_range_after_edit(GizmoOpResult &result) {
    const auto finish_upload = [&]() {
        result.upload_after = upload_evidence(result.frame, request_.width, request_.height);
        result.upload_changed = (result.upload_before.ok && result.upload_after.ok &&
                                 !result.upload_before.fingerprint.empty() &&
                                 result.upload_before.fingerprint != result.upload_after.fingerprint);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            note("[FAIL] gizmo: 编辑之后装配不出「要上传的那批字节」：" + result.upload_after.error);
            return;
        }
        note("[INFO] gizmo: 上传的那批字节 frame=" + std::to_string(result.upload_after.frame) + " sha256=" +
             result.upload_before.fingerprint + " -> " + result.upload_after.fingerprint + " 变了=" +
             (result.upload_changed ? "true" : "false") + "（实例 0 顶点 sha256=" +
             result.upload_before.instance0_vertex_sha256 + " -> " +
             result.upload_after.instance0_vertex_sha256 + "；" +
             std::to_string(result.upload_after.vertex_bytes) + " 字节顶点 + " +
             std::to_string(result.upload_after.index_bytes) + " 字节索引）");
    };
    const bool wrote = result.edit.wrote_edit || (result.takeover_attempted && result.takeover.wrote_edit);
    if (!wrote) {   // no-op：什么都没改，没有要重算的东西（也不许假装重算过）
        finish_upload();
        return;
    }
    const MotionRange range = timeline().refresh_after_edit();
    result.range_recomputed = true;
    result.max_frame_before = static_cast<int>(range.max_frame_before);
    result.max_frame_after = static_cast<int>(range.max_frame_after);
    result.timeline_end_before = static_cast<int>(range.timeline_end_before);
    result.timeline_end_after = static_cast<int>(range.timeline_end_after);
    result.cache_entries_dropped = range.cache_entries_dropped;
    result.stale_max_frame_before = range.stale_before;
    result.stale_max_frame_after = range.stale_after;
    evaluated_frame_ = -1;   // 编辑换了动作 ⇒ 本会话"这一帧求过值了"这个判断也作废（下一步必须重求）
    const int frame = result.frame;
    result.pose_after_sha256 = pose_fingerprint_at(frame, result.bone, &result.bone_world_after);
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    note("[INFO] gizmo: 编辑可见 frame=" + std::to_string(frame) + " bone #" + std::to_string(result.bone) +
         " '" + result.bone_name + "' world=(" + result.bone_world_before + ") -> (" + result.bone_world_after +
         ") pose_sha256=" + result.pose_before_sha256 + " -> " + result.pose_after_sha256 +
         " pose_changed=" + (result.pose_changed ? "true" : "false") +
         "；范围 max_frame " + std::to_string(result.max_frame_before) + " -> " +
         std::to_string(result.max_frame_after) + "、时间轴末帧 " + std::to_string(result.timeline_end_before) +
         " -> " + std::to_string(result.timeline_end_after) + "（帧缓存失效 " +
         std::to_string(result.cache_entries_dropped) + " 条）");
    finish_upload();
}

ViewportScene GizmoSession::assemble_upload_scene(int frame, int width, int height, std::string *error) {
    ViewportScene scene;
    scene.frame = frame;
    std::string eval_error;
    if (!evaluate_at(frame, &eval_error)) {
        scene.error = eval_error;
        if (error != nullptr) *error = eval_error;
        return scene;
    }
    SessionSceneRequest request;
    request.frame = frame;
    request.width = width;
    request.height = height;
    scene = build_viewport_scene_from_session(request, timeline());
    for (const std::string &line : scene.log) note(line);
    if (!scene.ok && error != nullptr) *error = scene.error;
    return scene;
}

GizmoUploadEvidence GizmoSession::upload_evidence(int frame, int width, int height) {
    const ViewportScene scene = assemble_upload_scene(frame, width, height, nullptr);
    return upload_evidence_of(scene);
}

void GizmoSession::capture_upload_before(GizmoOpResult &result) {
    result.upload_before = upload_evidence(result.frame, request_.width, request_.height);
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
    if (!drag_armed_) return result;   // 只是拾取（票面第 1 条）

    if (selection_.bones.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: 像素 (" + float_text(px) + ", " + float_text(py) +
                       ") 下没有可拾取的骨（候选 " + std::to_string(pick.pickable_count) + " 根、命中 " +
                       std::to_string(pick.hit_count) + " 根）：拖拽要先拾取骨骼（票面第 1 条）。";
        return result;
    }

    if (!begin_drag(drag_spec_, ray, &result)) return result;
    result.ok = true;
    return result;
}

bool GizmoSession::begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr) return false;
    if (selection_.bones.empty()) {
        result->error = "[FAIL] gizmo: begin_drag 时没有选中的骨（状态机错位）";
        return false;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result->error = "[FAIL] gizmo: 会话里没有模型实例";
        return false;
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (results.empty()) {
        result->error = "[FAIL] gizmo: 求值器还没有结果（这一帧没求值过）";
        return false;
    }
    const std::vector<ModelEvaluation> &eval = results;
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
    result->pivot = drag_request_.pivot;
    result->basis = drag_request_.basis;
    result->view_forward = drag_request_.view_forward;
    result->start_transform = drag_start_;
    result->snap = drag_request_.snap;
    result->transform = transform_;
    result->transform_sha256 = gizmo_transform_sha256(transform_);
    result->axis_name = gizmo_handle_name(drag_request_.handle);
    note("[INFO] gizmo: 拖拽开始 bone #" + std::to_string(selected) + " '" + result->bone_name +
         "' handle=" + gizmo_handle_name(drag_request_.handle) + " space=" +
         gizmo_space_name(drag_request_.space) + " constraint=" +
         gizmo_constraint_name(drag_request_.constraint) + " pivot=(" + vec3_values_to_text(drag_request_.pivot) +
         ") 起始变换 translate=(" + vec3_values_to_text(drag_start_.translate) + ") rotate=(" +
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
        failed.error = "[FAIL] gizmo: 手柄命中用的像素是 " + std::to_string(request_.width) + "x" +
                       std::to_string(request_.height) + "（宽高都要 > 0）—— 没有像素就没有屏幕几何；"
                       "窗口那条路唯一的来源是视口控件自己的 width()/height()（票 07）。";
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
        hit.error = "[FAIL] gizmo hit: 还没有选中任何骨 —— 手柄的原点就是那根骨的世界位置，"
                    "先 pick/select 一根骨再来抓手柄（没有骨就没有「点的是哪一根」）";
        return fail(hit);
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (results.empty()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: 求值器还没有结果（这一帧没求值过）";
        return fail(hit);
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: 会话里没有模型实例";
        return fail(hit);
    }
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (static_cast<std::size_t>(selected) >= results[0].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        GizmoHandleHit hit;
        hit.error = "[FAIL] gizmo hit: 选中的骨下标 " + std::to_string(selected) + " 越界";
        return fail(hit);
    }
    request.pivot = world_translation(results[0].bones[static_cast<std::size_t>(selected)].world);
    if (grab_spec_.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < results[0].bones.size()) {
            request.basis = quat_normalize(
                quat_from_mat4(results[0].bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    std::string injection_warning;
    if (gizmo_hit_injection_active(&injection_warning)) note(injection_warning);
    const GizmoHandleHit hit = gizmo_hit_handle(request, px, py);
    if (!hit.ok) return fail(hit);
    note("[INFO] gizmo hit: mode=" + std::string(gizmo_handle_mode_name(mode)) + " 像素 (" + float_text(px) + ", " +
         float_text(py) + ") 骨 #" + std::to_string(selected) + " '" + skeleton.bones[static_cast<std::size_t>(selected)].name +
         "' 枢轴=" + vec3_values_to_text(request.pivot) + " -> " +
         (hit.hit ? ("抓住 " + hit.handle_name + "（距 " + float_text(hit.distance) + " 像素，容差 " +
                     float_text(hit.tolerance_pixels) + "）")
                  : ("**没抓住任何手柄**（最近 " +
                     (hit.winner_index >= 0 ? (hit.candidates[static_cast<std::size_t>(hit.winner_index)].name +
                                               " 距 " + float_text(hit.distance) + " 像素 > 容差 " +
                                               float_text(hit.tolerance_pixels) + " 像素")
                                            : std::string("—— 没有候选")) + "）")) +
         "；候选 " + std::to_string(hit.candidates.size()) + " 根（退化退场 " +
         std::to_string(hit.degenerate_count) + " 根）");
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
            spec.handle = hit.handle;   // ★ 手柄由**屏幕空间命中**决定 ★（不是 UI/脚本点名）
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
    EditGesture gesture(timeline().undo_stack(), "drag-release");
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
    const Scene &scene = timeline().scene();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const std::string bone_name = skeleton.bones[static_cast<std::size_t>(selected)].name;

    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.bone = selected;
    result.bone_name = bone_name;
    result.frame = request_.frame;
    result.pose_before_sha256 = pose_fingerprint_at(request_.frame, selected, &result.bone_world_before);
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
        note("[INFO] gizmo: 这一抓是**模型自带 IK 骨**（'" + bone_name +
             "'），但本会话的图里没有这条链 ⇒ 只写键、不落接管标记（没有图就没有「接管」这件事；"
             "--ik-graph 是那张图的入口）");
    }
    fill_range_after_edit(result);
    result.amount = move_amount_;
    result.snapped = move_snapped_;
    result.axis_name = move_axis_name_;
    result.axis_vector = move_axis_vector_;
    result.ok = !drag_violated_ && result.edit.ok && (result.takeover_attempted ? result.takeover.ok : true);
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    note("[INFO] gizmo: 拖拽收尾 bone #" + std::to_string(selected) + " '" + bone_name +
         "' transform_sha256=" + result.transform_sha256 + "；写回缝：算子 '" +
         result.edit.operator_name + "' found=" + (result.edit.operator_found ? "1" : "0") +
         " status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
         " 产物 " + std::to_string(result.edit.product_bytes) + " 字节 sha256=" + result.edit.product_sha256 +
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
        std::string error;
        if (!ensure_frame(&error)) {
            result.error = error;
            return result;
        }
        const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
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
    note("[INFO] gizmo: 擦洗到第 " + std::to_string(op.edit_frame) + " 帧 pose_sha256=" +
         result.pose_after_sha256 + "（动作末帧 " + std::to_string(timeline().motion_end()) +
         "、时间轴末帧 " + std::to_string(timeline().timeline_end()) + "）");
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
        note("[INFO] gizmo: " + std::string(redo ? "重做" : "撤销") + "之前取不到第 " +
             std::to_string(target_frame) + " 帧（" + error +
             "）—— 撤销前那一份姿态留空（那正是这一步要修的事），撤销之后再取");
    } else {
        if (subject.present && !subject.bone.empty() && !timeline().scene().models.empty()) {
            const BoneIndex bone = timeline().scene().models[0].skeleton.find(subject.bone);
            result.bone = static_cast<int>(bone);
            result.bone_name = subject.bone;
            if (bone >= 0) {
                result.pose_before_sha256 =
                    pose_fingerprint_at(target_frame, result.bone, &result.bone_world_before);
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
    result.undo_digest_before = outcome.digest_before;
    result.undo_digest_after = outcome.digest_after;
    result.restore_problem = outcome.restore_problem;
    result.undo_product_bytes = outcome.product_bytes;
    result.undo_product_sha256 = outcome.product_sha256;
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
        note(std::string("[FAIL] gizmo: ") + (redo ? "重做" : "撤销") + "没做成：" + outcome.problem);
        return result;
    }

    evaluated_frame_ = -1;
    if (result.bone >= 0) {
        result.pose_after_sha256 = pose_fingerprint_at(target_frame, result.bone, &result.bone_world_after);
    }
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    note(std::string("[INFO] gizmo: ") + (redo ? "重做" : "撤销") + " '" + outcome.label + "'（" +
         std::to_string(outcome.deltas) + " 条 delta）: 摘要 " + outcome.digest_before + " -> " +
         outcome.digest_after + "；范围 max_frame " + std::to_string(outcome.range.max_frame_before) + " -> " +
         std::to_string(outcome.range.max_frame_after) + "、时间轴末帧 " +
         std::to_string(outcome.range.timeline_end_before) + " -> " +
         std::to_string(outcome.range.timeline_end_after) + "（一条 refresh_after_edit，含 world_frame_=-1）；"
         "栈 depth " + std::to_string(outcome.depth_before) + " -> " + std::to_string(outcome.depth_after) +
         "、cursor " + std::to_string(outcome.cursor_before) + " -> " + std::to_string(outcome.cursor_after) +
         "；可见 " + std::to_string(target_frame) + " 帧 pose " + result.pose_before_sha256 + " -> " +
         result.pose_after_sha256 + " 变了=" + (result.pose_changed ? "true" : "false") + "；产品 " +
         std::to_string(outcome.product_bytes) + " 字节 sha256=" + outcome.product_sha256 +
         "；图那一半 " + (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) +
         " -> " + (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) +
         "（经算子恢复=" + (result.graph_restored ? "true" : "false") +
         (result.graph_problem.empty() ? std::string() : ("，点名：" + result.graph_problem)) + "）");
    result.ok = true;
    const auto finish_upload = [&]() {
        result.upload_after = upload_evidence(target_frame, request_.width, request_.height);
        result.upload_changed = (result.upload_before.ok && result.upload_after.ok &&
                                 !result.upload_before.fingerprint.empty() &&
                                 result.upload_before.fingerprint != result.upload_after.fingerprint);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            note("[FAIL] gizmo: 撤销之后装配不出「要上传的那批字节」：" + result.upload_after.error);
            return;
        }
        note("[INFO] gizmo: 上传的那批字节 frame=" + std::to_string(result.upload_after.frame) + " sha256=" +
             result.upload_before.fingerprint + " -> " + result.upload_after.fingerprint + " 变了=" +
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
        result.error = "[FAIL] gizmo: 会话里没有模型实例";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: 编辑点名的骨 '" + op.edit_bone + "' 不在模型里（这个模型有 " +
                       std::to_string(skeleton.bones.size()) + " 根骨）";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    result.pose_before_sha256 = pose_fingerprint_at(op.edit_frame, result.bone, &result.bone_world_before);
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
        note("[INFO] gizmo: 这一次写键落在**模型自带 IK 骨**（'" + op.edit_bone +
             "'）上，但本会话的图里没有这条链 ⇒ 只写键、不落接管标记（没有图就没有「接管」这件事）");
    }
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed &&
                (result.takeover_attempted ? result.takeover.ok : true);
    // 只念 edit.problem 会让 rc 停在 0（实测踩过：绕开算子改图的那一跑 rc=0、只有 violation）。
    if (result.ok) {
        result.error.clear();
    } else if (result.takeover_attempted && !result.takeover.ok) {
        result.error = "[FAIL] gizmo: 图那一半没做成（接管标记）：" + result.takeover.problem;
    } else {
        result.error = result.edit.problem;
    }
    note(std::string("[INFO] gizmo: ") + (removing ? "删键" : "写键") + " bone #" +
         std::to_string(result.bone) + " '" + result.bone_name + "' frame=" + std::to_string(op.edit_frame) +
         "；写回缝：算子 '" + result.edit.operator_name + "' found=" +
         (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0") + " 产物 " + std::to_string(result.edit.product_bytes) +
         " 字节 sha256=" + result.edit.product_sha256);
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
        result.error = "[FAIL] gizmo: 会话里没有模型实例";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: keypose 点名的骨 '" + op.edit_bone + "' 不在模型里（这个模型有 " +
                       std::to_string(skeleton.bones.size()) + " 根骨）";
        return result;
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        result.error = "[FAIL] gizmo: keypose 取不到第 " + std::to_string(op.edit_frame) + " 帧的求值结果";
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
    key_space.translate = key_space_translation(pose);   // 票 38：平移的键空间值（带付与量是错的）
    key_space.rotate = key_space_rotation(pose);         // 票 19：旋转的键空间值
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);

    result.pose_before_sha256 = pose_fingerprint_at(op.edit_frame, result.bone, &result.bone_world_before);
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
         std::to_string(op.edit_frame) + " 看见的姿态 translate=(" +
         vec3_values_to_text(pose.translate) + ") -> 键空间的数 (" + vec3_values_to_text(key_space.translate) +
         ")" + "（骨原点 (" + vec3_values_to_text(selected_bone.origin) + ")，静置局部平移 (" +
         vec3_values_to_text(rest_local_translation(skeleton, bone)) +
         ")，票 38 起键空间取的是动画平移；写回缝：" +
         "算子 '" + result.edit.operator_name + "' status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0") + " 产物 " + std::to_string(result.edit.product_bytes) +
         " 字节 sha256=" + result.edit.product_sha256);
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty()) note(line);
    }
    return result;
}

const std::vector<PoseComponent> &pose_components() {
    static const std::vector<PoseComponent> components = {
        {"px", "位置 X（键空间：VMD 键里的那三个数之一）", false},
        {"py", "位置 Y", false},
        {"pz", "位置 Z", false},
        {"rx", "旋转四元数 X", true},
        {"ry", "旋转四元数 Y", true},
        {"rz", "旋转四元数 Z", true},
        {"rw", "旋转四元数 W", true},
    };
    return components;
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
    if (timeline_ == nullptr) return fail("[FAIL] gizmo: 还没有会话 —— 位姿是求值器算出来的");
    std::string why;
    if (!evaluate_at(frame, &why)) return fail(why);
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) return fail("[FAIL] gizmo: 会话里没有模型实例");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        return fail("[FAIL] gizmo: 骨下标 " + std::to_string(bone) + " 越界（这个模型有 " +
                    std::to_string(skeleton.bones.size()) + " 根骨）");
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: 取不到第 " + std::to_string(frame) + " 帧的求值结果");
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
    if (timeline_ == nullptr) return fail("[FAIL] gizmo: 还没有会话 —— 改数要写进一份动作里");
    const std::vector<PoseComponent> &components = pose_components();
    int slot = -1;
    for (std::size_t i = 0; i < components.size(); i++) {
        if (request.component == components[i].name) {
            slot = static_cast<int>(i);
            break;
        }
    }
    if (slot < 0) {
        std::string names;
        for (const PoseComponent &component : components) {
            if (!names.empty()) names += " / ";
            names += component.name;
        }
        return fail("[FAIL] gizmo: 分量名 '" + request.component + "' 认不出来（只认 " + names + "）");
    }
    EditGesture gesture(timeline().undo_stack(), "panel-edit");
    std::string error;
    if (!evaluate_at(request.frame, &error)) return fail(error);
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) return fail("[FAIL] gizmo: 会话里没有模型实例");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(request.bone_name);
    if (bone < 0) {
        return fail("[FAIL] gizmo: 改数点名的骨 '" + request.bone_name + "' 不在模型里（这个模型有 " +
                    std::to_string(skeleton.bones.size()) + " 根骨）");
    }
    const std::vector<ModelEvaluation> &results = timeline().evaluator().results();
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: 取不到第 " + std::to_string(request.frame) + " 帧的求值结果");
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = request.bone_name;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space{key_space_translation(pose), key_space_rotation(pose)};
    if (slot < 3) {
        float *value = &key_space.translate.x;
        value[slot] = static_cast<float>(request.value);
    } else {
        float *value = &key_space.rotate.x;
        value[slot - 3] = static_cast<float>(request.value);
    }
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);
    result.pose_before_sha256 = pose_fingerprint_at(request.frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = request.frame;
    edit.bone = result.bone;
    edit.bone_name = request.bone_name;
    edit.transform = key_space;
    edit.has_translation = !components[static_cast<std::size_t>(slot)].rotation;
    edit.has_rotation = components[static_cast<std::size_t>(slot)].rotation;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);
    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: 面板改数 bone #" + std::to_string(result.bone) + " '" + result.bone_name +
         "' frame=" + std::to_string(request.frame) + " 分量 " + request.component + " = " +
         float_text(static_cast<float>(request.value)) + "（这一帧看见的位姿 translate=(" +
         vec3_values_to_text(key_space.translate) + ") rotate=(" + float_text(key_space.rotate.x) + ", " +
         float_text(key_space.rotate.y) + ", " + float_text(key_space.rotate.z) + ", " +
         float_text(key_space.rotate.w) + ")" + "）；写回缝：算子 '" + result.edit.operator_name + "' found=" +
         (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status + " wrote_edit=" +
         (result.edit.wrote_edit ? "1" : "0") + " 产物 " + std::to_string(result.edit.product_bytes) +
         " 字节 sha256=" + result.edit.product_sha256);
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
        return fail("[FAIL] gizmo: grab 在像素 (" + float_text(op.x0) + ", " + float_text(op.y0) +
                    ") 下既没抓住手柄、也没拾取到骨（候选 " + std::to_string(result.candidates) + " 根、命中 " +
                    std::to_string(result.hits) + " 根）：grab 要的是\"按下 -> 抓住手柄\"这条链 ——"
                    "先把像素点在骨上（先选中它），或者把像素点在手柄上。");
    }
    if (!result.handle_hit.hit) {
        const GizmoHitCandidate *nearest = nullptr;
        if (result.handle_hit.winner_index >= 0) {
            nearest = &result.handle_hit.candidates[static_cast<std::size_t>(result.handle_hit.winner_index)];
        }
        return fail("[FAIL] gizmo: grab 在像素 (" + float_text(op.x0) + ", " + float_text(op.y0) +
                    ") 没抓住任何手柄：最近的是 " +
                    (nearest != nullptr ? (nearest->name + "（距 " + float_text(result.handle_hit.distance) +
                                          " 像素 > 容差 " + float_text(result.handle_hit.tolerance_pixels) + " 像素）")
                                        : std::string("—— 一个候选都没有")) +
                    "。票 18 的 grab 要的就是\"鼠标真的抓住了那根手柄\"（容差与手柄长度都印在 dump 里）。");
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
    evidence.fingerprint = scene.fingerprint;
    evidence.vertex_bytes = scene.vertex_bytes;
    evidence.index_bytes = scene.index_bytes;
    evidence.camera_matrix_sha256 = scene.camera_matrix_sha256;
    if (!scene.instances.empty()) {
        const ViewportInstanceData &first = scene.instances.front();
        evidence.instance0_vertex_sha256 = first.vertex_bytes_sha256;
        evidence.instance0_index_sha256 = first.index_bytes_sha256;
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

    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, &error)) {
        run.error = error;
        run.log = session.log();
        return run;
    }
    run.model_name = session.meta().model_name;
    run.end_frame = session.meta().end_frame;
    run.profile = session.meta().profile;
    run.camera = session.camera();
    run.camera_source = session.camera_source();
    run.camera_from_track = session.camera_from_track();
    run.camera_matrices = camera_view_projection(run.camera, run.aspect);
    run.camera_matrix_sha256 = session_camera_matrix_sha256(run.camera, run.aspect);

    run.edit_before_sha256 = session.edit_digest();   // 票 17 提交 1：会话级（Scene + 图那一格）
    run.upload_before = session.upload_evidence(request.frame, request.width, request.height);
    if (run.upload_before.attempted && !run.upload_before.ok && run.violation.empty()) {
        run.violation = "装配不出「要上传的那批字节」（票 18 的闭环在它上面）：" + run.upload_before.error;
    }
    std::string first_error;
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        const GizmoOpResult result = session.run_op(request.ops[i], static_cast<int>(i));
        if (!result.ok && first_error.empty()) first_error = result.error;
        if (result.upload_after.attempted && !result.upload_after.ok && run.violation.empty()) {
            run.violation = "编辑之后装配不出「要上传的那批字节」：" + result.upload_after.error;
        }
        if (result.upload_before.attempted && !result.upload_before.ok && run.violation.empty()) {
            run.violation = "编辑之前装配不出「要上传的那批字节」：" + result.upload_before.error;
        }
        if (result.edit.bypassed && run.violation.empty()) run.violation = result.edit.problem;
        if (result.takeover.bypassed && run.violation.empty()) run.violation = result.takeover.problem;
        if (!result.handle_hit.violation.empty() && run.violation.empty()) {
            run.violation = result.handle_hit.violation;
        }
        if (!result.stale_max_frame_after.empty() && run.violation.empty()) {
            run.violation = "编辑之后 max_frame 仍然陈旧（会话的重算没做对）：" + result.stale_max_frame_after;
        }
        if (!result.edit.product_error.empty() && run.violation.empty()) {
            run.violation = result.edit.product_error;
        }
        run.results.push_back(result);
        session.drain_timeline_log();   // 票 33：时间轴那一侧的日志（求值与重算的字据）搬进来
    }
    run.max_frame = static_cast<int>(session.motion_end());        // 现读（编辑之后是重算过的那个值）
    run.timeline_end = static_cast<int>(session.timeline_end());
    const int last_frame = session.display_frame() >= 0 ? session.display_frame() : request.frame;
    run.upload_after = session.upload_evidence(last_frame, request.width, request.height);
    run.upload_changed = (run.upload_before.ok && run.upload_after.ok &&
                          !run.upload_before.fingerprint.empty() &&
                          run.upload_before.fingerprint != run.upload_after.fingerprint);
    if (run.upload_after.attempted && !run.upload_after.ok && run.violation.empty()) {
        run.violation = "跑完之后装配不出「要上传的那批字节」：" + run.upload_after.error;
    }
    run.edit_after_sha256 = session.edit_digest();
    run.edit_unchanged = (run.edit_before_sha256 == run.edit_after_sha256);
    run.edit_graph = session.meta().edit_graph;
    run.ik_graph_constraints = session.ik_graph_constraints();
    run.ik_graph_taken_over = session.ik_graph_taken_over();
    run.ik_graph_text_sha256 = session.ik_graph_sha256();
    run.ik_graph_text = session.ik_graph_text();   // 产物：宿主保存的就是这份字节（一处序列化器）
    run.ik_graph_text_bytes = run.ik_graph_text.size();
    run.undo_depth = session.undo_stack().depth();
    run.undo_cursor = session.undo_stack().cursor();
    run.undo_top = session.undo_stack().top_serialized();
    run.undo_record_calls = session.undo_stack().record_calls();
    run.undo_dangling_deltas = session.undo_stack().dangling_deltas();
    run.undo_dangling_problem = session.undo_stack().dangling_problem();
    run.undo_nested_problem = session.undo_stack().nested_problem();
    // 它们是"某个入口忘了开事务"那类缺陷的唯一可见面；静默通过等于把撤销的语义交给运气。
    if (!run.undo_dangling_problem.empty() && run.violation.empty()) run.violation = run.undo_dangling_problem;
    if (!run.undo_nested_problem.empty() && run.violation.empty()) run.violation = run.undo_nested_problem;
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
    out += ",\"view\":[" + matrix_json(run.camera_matrices.view) + "]";
    out += ",\"projection\":[" + matrix_json(run.camera_matrices.projection) + "]}";
    out += ",\"write_back_operator\":" + json::quote(kEditOperatorName);
    out += ",\"edit_before_sha256\":" + json::quote(run.edit_before_sha256);
    out += ",\"edit_after_sha256\":" + json::quote(run.edit_after_sha256);
    out += ",\"edit_unchanged\":" + std::string(run.edit_unchanged ? "true" : "false");
    out += ",\"max_frame\":" + json::integer(run.max_frame);
    out += ",\"timeline_end\":" + json::integer(run.timeline_end);
    out += ",\"upload_before\":" + upload_evidence_json(run.upload_before);
    out += ",\"upload_after\":" + upload_evidence_json(run.upload_after);
    out += ",\"upload_changed\":" + std::string(run.upload_changed ? "true" : "false");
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
        out += ",\"takeover_considered\":" + std::string(result.takeover_considered ? "true" : "false");
        out += ",\"takeover_attempted\":" + std::string(result.takeover_attempted ? "true" : "false");
        out += ",\"takeover_chain\":" + json::quote(result.takeover_chain);
        out += ",\"takeover_refused\":" + std::string(result.takeover_refused ? "true" : "false");
        out += ",\"takeover_ik_off\":" + std::string(result.takeover_ik_off ? "true" : "false");
        out += ",\"takeover_problem\":" + json::quote(result.takeover_problem);
        out += ",\"takeover\":";
        if (result.takeover_refused && !result.takeover.attempted) {
            out += "null";   // 被拒 = **一次都没交给算子**（attempted=false）—— 别把默认值当成账
        } else {
            out += edit_outcome_json(result.takeover);
        }
        out += ",\"graph_sha_before\":" + json::quote(result.graph_sha_before);
        out += ",\"graph_sha_after\":" + json::quote(result.graph_sha_after);
        out += ",\"graph_slot_before\":" + json::quote(result.graph_slot_before);
        out += ",\"graph_slot_after\":" + json::quote(result.graph_slot_after);
        out += ",\"graph_restored\":" + std::string(result.graph_restored ? "true" : "false");
        out += ",\"graph_problem\":" + json::quote(result.graph_problem);
        out += ",\"range_recomputed\":" + std::string(result.range_recomputed ? "true" : "false");
        out += ",\"max_frame_before\":" + json::integer(result.max_frame_before);
        out += ",\"max_frame_after\":" + json::integer(result.max_frame_after);
        out += ",\"timeline_end_before\":" + json::integer(result.timeline_end_before);
        out += ",\"timeline_end_after\":" + json::integer(result.timeline_end_after);
        out += ",\"cache_entries_dropped\":" + json::integer(static_cast<long long>(result.cache_entries_dropped));
        out += ",\"stale_max_frame_before\":" + json::quote(result.stale_max_frame_before);
        out += ",\"stale_max_frame_after\":" + json::quote(result.stale_max_frame_after);
        out += ",\"pose_before_sha256\":" + json::quote(result.pose_before_sha256);
        out += ",\"pose_after_sha256\":" + json::quote(result.pose_after_sha256);
        out += ",\"bone_world_before\":" + json::quote(result.bone_world_before);
        out += ",\"bone_world_after\":" + json::quote(result.bone_world_after);
        out += ",\"pose_changed\":" + std::string(result.pose_changed ? "true" : "false");
        out += ",\"handle_hit\":" + gizmo_hit_json(result.handle_hit);
        out += ",\"edit_request\":";
        if (result.edit_transform_given) {
            out += "{\"transform\":" + gizmo_transform_json(result.edit_transform) +
                   ",\"has_translation\":" + std::string(result.edit_has_translation ? "true" : "false") +
                   ",\"has_rotation\":" + std::string(result.edit_has_rotation ? "true" : "false") +
                   ",\"frame\":" + json::integer(result.frame) + ",\"bone\":" +
                   json::integer(result.bone) + ",\"bone_name\":" + json::quote(result.bone_name) + "}";
        } else {
            out += "null";
        }
        out += ",\"upload_before\":" + upload_evidence_json(result.upload_before);
        out += ",\"upload_after\":" + upload_evidence_json(result.upload_after);
        out += ",\"upload_changed\":" + std::string(result.upload_changed ? "true" : "false");
        out += ",\"undo_depth\":" + json::integer(static_cast<long long>(result.undo_depth));
        out += ",\"undo_cursor\":" + json::integer(static_cast<long long>(result.undo_cursor));
        out += ",\"undo_top\":" + json::quote(result.undo_top);
        out += ",\"undo_record_calls\":" + json::integer(result.undo_record_calls);
        out += ",\"undo_dangling_deltas\":" + json::integer(result.undo_dangling_deltas);
        out += ",\"undo_attempted\":" + std::string(result.undo_attempted ? "true" : "false");
        out += ",\"undo_ok\":" + std::string(result.undo_ok ? "true" : "false");
        out += ",\"undo_problem\":" + json::quote(result.undo_problem);
        out += ",\"undo_label\":" + json::quote(result.undo_label);
        out += ",\"undo_deltas\":" + json::integer(static_cast<long long>(result.undo_deltas));
        out += ",\"undo_depth_before\":" + json::integer(static_cast<long long>(result.undo_depth_before));
        out += ",\"undo_depth_after\":" + json::integer(static_cast<long long>(result.undo_depth_after));
        out += ",\"undo_cursor_before\":" + json::integer(static_cast<long long>(result.undo_cursor_before));
        out += ",\"undo_cursor_after\":" + json::integer(static_cast<long long>(result.undo_cursor_after));
        out += ",\"undo_top_before\":" + json::quote(result.undo_top_before);
        out += ",\"undo_top_after\":" + json::quote(result.undo_top_after);
        out += ",\"undo_digest_before\":" + json::quote(result.undo_digest_before);
        out += ",\"undo_digest_after\":" + json::quote(result.undo_digest_after);
        out += ",\"restore_problem\":" + json::quote(result.restore_problem);
        out += ",\"undo_product_bytes\":" + json::integer(static_cast<long long>(result.undo_product_bytes));
        out += ",\"undo_product_sha256\":" + json::quote(result.undo_product_sha256);
        out += ",\"error\":" + json::quote(result.error);
        out += "}";
    }
    out += "]";
    out += ",\"edit_graph\":" + json::quote(run.edit_graph);
    out += ",\"ik_graph_constraints\":" + json::integer(static_cast<long long>(run.ik_graph_constraints));
    out += ",\"ik_graph_taken_over\":" + json::integer(static_cast<long long>(run.ik_graph_taken_over));
    out += ",\"ik_graph_text_bytes\":" + json::integer(static_cast<long long>(run.ik_graph_text_bytes));
    out += ",\"ik_graph_text_sha256\":" + json::quote(run.ik_graph_text_sha256);
    out += ",\"undo_depth\":" + json::integer(static_cast<long long>(run.undo_depth));
    out += ",\"undo_cursor\":" + json::integer(static_cast<long long>(run.undo_cursor));
    out += ",\"undo_top\":" + json::quote(run.undo_top);
    out += ",\"undo_record_calls\":" + json::integer(run.undo_record_calls);
    out += ",\"undo_dangling_deltas\":" + json::integer(run.undo_dangling_deltas);
    out += ",\"undo_dangling_problem\":" + json::quote(run.undo_dangling_problem);
    out += ",\"undo_nested_problem\":" + json::quote(run.undo_nested_problem);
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
        } else if (result.kind == "keypose") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " keypose: bone #" +
                                              std::to_string(result.bone) + " '" + result.bone_name +
                                              "' frame=" + std::to_string(result.frame) + " 键空间的数 " +
                                              gizmo_transform_json(result.transform) + " 写回[算子 " +
                                              result.edit.operator_name + " status=" + result.edit.status +
                                              " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                                              "] 姿态不变=" +
                                              (result.pose_before_sha256 == result.pose_after_sha256 ? "true"
                                                                                                     : "false") +
                                              " 上传 " + result.upload_before.fingerprint + " -> " +
                                              result.upload_after.fingerprint + " 变了=" +
                                              (result.upload_changed ? "true" : "false"));
        } else if (result.kind == "hit") {
            const GizmoHandleHit &hit = result.handle_hit;
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " hit: mode=" +
                                              hit.mode_name + " 像素(" + float_text(result.px) + ", " +
                                              float_text(result.py) + ") -> " +
                                              (hit.hit ? ("抓住 " + hit.handle_name + "（距 " +
                                                          float_text(hit.distance) + " 像素 / 容差 " +
                                                          float_text(hit.tolerance_pixels) + "）")
                                                       : ("未命中（最近 " +
                                                          (hit.winner_index >= 0
                                                               ? (hit.candidates[static_cast<std::size_t>(hit.winner_index)].name +
                                                                  " 距 " + float_text(hit.distance))
                                                               : std::string("——")) +
                                                          " 像素 / 容差 " + float_text(hit.tolerance_pixels) + "）")) +
                                              "；候选 " + std::to_string(hit.candidates.size()) + " 根");
        } else if (result.kind == "grab") {
            const GizmoHandleHit &hit = result.handle_hit;
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " grab: bone #" +
                                              std::to_string(result.bone) + " '" + result.bone_name +
                                              "' 抓住 " + hit.handle_name + "（距 " + float_text(hit.distance) +
                                              " 像素） transform_sha256=" + result.transform_sha256 +
                                              " 写回[算子 " + result.edit.operator_name + " status=" +
                                              result.edit.status + " wrote_edit=" +
                                              (result.edit.wrote_edit ? "1" : "0") + "]" + " 上传 " +
                                              result.upload_before.fingerprint + " -> " +
                                              result.upload_after.fingerprint + " 变了=" +
                                              (result.upload_changed ? "true" : "false") + " 可见=" +
                                              (result.pose_changed ? "true" : "false"));
        } else if (result.kind == "undo" || result.kind == "redo") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " " + result.kind +
                                              ": label='" + result.undo_label + "' deltas=" +
                                              std::to_string(result.undo_deltas) + " 摘要 " +
                                              result.undo_digest_before + " -> " + result.undo_digest_after +
                                              " 栈 depth " + std::to_string(result.undo_depth_before) + "->" +
                                              std::to_string(result.undo_depth_after) + " cursor " +
                                              std::to_string(result.undo_cursor_before) + "->" +
                                              std::to_string(result.undo_cursor_after) + " 范围 " +
                                              std::to_string(result.max_frame_before) + "->" +
                                              std::to_string(result.max_frame_after) + " 可见=" +
                                              (result.pose_changed ? "true" : "false") + " 产品 " +
                                              std::to_string(result.undo_product_bytes) + " 字节 sha256=" +
                                              result.undo_product_sha256 + " 上传 " +
                                              result.upload_before.fingerprint + " -> " +
                                              result.upload_after.fingerprint + " 变了=" +
                                              (result.upload_changed ? "true" : "false"));
        } else if (result.kind == "scrub") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " scrub: frame=" +
                                              std::to_string(result.frame) + " pose_sha256=" +
                                              result.pose_after_sha256 + "（动作末帧 " +
                                              std::to_string(result.max_frame_after) + "、时间轴末帧 " +
                                              std::to_string(result.timeline_end_after) + "）");
        } else if (result.kind == "set_key" || result.kind == "delete_key") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " " + result.kind +
                                              ": bone #" + std::to_string(result.bone) + " '" +
                                              result.bone_name + "' frame=" + std::to_string(result.frame) +
                                              " 写回[算子 " + result.edit.operator_name + " status=" +
                                              result.edit.status + " wrote_edit=" +
                                              (result.edit.wrote_edit ? "1" : "0") + " 产物 " +
                                              std::to_string(result.edit.product_bytes) + " 字节 sha256=" +
                                              result.edit.product_sha256 + "]" + " 范围 " +
                                              std::to_string(result.max_frame_before) + "->" +
                                              std::to_string(result.max_frame_after) + " 可见=" +
                                              (result.pose_changed ? "true" : "false")) + " 上传 " +
                                               result.upload_before.fingerprint + " -> " +
                                               result.upload_after.fingerprint + " 变了=" +
                                               (result.upload_changed ? "true" : "false");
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
