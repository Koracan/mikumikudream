// 票 16：拖拽数学的实现（定义与合成次序写在 gizmo.h 的文件头）。
//
// 一句纪律：本文件只做"射线 + 当前变换 + 约束模式 -> 新变换"，**不碰场景、不碰动作**。
// 把新变换落到键上是写回缝（gui/edit_seam.h）的事；本文件不知道键的存在。
#include "gui/gizmo.h"

#include "io/json_writer.h"
#include "report/sha256.h"

#include <cmath>
#include <cstdlib>
#include <cstring>
#include <vector>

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

// ================================ 票 18：屏幕空间的手柄命中 ================================
// （几何与判定的定义写在 gizmo.h 的那一节；这里只写实现。）

namespace {

// 候选退场阈值：投影出来的轴向长度小于它 = 轴几乎与视线平行（分不清方向）。
constexpr float kDegeneratePixels = 1.0f;

// 点到**线段**的距离（像素）。线段退化成一个点时就是点到点的距离。
float distance_point_segment_pixels(const Vec2 &p, const Vec2 &a, const Vec2 &b) {
    const float vx = b.x - a.x;
    const float vy = b.y - a.y;
    const float wx = p.x - a.x;
    const float wy = p.y - a.y;
    const float vv = vx * vx + vy * vy;
    float s = 0.0f;
    if (vv > kEpsilon) {
        s = (wx * vx + wy * vy) / vv;
        if (s < 0.0f) s = 0.0f;
        if (s > 1.0f) s = 1.0f;
    }
    const float dx = p.x - (a.x + vx * s);
    const float dy = p.y - (a.y + vy * s);
    return std::sqrt(dx * dx + dy * dy);
}

bool parse_bool_env(const char *name, bool *out) {
    const char *text = std::getenv(name);
    if (text == nullptr || *text == '\0') return false;
    if (std::strcmp(text, "1") == 0 || std::strcmp(text, "true") == 0) { *out = true; return true; }
    if (std::strcmp(text, "0") == 0 || std::strcmp(text, "false") == 0) { *out = false; return true; }
    return false;   // 拼错的注入值不许静默当成"开"
}

std::string decision_text(const GizmoHandleHit &hit) {
    if (!hit.hit) return "未命中";
    return std::string(gizmo_handle_name(hit.handle)) + " d=" + float_text(hit.distance) + " 像素";
}

}  // namespace

bool parse_gizmo_handle_mode(const std::string &text, GizmoHandleMode *out) {
    if (text == "translate") { *out = GizmoHandleMode::Translate; return true; }
    if (text == "rotate") { *out = GizmoHandleMode::Rotate; return true; }
    return false;
}
const char *gizmo_handle_mode_name(GizmoHandleMode mode) {
    return mode == GizmoHandleMode::Translate ? "translate" : "rotate";
}
std::string gizmo_handle_mode_list() { return "translate|rotate"; }
std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode) {
    if (mode == GizmoHandleMode::Translate) {
        return {GizmoHandle::TranslateX, GizmoHandle::TranslateY, GizmoHandle::TranslateZ};
    }
    return {GizmoHandle::RotateX, GizmoHandle::RotateY, GizmoHandle::RotateZ, GizmoHandle::RotateView};
}

// 世界点 -> 像素。只读投影矩阵**自己的项**（m[0] / m[5] / m[15]）：与 viewport_pixel_ray() 的反解
// 用的是同一组项、同一条"这是透视还是正交"的判据（m[15]），所以两边的约定不可能漂。
bool project_world_to_pixel(const Mat4 &view, const Mat4 &projection, int width, int height,
                            const Vec3 &point, Vec2 *out, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    if (out == nullptr) return fail("没有给输出像素");
    if (width <= 0 || height <= 0)
        return fail("视口像素必须非零，拿到 " + std::to_string(width) + "x" + std::to_string(height));
    const float p00 = projection.m[0];
    const float p11 = projection.m[5];
    if (p00 == 0.0f || p11 == 0.0f) return fail("投影矩阵退化（m[0] 或 m[5] 为 0）：投不出来");

    const Vec3 camera = mat4_transform_point(view, point);
    const bool orthographic = (projection.m[15] != 0.0f);
    float ndc_x = 0.0f;
    float ndc_y = 0.0f;
    if (orthographic) {
        ndc_x = p00 * camera.x;
        ndc_y = p11 * camera.y;
    } else {
        if (!(camera.z > 0.0f)) {
            return fail("点 (" + float_text(point.x) + ", " + float_text(point.y) + ", " +
                        float_text(point.z) + ") 在**相机背后**（相机空间 z = " + float_text(camera.z) +
                        " <= 0）：透视投影下它没有像素");
        }
        ndc_x = p00 * camera.x / camera.z;
        ndc_y = p11 * camera.y / camera.z;
    }
    out->x = (ndc_x + 1.0f) * 0.5f * static_cast<float>(width);
    out->y = (1.0f - ndc_y) * 0.5f * static_cast<float>(height);
    return true;
}

GizmoHandleHit decide_handle_hit_core(const GizmoHitRequest &request,
                                      const std::vector<GizmoHitCandidate> &candidates,
                                      bool ignore_tolerance) {
    GizmoHandleHit out;
    out.attempted = true;
    out.ok = true;
    out.mode = request.mode;
    out.mode_name = gizmo_handle_mode_name(request.mode);
    out.width = request.width;
    out.height = request.height;
    out.handle_pixels = request.handle_pixels;
    out.tolerance_pixels = request.tolerance_pixels;
    out.pivot = request.pivot;
    out.basis = request.basis;
    out.candidates = candidates;

    int best = -1;
    float best_distance = 0.0f;
    for (std::size_t i = 0; i < candidates.size(); i++) {
        const GizmoHitCandidate &candidate = candidates[i];
        if (candidate.degenerate || candidate.distance < 0.0f) continue;
        // 距离严格更小才换人 ⇒ 相等时**先到先得**（候选顺序固定：x, y, z, rotate_view）。
        if (best < 0 || candidate.distance < best_distance) {
            best = static_cast<int>(i);
            best_distance = candidate.distance;
        }
    }
    if (best >= 0 && (ignore_tolerance || best_distance <= request.tolerance_pixels)) {
        out.hit = true;
        out.handle = candidates[static_cast<std::size_t>(best)].handle;
        out.handle_name = candidates[static_cast<std::size_t>(best)].name;
        out.distance = best_distance;
        out.winner_index = best;
    } else if (best >= 0) {
        // 未命中也要说"差多少、最近的是谁"：判据是**没命中**，而点名的对象仍要能读出来。
        out.distance = best_distance;
        out.winner_index = best;
    }
    return out;
}

bool gizmo_hit_injection_active(std::string *warn_line) {
    bool nearest = false;
    parse_bool_env("MMDM_GIZMO_HIT_NEAREST", &nearest);
    if (warn_line != nullptr) {
        warn_line->clear();
        if (nearest) {
            *warn_line = "[WARN] gizmo hit: $MMDM_GIZMO_HIT_NEAREST=1 已注入：判定**忽略容差**、"
                         "恒返回最近的那一根手柄（连「没抓住任何手柄」都被忽略）。这是**测试注入**"
                         "（票 18 的反证：恒返回最近的手柄必须红），不是正常路径。";
        }
    }
    return nearest;
}

GizmoHandleHit gizmo_hit_handle(const GizmoHitRequest &request, float px, float py) {
    GizmoHandleHit hit;
    hit.attempted = true;
    hit.px = px;
    hit.py = py;
    hit.mode = request.mode;
    hit.mode_name = gizmo_handle_mode_name(request.mode);
    hit.width = request.width;
    hit.height = request.height;
    hit.handle_pixels = request.handle_pixels;
    hit.tolerance_pixels = request.tolerance_pixels;
    hit.pivot = request.pivot;
    hit.basis = request.basis;

    const auto fail = [&hit](const std::string &message) {
        hit.error = message;
        return hit;
    };
    if (!(request.handle_pixels > 0.0f)) {
        return fail("[FAIL] gizmo hit: 手柄长度必须 > 0 像素（拿到 " + float_text(request.handle_pixels) + "）");
    }
    if (!(request.tolerance_pixels >= 0.0f)) {
        return fail("[FAIL] gizmo hit: 命中容差必须 >= 0 像素（拿到 " +
                    float_text(request.tolerance_pixels) + "）");
    }
    std::string why;
    if (!project_world_to_pixel(request.view, request.projection, request.width, request.height,
                                request.pivot, &hit.pivot_screen, &why)) {
        return fail("[FAIL] gizmo hit: 枢轴 (" + vec3_text(request.pivot) + ") 投不出屏幕坐标：" + why);
    }
    // 视线方向（世界，单位）：view 的刚体逆的 +Z —— 与 eval/camera.h 的"相机看向 +Z"同一条约定
    //（gizmo_session.cpp 的 camera_forward() 走的是同一个式子，两处都只读 view）。
    const Mat4 world = mat4_inverse_rigid(request.view);
    hit.view_forward = normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));

    // 枢轴处的"世界/像素比"：只用投影矩阵自己的 p11（m[5]）与相机空间 z（view * P）——
    // 与 viewport_pixel_ray() 的反解同一组项、同一条透视/正交判据（m[15]）。
    const Vec3 pivot_camera = mat4_transform_point(request.view, request.pivot);
    const float p11 = request.projection.m[5];
    const bool orthographic = (request.projection.m[15] != 0.0f);
    const float height_f = static_cast<float>(request.height);
    if (p11 == 0.0f || height_f <= 0.0f) {
        return fail("[FAIL] gizmo hit: 投影矩阵 / 视口高度退化（p11 = " + float_text(p11) + ", height = " +
                    std::to_string(request.height) + "）：算不出手柄的世界长度");
    }
    const float world_per_pixel =
        orthographic ? (2.0f / (p11 * height_f)) : (2.0f * pivot_camera.z / (p11 * height_f));
    if (!(world_per_pixel > 0.0f)) {
        return fail("[FAIL] gizmo hit: 枢轴在**相机背后**（相机空间 z = " + float_text(pivot_camera.z) +
                    " <= 0）：透视投影下算不出手柄的世界长度，也没有像素可点");
    }
    const float handle_world_length = request.handle_pixels * world_per_pixel;

    for (GizmoHandle handle : gizmo_handle_mode_handles(request.mode)) {
        GizmoHitCandidate candidate;
        candidate.handle = handle;
        candidate.name = gizmo_handle_name(handle);
        if (handle == GizmoHandle::RotateView) {
            // 外圈：圆心 = 枢轴的屏幕位置、半径 = handle_pixels。距离 = |点到圆心的距离 - 半径|。
            candidate.axis = hit.view_forward;
            candidate.screen_a = hit.pivot_screen;
            candidate.radius = request.handle_pixels;
            candidate.screen_b = Vec2{hit.pivot_screen.x + request.handle_pixels, hit.pivot_screen.y};
            const float dx = px - hit.pivot_screen.x;
            const float dy = py - hit.pivot_screen.y;
            candidate.distance =
                std::fabs(std::sqrt(dx * dx + dy * dy) - request.handle_pixels);
            hit.candidates.push_back(candidate);
            continue;
        }
        candidate.axis = gizmo_handle_axis(handle, request.basis);
        Vec2 endpoint;
        if (!project_world_to_pixel(request.view, request.projection, request.width, request.height,
                                    request.pivot + candidate.axis * handle_world_length, &endpoint, &why)) {
            candidate.degenerate = true;   // 轴端点投不出来（例如枢轴贴边）⇒ 这根退场
            candidate.distance = -1.0f;
            hit.degenerate_count++;
            hit.candidates.push_back(candidate);
            continue;
        }
        const float dx = endpoint.x - hit.pivot_screen.x;
        const float dy = endpoint.y - hit.pivot_screen.y;
        const float length_pixels = std::sqrt(dx * dx + dy * dy);
        candidate.screen_a = hit.pivot_screen;
        candidate.screen_b = endpoint;
        if (length_pixels < kDegeneratePixels) {
            // 轴几乎与视线平行：投影到屏幕上短得**分不清方向** ⇒ 这根候选退场。
            // ★ 不许把投影出来的方向归一化成一根固定长度的箭头 ★ —— 那会把一根与视线几乎平行的轴
            // 放大成 90 像素（实测过：默认相机下 +Z 的 1.4 像素投影变成了与 +Y 一模一样的竖线，
            // 于是"点的是哪一根"有两义）。定义见 gizmo.h 的几何一节。
            candidate.degenerate = true;
            candidate.distance = -1.0f;
            hit.degenerate_count++;
            hit.candidates.push_back(candidate);
            continue;
        }
        candidate.distance = distance_point_segment_pixels(Vec2{px, py}, candidate.screen_a, candidate.screen_b);
        hit.candidates.push_back(candidate);
    }

    // ★ 判定 ★：先算**正确判定**（容差生效），再（只有注入时）算被注入的判定。
    // 正确判定永远是按 request.tolerance_pixels 判的 —— 注入改不了它，所以注入不可能悄悄成功。
    const GizmoHandleHit correct = decide_handle_hit_core(request, hit.candidates, false);
    std::string injection_warning;
    const bool nearest = gizmo_hit_injection_active(&injection_warning);
    hit.injected = nearest;
    const GizmoHandleHit decided =
        nearest ? decide_handle_hit_core(request, hit.candidates, true) : correct;
    hit.hit = decided.hit;
    hit.handle = decided.handle;
    hit.handle_name = decided.handle_name;
    hit.distance = decided.distance;
    hit.winner_index = decided.winner_index;
    if (nearest && (decided.hit != correct.hit || decided.handle != correct.handle)) {
        hit.violation = "[FAIL] gizmo hit: 注入让判定偏离了正确判定（$MMDM_GIZMO_HIT_NEAREST）："
                        "正确判定 = " + decision_text(correct) + "，注入后的判定 = " + decision_text(decided) +
                        "（容差 " + float_text(request.tolerance_pixels) + " 像素）。"
                        "票面（票 18 验收 5b 的反证：恒返回最近的手柄）要求这条注入**必须**被抓住。";
        hit.error = hit.violation;
    }
    hit.ok = true;
    return hit;
}

std::string gizmo_hit_json(const GizmoHandleHit &hit) {
    std::string out = "{";
    out += "\"ok\":" + std::string(hit.ok ? "true" : "false");
    out += ",\"mode\":" + json::quote(hit.mode_name);
    out += ",\"px\":" + json::number(hit.px) + ",\"py\":" + json::number(hit.py);
    out += ",\"width\":" + json::integer(hit.width) + ",\"height\":" + json::integer(hit.height);
    out += ",\"handle_pixels\":" + json::number(hit.handle_pixels);
    out += ",\"tolerance_pixels\":" + json::number(hit.tolerance_pixels);
    out += ",\"pivot\":[" + json::number(hit.pivot.x) + "," + json::number(hit.pivot.y) + "," +
           json::number(hit.pivot.z) + "]";
    out += ",\"pivot_screen\":[" + json::number(hit.pivot_screen.x) + "," +
           json::number(hit.pivot_screen.y) + "]";
    out += ",\"view_forward\":[" + json::number(hit.view_forward.x) + "," +
           json::number(hit.view_forward.y) + "," + json::number(hit.view_forward.z) + "]";
    out += ",\"hit\":" + std::string(hit.hit ? "true" : "false");
    out += ",\"handle\":" + json::quote(hit.hit ? hit.handle_name : std::string());
    out += ",\"distance\":";
    out += (hit.distance >= 0.0f) ? json::number(hit.distance) : std::string("null");
    out += ",\"winner_index\":" + json::integer(hit.winner_index);
    out += ",\"degenerate_count\":" + json::integer(hit.degenerate_count);
    out += ",\"injected\":" + std::string(hit.injected ? "true" : "false");
    out += ",\"candidates\":[";
    for (std::size_t i = 0; i < hit.candidates.size(); i++) {
        const GizmoHitCandidate &candidate = hit.candidates[i];
        if (i != 0) out += ",";
        out += "{\"name\":" + json::quote(candidate.name);
        out += ",\"index\":" + json::integer(static_cast<long long>(i));
        out += ",\"axis\":[" + json::number(candidate.axis.x) + "," + json::number(candidate.axis.y) +
               "," + json::number(candidate.axis.z) + "]";
        out += ",\"screen_a\":[" + json::number(candidate.screen_a.x) + "," +
               json::number(candidate.screen_a.y) + "]";
        out += ",\"screen_b\":[" + json::number(candidate.screen_b.x) + "," +
               json::number(candidate.screen_b.y) + "]";
        out += ",\"radius\":";
        out += (candidate.radius >= 0.0f) ? json::number(candidate.radius) : std::string("null");
        out += ",\"distance\":";
        out += (candidate.distance >= 0.0f) ? json::number(candidate.distance) : std::string("null");
        out += ",\"degenerate\":" + std::string(candidate.degenerate ? "true" : "false");
        out += "}";
    }
    out += "]";
    out += ",\"error\":" + json::quote(hit.error);
    out += ",\"violation\":" + json::quote(hit.violation);
    out += "}";
    return out;
}

}  // namespace gui
}  // namespace mmdm
