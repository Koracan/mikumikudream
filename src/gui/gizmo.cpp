// 票 16：拖拽数学的实现（定义与合成次序写在 gizmo.h 的文件头）。
//
// 一句纪律：本文件只做"射线 + 当前变换 + 约束模式 -> 新变换"，**不碰场景、不碰动作**。
// 把新变换落到键上是写回缝（gui/edit_seam.h）的事；本文件不知道键的存在。
#include "gui/gizmo.h"

#include "io/json_writer.h"
#include "report/sha256.h"

#include <cmath>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr float kEpsilon = 1e-6f;

std::string float_text(float value) { return json::number(value); }

// 手柄的**规范方向**（未施加任何注入；面手柄给的是它的法向）。
Vec3 canonical_direction(GizmoHandle handle) {
    switch (handle) {
        case GizmoHandle::TranslateX:
        case GizmoHandle::TranslateYZ:
        case GizmoHandle::RotateX:
            return Vec3{1.0f, 0.0f, 0.0f};
        case GizmoHandle::TranslateY:
        case GizmoHandle::TranslateZX:
        case GizmoHandle::RotateY:
            return Vec3{0.0f, 1.0f, 0.0f};
        case GizmoHandle::TranslateZ:
        case GizmoHandle::TranslateXY:
        case GizmoHandle::RotateZ:
        case GizmoHandle::RotateView:   // 占位：RotateView 真正的轴是**视线**（在 gizmo_drag 里换掉）
            return Vec3{0.0f, 0.0f, 1.0f};
    }
    return Vec3{0.0f, 0.0f, 1.0f};
}

bool is_plane_handle(GizmoHandle handle) {
    return handle == GizmoHandle::TranslateYZ || handle == GizmoHandle::TranslateZX ||
           handle == GizmoHandle::TranslateXY;
}
bool is_rotate_handle(GizmoHandle handle) {
    return handle == GizmoHandle::RotateX || handle == GizmoHandle::RotateY ||
           handle == GizmoHandle::RotateZ || handle == GizmoHandle::RotateView;
}

// 轴线上离射线最近的点（轴参数 u；轴 = pivot + u * axis）。两线平行时返回 false。
bool closest_axis_param(const Ray &ray, const Vec3 &pivot, const Vec3 &axis, float *u_out) {
    const Vec3 w0 = pivot - ray.origin;
    const float a = dot(axis, axis);
    const float b = dot(axis, ray.direction);
    const float c = dot(ray.direction, ray.direction);
    const float d = dot(axis, w0);
    const float e = dot(ray.direction, w0);
    const float denom = a * c - b * b;
    if (std::fabs(denom) < kEpsilon * a * c) return false;
    *u_out = (b * e - c * d) / denom;
    return true;
}

// 射线与过 point、法向 normal 的平面的交点（交点在**背后** = 失败：那种拖拽没有意义）。
bool plane_hit(const Ray &ray, const Vec3 &point, const Vec3 &normal, Vec3 *out) {
    const float denom = dot(normal, ray.direction);
    if (std::fabs(denom) < kEpsilon) return false;
    const float t = dot(normal, point - ray.origin) / denom;
    if (!(t > 0.0f)) return false;
    *out = ray.origin + ray.direction * t;
    return true;
}

float snap_value(float value, float step) {
    if (!(step > 0.0f)) return value;
    return std::round(value / step) * step;
}

// 一次的**期望轴**（自洽性检查的基准）：它按 request 的约束模式算，**不**看注入。
Vec3 expected_axis(const GizmoDragRequest &request) {
    const Vec3 forward = normalize(request.view_forward);
    if (request.handle == GizmoHandle::RotateView) return forward;
    const Vec3 canonical = normalize(quat_rotate(request.basis, canonical_direction(request.handle)));
    if (request.constraint != GizmoConstraint::View) return canonical;
    if (is_plane_handle(request.handle)) return forward;   // 面手柄在视平面里动 => 它的"轴"就是视线
    const Vec3 projected = canonical - forward * dot(forward, canonical);
    return normalize(projected);
}

std::string vec3_text(const Vec3 &value) {
    return "(" + float_text(value.x) + ", " + float_text(value.y) + ", " + float_text(value.z) + ")";
}

}  // namespace

// ---- 名字 <-> 枚举 ----
bool parse_gizmo_handle(const std::string &text, GizmoHandle *out) {
    static const struct {
        const char *name;
        GizmoHandle handle;
    } kTable[] = {
        {"translate_x", GizmoHandle::TranslateX},   {"translate_y", GizmoHandle::TranslateY},
        {"translate_z", GizmoHandle::TranslateZ},   {"translate_yz", GizmoHandle::TranslateYZ},
        {"translate_zx", GizmoHandle::TranslateZX}, {"translate_xy", GizmoHandle::TranslateXY},
        {"rotate_x", GizmoHandle::RotateX},         {"rotate_y", GizmoHandle::RotateY},
        {"rotate_z", GizmoHandle::RotateZ},         {"rotate_view", GizmoHandle::RotateView},
    };
    for (const auto &entry : kTable) {
        if (text == entry.name) {
            *out = entry.handle;
            return true;
        }
    }
    return false;
}
bool parse_gizmo_space(const std::string &text, GizmoSpace *out) {
    if (text == "world") { *out = GizmoSpace::World; return true; }
    if (text == "local") { *out = GizmoSpace::Local; return true; }
    return false;
}
bool parse_gizmo_constraint(const std::string &text, GizmoConstraint *out) {
    if (text == "axis") { *out = GizmoConstraint::Axis; return true; }
    if (text == "plane") { *out = GizmoConstraint::Plane; return true; }
    if (text == "view") { *out = GizmoConstraint::View; return true; }
    return false;
}
const char *gizmo_handle_name(GizmoHandle handle) {
    switch (handle) {
        case GizmoHandle::TranslateX: return "translate_x";
        case GizmoHandle::TranslateY: return "translate_y";
        case GizmoHandle::TranslateZ: return "translate_z";
        case GizmoHandle::TranslateYZ: return "translate_yz";
        case GizmoHandle::TranslateZX: return "translate_zx";
        case GizmoHandle::TranslateXY: return "translate_xy";
        case GizmoHandle::RotateX: return "rotate_x";
        case GizmoHandle::RotateY: return "rotate_y";
        case GizmoHandle::RotateZ: return "rotate_z";
        case GizmoHandle::RotateView: return "rotate_view";
    }
    return "?";
}
bool gizmo_handle_is_rotate(GizmoHandle handle) {
    switch (handle) {
        case GizmoHandle::RotateX:
        case GizmoHandle::RotateY:
        case GizmoHandle::RotateZ:
        case GizmoHandle::RotateView: return true;
        case GizmoHandle::TranslateX:
        case GizmoHandle::TranslateY:
        case GizmoHandle::TranslateZ:
        case GizmoHandle::TranslateYZ:
        case GizmoHandle::TranslateZX:
        case GizmoHandle::TranslateXY: return false;
    }
    return false;
}
const char *gizmo_space_name(GizmoSpace space) {
    return space == GizmoSpace::World ? "world" : "local";
}
const char *gizmo_constraint_name(GizmoConstraint constraint) {
    switch (constraint) {
        case GizmoConstraint::Axis: return "axis";
        case GizmoConstraint::Plane: return "plane";
        case GizmoConstraint::View: return "view";
    }
    return "?";
}
std::string gizmo_handle_list() {
    return "translate_x|translate_y|translate_z|translate_yz|translate_zx|translate_xy|"
           "rotate_x|rotate_y|rotate_z|rotate_view";
}

Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis) {
    return normalize(quat_rotate(basis, canonical_direction(handle)));
}

// ---- 拖拽的数学（本票的核心）----
GizmoDragOutcome gizmo_drag(const GizmoDragRequest &request, const Ray &ray) {
    GizmoDragOutcome outcome;
    outcome.transform = request.start;
    outcome.axis_name = gizmo_handle_name(request.handle);

    const bool rotate = is_rotate_handle(request.handle);

    // 测试注入：忽略约束模式（一律按 Axis 走）。
    GizmoConstraint effective = request.constraint;
    if (request.ignore_constraint) effective = GizmoConstraint::Axis;
    outcome.used_constraint = effective;

    // 手柄的轴（世界）：RotateView 是视线，其余是规范方向经 basis 旋转。
    Vec3 axis = (request.handle == GizmoHandle::RotateView)
                    ? normalize(request.view_forward)
                    : gizmo_handle_axis(request.handle, request.basis);

    // 测试注入：把某根轴取反（票面的反证："某个手柄的轴搞反了必须红"）。
    bool axis_injected = false;
    if (!request.flip_axis.empty() && request.handle != GizmoHandle::RotateView) {
        const Vec3 canonical = canonical_direction(request.handle);
        const char wanted = (canonical.x != 0.0f) ? 'x' : ((canonical.y != 0.0f) ? 'y' : 'z');
        if (request.flip_axis.size() == 1 && request.flip_axis[0] == wanted) {
            axis = -axis;
            axis_injected = true;
        }
    }

    if (!rotate) {
        if (is_plane_handle(request.handle) && effective == GizmoConstraint::Axis) {
            outcome.error = "[FAIL] gizmo: 平移手柄 " + std::string(gizmo_handle_name(request.handle)) +
                            " 配 constraint=axis 没有定义（面手柄没有单根轴）。要么用 constraint=plane，"
                            "要么换一根轴手柄（" + gizmo_handle_list() + "）—— 不许静默退化成另一条路。";
            return outcome;
        }
        Vec3 displacement;      // 世界位移（未吸附）
        Vec3 used_axis = axis;
        if (effective == GizmoConstraint::Axis) {
            float u0 = 0.0f;
            float u1 = 0.0f;
            if (!closest_axis_param(request.start_ray, request.pivot, axis, &u0) ||
                !closest_axis_param(ray, request.pivot, axis, &u1)) {
                outcome.error = "[FAIL] gizmo: 手柄轴 " + vec3_text(axis) +
                                " 与射线平行 —— 取不到手柄参数（换个视角再拖）。不许猜一个位移。";
                return outcome;
            }
            float amount = u1 - u0;
            outcome.amount = amount;
            if (request.snap > 0.0f) {
                const float snapped = snap_value(amount, request.snap);
                outcome.snapped = (snapped != amount);
                amount = snapped;
            }
            displacement = axis * amount;
        } else if (effective == GizmoConstraint::Plane) {
            Vec3 p0, p1;
            if (!plane_hit(request.start_ray, request.pivot, axis, &p0) ||
                !plane_hit(ray, request.pivot, axis, &p1)) {
                outcome.error = "[FAIL] gizmo: 手柄平面（法向 " + vec3_text(axis) +
                                "）与射线平行或交点在背后 —— 取不到平面上的点。";
                return outcome;
            }
            displacement = p1 - p0;
        } else {   // View
            const Vec3 forward = normalize(request.view_forward);
            if (is_plane_handle(request.handle)) {
                Vec3 p0, p1;
                if (!plane_hit(request.start_ray, request.pivot, forward, &p0) ||
                    !plane_hit(ray, request.pivot, forward, &p1)) {
                    outcome.error = "[FAIL] gizmo: 视平面与射线平行 —— 取不到平面上的点。";
                    return outcome;
                }
                displacement = p1 - p0;
                used_axis = forward;
            } else {
                const Vec3 projected = axis - forward * dot(forward, axis);
                if (length(projected) < kEpsilon) {
                    outcome.error = "[FAIL] gizmo: 手柄轴 " + vec3_text(axis) +
                                    " 与视线平行 —— 投到视平面上退化成一个点（constraint=view 在这里没有定义）。";
                    return outcome;
                }
                used_axis = normalize(projected);
                float u0 = 0.0f;
                float u1 = 0.0f;
                if (!closest_axis_param(request.start_ray, request.pivot, used_axis, &u0) ||
                    !closest_axis_param(ray, request.pivot, used_axis, &u1)) {
                    outcome.error = "[FAIL] gizmo: 投到视平面上的手柄轴与射线平行 —— 取不到手柄参数。";
                    return outcome;
                }
                float amount = u1 - u0;
                outcome.amount = amount;
                if (request.snap > 0.0f) {
                    const float snapped = snap_value(amount, request.snap);
                    outcome.snapped = (snapped != amount);
                    amount = snapped;
                }
                displacement = used_axis * amount;
            }
        }
        // 世界位移 -> 骨骼局部（basis 的逆；space=local 时手柄轴本来就在局部坐标系里）。
        Vec3 local_delta = quat_rotate(quat_conjugate(request.basis), displacement);
        if (request.snap > 0.0f && effective != GizmoConstraint::Axis) {
            const float sx = snap_value(local_delta.x, request.snap);
            const float sy = snap_value(local_delta.y, request.snap);
            const float sz = snap_value(local_delta.z, request.snap);
            outcome.snapped = (sx != local_delta.x || sy != local_delta.y || sz != local_delta.z);
            local_delta = Vec3{sx, sy, sz};
        }
        outcome.transform.translate = request.start.translate + local_delta;
        outcome.axis = used_axis;
    } else {
        // 旋转：绕世界轴 a 的角由**平面上两个交点**的夹角定（constraint=view 时轴 = 视线）。
        Vec3 world_axis = axis;
        if (request.handle == GizmoHandle::RotateView) {
            if (request.constraint != GizmoConstraint::View) {
                outcome.error = "[FAIL] gizmo: rotate_view 只认 constraint=view（它转的就是视线）；"
                                "constraint=" + std::string(gizmo_constraint_name(request.constraint)) +
                                " 在这里没有定义。";
                return outcome;
            }
            world_axis = normalize(request.view_forward);
            outcome.axis_name = "view";
        } else if (effective == GizmoConstraint::View) {
            world_axis = normalize(request.view_forward);
            outcome.axis_name = "view";
        }
        Vec3 v0, v1;
        if (!plane_hit(request.start_ray, request.pivot, world_axis, &v0) ||
            !plane_hit(ray, request.pivot, world_axis, &v1)) {
            outcome.error = "[FAIL] gizmo: 旋转平面（法向 " + vec3_text(world_axis) +
                            "）与射线平行或交点在背后 —— 定不出角度。";
            return outcome;
        }
        const Vec3 r0 = v0 - request.pivot;
        const Vec3 r1 = v1 - request.pivot;
        if (length(r0) < kEpsilon || length(r1) < kEpsilon) {
            outcome.error = "[FAIL] gizmo: 射线与旋转平面的交点落在枢轴上 —— 定不出角度（枢轴不在视锥里？）";
            return outcome;
        }
        float angle = std::atan2(dot(world_axis, cross(r0, r1)), dot(r0, r1));
        outcome.amount = angle;
        if (request.snap > 0.0f) {
            const float degrees_step = request.snap;
            const float degrees = angle * 180.0f / kPi;
            const float snapped_degrees = snap_value(degrees, degrees_step);
            if (snapped_degrees != degrees) {
                outcome.snapped = true;
                angle = snapped_degrees * kPi / 180.0f;
            }
        }
        // 世界轴 -> 局部轴（父链的逆），再**左乘**（合成次序写在 gizmo.h）。
        const Vec3 local_axis = quat_rotate(quat_conjugate(request.basis), world_axis);
        outcome.transform.rotate =
            quat_normalize(quat_mul(quat_from_axis_angle(local_axis, angle), request.start.rotate));
        outcome.axis = world_axis;
    }

    outcome.ok = true;

    // ★ 自洽性检查（注入命中就点名）★：实际用的轴必须等于**期望轴**，实际走的约束路必须等于
    // **请求的约束模式**。两条注入（轴取反 / 忽略约束）各自破坏其中一条 —— 不可能悄悄成功。
    if (axis_injected || request.ignore_constraint) {
        const Vec3 expected = expected_axis(request);
        const bool axis_matches = (outcome.axis.x == expected.x && outcome.axis.y == expected.y &&
                                   outcome.axis.z == expected.z);
        const bool constraint_matches = (outcome.used_constraint == request.constraint);
        if (!axis_matches || !constraint_matches) {
            outcome.violation =
                "[FAIL] gizmo: 注入让拖拽偏离了**请求的那条数学**：请求 handle=" +
                std::string(gizmo_handle_name(request.handle)) + " space=" +
                std::string(gizmo_space_name(request.space)) + " constraint=" +
                std::string(gizmo_constraint_name(request.constraint)) + "，但实际用的是 axis=" +
                vec3_text(outcome.axis) + "（期望 " + vec3_text(expected) + "）constraint=" +
                std::string(gizmo_constraint_name(outcome.used_constraint)) +
                "。票面（票 16 验收②的反证：轴搞反 / 忽略约束模式）要求这两条注入**必须**被抓住。";
            outcome.error = outcome.violation;
        }
    }
    return outcome;
}

std::string gizmo_transform_sha256(const GizmoTransform &transform) {
    const float values[7] = {transform.translate.x, transform.translate.y, transform.translate.z,
                             transform.rotate.x,    transform.rotate.y,    transform.rotate.z,
                             transform.rotate.w};
    Sha256 hash;
    hash.update(values, sizeof(values));
    return hash.hex_digest();
}

std::string gizmo_transform_json(const GizmoTransform &transform) {
    return "{\"translate\":[" + json::number(transform.translate.x) + "," +
           json::number(transform.translate.y) + "," + json::number(transform.translate.z) +
           "],\"rotate\":[" + json::number(transform.rotate.x) + "," + json::number(transform.rotate.y) +
           "," + json::number(transform.rotate.z) + "," + json::number(transform.rotate.w) + "]}";
}

}  // namespace gui
}  // namespace mmdm
