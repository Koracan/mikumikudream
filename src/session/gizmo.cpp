#include "session/gizmo.h"
#include "core/env.h"

#include "io/json_writer.h"
#include "report/digest.h"

#include <cmath>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr float kEpsilon = 1e-6f;

std::string float_text(float value) { return json::number(value); }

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
    case GizmoHandle::RotateView:
        return Vec3{0.0f, 0.0f, 1.0f};
    }
    return Vec3{0.0f, 0.0f, 1.0f};
}

bool is_plane_handle(GizmoHandle handle) {
    return handle == GizmoHandle::TranslateYZ || handle == GizmoHandle::TranslateZX ||
           handle == GizmoHandle::TranslateXY;
}
bool is_rotate_handle(GizmoHandle handle) {
    return handle == GizmoHandle::RotateX || handle == GizmoHandle::RotateY || handle == GizmoHandle::RotateZ ||
           handle == GizmoHandle::RotateView;
}

bool closest_axis_param(const Ray &ray, const Vec3 &pivot, const Vec3 &axis, float *u_out) {
    const Vec3 w0 = pivot - ray.origin;
    const float a = dot(axis, axis);
    const float b = dot(axis, ray.direction);
    const float c = dot(ray.direction, ray.direction);
    const float d = dot(axis, w0);
    const float e = dot(ray.direction, w0);
    const float denom = a * c - b * b;
    if (std::fabs(denom) < kEpsilon * a * c)
        return false;
    *u_out = (b * e - c * d) / denom;
    return true;
}

bool plane_hit(const Ray &ray, const Vec3 &point, const Vec3 &normal, Vec3 *out) {
    const float denom = dot(normal, ray.direction);
    if (std::fabs(denom) < kEpsilon)
        return false;
    const float t = dot(normal, point - ray.origin) / denom;
    if (!(t > 0.0f))
        return false;
    *out = ray.origin + ray.direction * t;
    return true;
}

float snap_value(float value, float step) {
    if (!(step > 0.0f))
        return value;
    return std::round(value / step) * step;
}

Vec3 expected_axis(const GizmoDragRequest &request) {
    const Vec3 forward = normalize(request.view_forward);
    if (request.handle == GizmoHandle::RotateView)
        return forward;
    const Vec3 canonical = normalize(quat_rotate(request.basis, canonical_direction(request.handle)));
    if (request.constraint != GizmoConstraint::View)
        return canonical;
    if (is_plane_handle(request.handle))
        return forward;
    const Vec3 projected = canonical - forward * dot(forward, canonical);
    return normalize(projected);
}

std::string vec3_text(const Vec3 &value) {
    return "(" + float_text(value.x) + ", " + float_text(value.y) + ", " + float_text(value.z) + ")";
}

}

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
    if (text == "world") {
        *out = GizmoSpace::World;
        return true;
    }
    if (text == "local") {
        *out = GizmoSpace::Local;
        return true;
    }
    return false;
}
bool parse_gizmo_constraint(const std::string &text, GizmoConstraint *out) {
    if (text == "axis") {
        *out = GizmoConstraint::Axis;
        return true;
    }
    if (text == "plane") {
        *out = GizmoConstraint::Plane;
        return true;
    }
    if (text == "view") {
        *out = GizmoConstraint::View;
        return true;
    }
    return false;
}
bool parse_select_mode(const std::string &text, SelectMode *out) {
    if (text == "replace") {
        *out = SelectMode::Replace;
        return true;
    }
    if (text == "add") {
        *out = SelectMode::Add;
        return true;
    }
    if (text == "remove") {
        *out = SelectMode::Remove;
        return true;
    }
    return false;
}
const char *gizmo_handle_name(GizmoHandle handle) {
    switch (handle) {
    case GizmoHandle::TranslateX:
        return "translate_x";
    case GizmoHandle::TranslateY:
        return "translate_y";
    case GizmoHandle::TranslateZ:
        return "translate_z";
    case GizmoHandle::TranslateYZ:
        return "translate_yz";
    case GizmoHandle::TranslateZX:
        return "translate_zx";
    case GizmoHandle::TranslateXY:
        return "translate_xy";
    case GizmoHandle::RotateX:
        return "rotate_x";
    case GizmoHandle::RotateY:
        return "rotate_y";
    case GizmoHandle::RotateZ:
        return "rotate_z";
    case GizmoHandle::RotateView:
        return "rotate_view";
    }
    return "?";
}
bool gizmo_handle_is_rotate(GizmoHandle handle) {
    switch (handle) {
    case GizmoHandle::RotateX:
    case GizmoHandle::RotateY:
    case GizmoHandle::RotateZ:
    case GizmoHandle::RotateView:
        return true;
    case GizmoHandle::TranslateX:
    case GizmoHandle::TranslateY:
    case GizmoHandle::TranslateZ:
    case GizmoHandle::TranslateYZ:
    case GizmoHandle::TranslateZX:
    case GizmoHandle::TranslateXY:
        return false;
    }
    return false;
}
const char *gizmo_space_name(GizmoSpace space) { return space == GizmoSpace::World ? "world" : "local"; }
const char *gizmo_constraint_name(GizmoConstraint constraint) {
    switch (constraint) {
    case GizmoConstraint::Axis:
        return "axis";
    case GizmoConstraint::Plane:
        return "plane";
    case GizmoConstraint::View:
        return "view";
    }
    return "?";
}
const char *select_mode_name(SelectMode mode) {
    switch (mode) {
    case SelectMode::Replace:
        return "replace";
    case SelectMode::Add:
        return "add";
    case SelectMode::Remove:
        return "remove";
    }
    return "?";
}
std::string gizmo_handle_list() {
    return "translate_x|translate_y|translate_z|translate_yz|translate_zx|translate_xy|"
           "rotate_x|rotate_y|rotate_z|rotate_view";
}
std::string select_mode_list() { return "replace|add|remove"; }

Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis) {
    return normalize(quat_rotate(basis, canonical_direction(handle)));
}

GizmoDragOutcome gizmo_drag(const GizmoDragRequest &request, const Ray &ray) {
    GizmoDragOutcome outcome;
    outcome.axis_name = gizmo_handle_name(request.handle);

    const bool rotate = is_rotate_handle(request.handle);

    GizmoConstraint effective = request.constraint;
    if (request.ignore_constraint)
        effective = GizmoConstraint::Axis;
    outcome.used_constraint = effective;

    Vec3 axis = (request.handle == GizmoHandle::RotateView) ? normalize(request.view_forward)
                                                            : gizmo_handle_axis(request.handle, request.basis);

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
            outcome.error =
                "[FAIL] gizmo: the translation handle " + std::string(gizmo_handle_name(request.handle)) +
                " with constraint=axis is undefined (a plane handle has no single axis). Either use constraint=plane,"
                " or switch to an axis handle (" +
                gizmo_handle_list() + ") - it must not silently degrade into another path.";
            return outcome;
        }
        Vec3 displacement;
        Vec3 used_axis = axis;
        if (effective == GizmoConstraint::Axis) {
            float u0 = 0.0f;
            float u1 = 0.0f;
            if (!closest_axis_param(request.start_ray, request.pivot, axis, &u0) ||
                !closest_axis_param(ray, request.pivot, axis, &u1)) {
                outcome.error =
                    "[FAIL] gizmo: the handle axis " + vec3_text(axis) +
                    " is parallel to the ray - the handle parameter cannot be computed (drag from another angle). No delta is guessed.";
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
            if (!plane_hit(request.start_ray, request.pivot, axis, &p0) || !plane_hit(ray, request.pivot, axis, &p1)) {
                outcome.error =
                    "[FAIL] gizmo: the handle plane (normal " + vec3_text(axis) +
                    ") is parallel to the ray or its intersection is behind - no point on the plane can be obtained.";
                return outcome;
            }
            displacement = p1 - p0;
        } else {
            const Vec3 forward = normalize(request.view_forward);
            if (is_plane_handle(request.handle)) {
                Vec3 p0, p1;
                if (!plane_hit(request.start_ray, request.pivot, forward, &p0) ||
                    !plane_hit(ray, request.pivot, forward, &p1)) {
                    outcome.error =
                        "[FAIL] gizmo: the view plane is parallel to the ray - no point on the plane can be obtained.";
                    return outcome;
                }
                displacement = p1 - p0;
                used_axis = forward;
            } else {
                const Vec3 projected = axis - forward * dot(forward, axis);
                if (length(projected) < kEpsilon) {
                    outcome.error =
                        "[FAIL] gizmo: the handle axis " + vec3_text(axis) +
                        " is parallel to the line of sight - projecting onto the view plane degenerates to a point (constraint=view is undefined here).";
                    return outcome;
                }
                used_axis = normalize(projected);
                float u0 = 0.0f;
                float u1 = 0.0f;
                if (!closest_axis_param(request.start_ray, request.pivot, used_axis, &u0) ||
                    !closest_axis_param(ray, request.pivot, used_axis, &u1)) {
                    outcome.error =
                        "[FAIL] gizmo: the handle axis projected onto the view plane is parallel to the ray - the handle parameter cannot be computed.";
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
        //   产出的是世界那一份位移，不是键空间的数：坐标系只决定手柄画在哪三根轴上（GizmoSpace 之后
        //   不再承担除一次父骨旋转的职责），换算在 gizmo_key_space 那一处、只做一次。
        outcome.world_translate = displacement;
        outcome.component_snap = (request.snap > 0.0f && effective != GizmoConstraint::Axis) ? request.snap : 0.0f;
        outcome.axis = used_axis;
    } else {
        outcome.rotates = true;
        Vec3 world_axis = axis;
        if (request.handle == GizmoHandle::RotateView) {
            if (request.constraint != GizmoConstraint::View) {
                outcome.error = "[FAIL] gizmo: rotate_view only accepts constraint=view (it rotates the line of sight);"
                                " constraint=" +
                                std::string(gizmo_constraint_name(request.constraint)) + " is undefined here.";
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
            outcome.error = "[FAIL] gizmo: the rotation plane (normal " + vec3_text(world_axis) +
                            ") is parallel to the ray or its intersection is behind - no angle can be determined.";
            return outcome;
        }
        const Vec3 r0 = v0 - request.pivot;
        const Vec3 r1 = v1 - request.pivot;
        if (length(r0) < kEpsilon || length(r1) < kEpsilon) {
            outcome.error =
                "[FAIL] gizmo: the intersection of the ray with the rotation plane lies on the pivot - no angle can be determined (is the pivot outside the view frustum?)";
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
        outcome.axis = world_axis;
    }

    outcome.ok = true;

    if (axis_injected || request.ignore_constraint) {
        const Vec3 expected = expected_axis(request);
        const bool axis_matches =
            (outcome.axis.x == expected.x && outcome.axis.y == expected.y && outcome.axis.z == expected.z);
        const bool constraint_matches = (outcome.used_constraint == request.constraint);
        if (!axis_matches || !constraint_matches) {
            outcome.violation =
                "[FAIL] gizmo: the injection made the drag deviate from the REQUESTED mathematics: requested handle=" +
                std::string(gizmo_handle_name(request.handle)) +
                " space=" + std::string(gizmo_space_name(request.space)) +
                " constraint=" + std::string(gizmo_constraint_name(request.constraint)) +
                ", but the axis actually used is axis=" + vec3_text(outcome.axis) + " (expected " +
                vec3_text(expected) + ") constraint=" + std::string(gizmo_constraint_name(outcome.used_constraint)) +
                " (this run was told to open: " + request.injected_seams +
                "). The ticket (counter-proof of acceptance 2: a swapped axis / an ignored constraint mode) requires that both injections MUST be caught.";
            outcome.error = outcome.violation;
        }
    }
    return outcome;
}

GizmoKeySpace gizmo_key_space(const GizmoTransform &start, const GizmoDragOutcome &drag,
                              const Quat &parent_world_rotation) {
    GizmoKeySpace out;
    const Quat to_key_space = quat_conjugate(quat_normalize(parent_world_rotation));
    if (drag.rotates) {
        const Vec3 key_axis = quat_rotate(to_key_space, drag.axis);
        out.transform.rotate = quat_normalize(quat_mul(quat_from_axis_angle(key_axis, drag.amount), start.rotate));
        out.snapped = drag.snapped;
        return out;
    }
    Vec3 delta = quat_rotate(to_key_space, drag.world_translate);
    if (drag.component_snap > 0.0f) {
        const float sx = snap_value(delta.x, drag.component_snap);
        const float sy = snap_value(delta.y, drag.component_snap);
        const float sz = snap_value(delta.z, drag.component_snap);
        out.snapped = (sx != delta.x || sy != delta.y || sz != delta.z);
        delta = Vec3{sx, sy, sz};
    }
    out.transform.translate = start.translate + delta;
    return out;
}

std::string gizmo_transform_sha256(const GizmoTransform &transform) {
    const float values[7] = {transform.translate.x, transform.translate.y, transform.translate.z, transform.rotate.x,
                             transform.rotate.y,    transform.rotate.z,    transform.rotate.w};
    return sha256_of_floats(values, 7);
}

std::string gizmo_transform_json(const GizmoTransform &transform) {
    return "{\"translate\":[" + json::number(transform.translate.x) + "," + json::number(transform.translate.y) + "," +
           json::number(transform.translate.z) + "],\"rotate\":[" + json::number(transform.rotate.x) + "," +
           json::number(transform.rotate.y) + "," + json::number(transform.rotate.z) + "," +
           json::number(transform.rotate.w) + "]}";
}

namespace {

constexpr float kDegeneratePixels = 1.0f;

float distance_point_segment_pixels(const Vec2 &p, const Vec2 &a, const Vec2 &b) {
    const float vx = b.x - a.x;
    const float vy = b.y - a.y;
    const float wx = p.x - a.x;
    const float wy = p.y - a.y;
    const float vv = vx * vx + vy * vy;
    float s = 0.0f;
    if (vv > kEpsilon) {
        s = (wx * vx + wy * vy) / vv;
        if (s < 0.0f)
            s = 0.0f;
        if (s > 1.0f)
            s = 1.0f;
    }
    const float dx = p.x - (a.x + vx * s);
    const float dy = p.y - (a.y + vy * s);
    return std::sqrt(dx * dx + dy * dy);
}

bool parse_bool_env(const char *name, bool *out) {
    const char *text = mmdm::environment(name);
    if (text == nullptr || *text == '\0')
        return false;
    if (std::strcmp(text, "1") == 0 || std::strcmp(text, "true") == 0) {
        *out = true;
        return true;
    }
    if (std::strcmp(text, "0") == 0 || std::strcmp(text, "false") == 0) {
        *out = false;
        return true;
    }
    return false;
}

std::string decision_text(const GizmoHandleHit &hit) {
    if (!hit.hit)
        return "miss";
    return std::string(gizmo_handle_name(hit.handle)) + " d=" + float_text(hit.distance) + " pixels";
}

}

bool parse_gizmo_handle_mode(const std::string &text, GizmoHandleMode *out) {
    if (text == "translate") {
        *out = GizmoHandleMode::Translate;
        return true;
    }
    if (text == "rotate") {
        *out = GizmoHandleMode::Rotate;
        return true;
    }
    return false;
}
const char *gizmo_handle_mode_name(GizmoHandleMode mode) {
    return mode == GizmoHandleMode::Translate ? "translate" : "rotate";
}
std::string gizmo_handle_mode_list() { return "translate|rotate"; }

std::string gizmo_drag_grab_syntax_text() {
    return "drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1> "
           "grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>";
}

std::string gizmo_op_syntax_text() {
    return std::string("pick:<x>,<y> select:<bone> hit:<mode>:<x>,<y>") + gizmo_drag_grab_syntax_text() + " " +
           std::string("scrub:<frame> keypose:<bone>:<frame> "
                       "setkey:<bone>:<frame>:<tx>,<ty>,<tz>:<rx>,<ry>,<rz>,<rw> delkey:<bone>:<frame> undo redo; ") +
           "mode=" + gizmo_handle_mode_list() + " handle=" + gizmo_handle_list() +
           " space=world|local constraint=axis|plane|view snap=0 means no snapping";
}

std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode) {
    if (mode == GizmoHandleMode::Translate) {
        return {GizmoHandle::TranslateX, GizmoHandle::TranslateY, GizmoHandle::TranslateZ};
    }
    return {GizmoHandle::RotateX, GizmoHandle::RotateY, GizmoHandle::RotateZ, GizmoHandle::RotateView};
}

bool project_world_to_pixel(const Mat4 &view, const Mat4 &projection, int width, int height, const Vec3 &point,
                            Vec2 *out, std::string *error) {
    const auto fail = [error](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    if (out == nullptr)
        return fail("no output pixel given");
    if (width <= 0 || height <= 0)
        return fail("viewport pixels must be non-zero, got " + std::to_string(width) + "x" + std::to_string(height));
    const float p00 = projection.m[0];
    const float p11 = projection.m[5];
    if (p00 == 0.0f || p11 == 0.0f)
        return fail("the projection matrix is degenerate (m[0] or m[5] is 0): it cannot be projected");

    const Vec3 camera = mat4_transform_point(view, point);
    const bool orthographic = (projection.m[15] != 0.0f);
    float ndc_x = 0.0f;
    float ndc_y = 0.0f;
    if (orthographic) {
        ndc_x = p00 * camera.x;
        ndc_y = p11 * camera.y;
    } else {
        if (!(camera.z > 0.0f)) {
            return fail("the point (" + float_text(point.x) + ", " + float_text(point.y) + ", " + float_text(point.z) +
                        ") is BEHIND the camera (camera space z = " + float_text(camera.z) +
                        " <= 0): under a perspective projection it has no pixel");
        }
        ndc_x = p00 * camera.x / camera.z;
        ndc_y = p11 * camera.y / camera.z;
    }
    out->x = (ndc_x + 1.0f) * 0.5f * static_cast<float>(width);
    out->y = (1.0f - ndc_y) * 0.5f * static_cast<float>(height);
    return true;
}

GizmoHandleHit decide_handle_hit_core(const GizmoHitRequest &request, const std::vector<GizmoHitCandidate> &candidates,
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
        if (candidate.degenerate || candidate.distance < 0.0f)
            continue;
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
            *warn_line =
                "[WARN] gizmo hit: $MMDM_GIZMO_HIT_NEAREST=1 is injected: the verdict IGNORES the tolerance and"
                " always returns the nearest handle (even grabbing no handle at all is ignored). This is a TEST INJECTION"
                " (counter-proof: always returning the nearest handle must go red), not a normal path.";
        }
    }
    return nearest;
}

GizmoHandleGeometry gizmo_handle_geometry(const GizmoHitRequest &request) {
    GizmoHandleGeometry out;
    out.mode = request.mode;
    out.width = request.width;
    out.height = request.height;
    out.handle_pixels = request.handle_pixels;
    out.tolerance_pixels = request.tolerance_pixels;
    out.pivot = request.pivot;
    out.basis = request.basis;

    const auto fail = [&out](const std::string &message) {
        out.error = message;
        return out;
    };
    if (!(request.handle_pixels > 0.0f)) {
        return fail("[FAIL] gizmo hit: the handle length must be > 0 pixels (got " + float_text(request.handle_pixels) +
                    ")");
    }
    if (!(request.tolerance_pixels >= 0.0f)) {
        return fail("[FAIL] gizmo hit: the hit tolerance must be >= 0 pixels (got " +
                    float_text(request.tolerance_pixels) + ")");
    }
    std::string why;
    if (!project_world_to_pixel(request.view, request.projection, request.width, request.height, request.pivot,
                                &out.pivot_screen, &why)) {
        return fail("[FAIL] gizmo hit: the pivot (" + vec3_text(request.pivot) +
                    ") does not project to screen coordinates:" + why);
    }
    const Mat4 world = mat4_inverse_rigid(request.view);
    out.view_forward = normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));

    const Vec3 pivot_camera = mat4_transform_point(request.view, request.pivot);
    const float p11 = request.projection.m[5];
    const bool orthographic = (request.projection.m[15] != 0.0f);
    const float height_f = static_cast<float>(request.height);
    if (p11 == 0.0f || height_f <= 0.0f) {
        return fail(
            "[FAIL] gizmo hit: the projection matrix / viewport height is degenerate (p11 = " + float_text(p11) +
            ", height = " + std::to_string(request.height) + "): the world length of the handle cannot be computed");
    }
    const float world_per_pixel = orthographic ? (2.0f / (p11 * height_f)) : (2.0f * pivot_camera.z / (p11 * height_f));
    if (!(world_per_pixel > 0.0f)) {
        return fail(
            "[FAIL] gizmo hit: the pivot is BEHIND the camera (camera space z = " + float_text(pivot_camera.z) +
            " <= 0): under a perspective projection the world length of the handle cannot be computed and there is no pixel to click");
    }
    const float handle_world_length = request.handle_pixels * world_per_pixel;

    for (GizmoHandle handle : gizmo_handle_mode_handles(request.mode)) {
        GizmoHitCandidate candidate;
        candidate.handle = handle;
        candidate.name = gizmo_handle_name(handle);
        if (handle == GizmoHandle::RotateView) {
            candidate.axis = out.view_forward;
            candidate.screen_a = out.pivot_screen;
            candidate.radius = request.handle_pixels;
            candidate.screen_b = Vec2{out.pivot_screen.x + request.handle_pixels, out.pivot_screen.y};
            out.candidates.push_back(candidate);
            continue;
        }
        candidate.axis = gizmo_handle_axis(handle, request.basis);
        Vec2 endpoint;
        if (!project_world_to_pixel(request.view, request.projection, request.width, request.height,
                                    request.pivot + candidate.axis * handle_world_length, &endpoint, &why)) {
            candidate.degenerate = true;
            candidate.distance = -1.0f;
            out.degenerate_count++;
            out.candidates.push_back(candidate);
            continue;
        }
        const float dx = endpoint.x - out.pivot_screen.x;
        const float dy = endpoint.y - out.pivot_screen.y;
        const float length_pixels = std::sqrt(dx * dx + dy * dy);
        candidate.screen_a = out.pivot_screen;
        candidate.screen_b = endpoint;
        if (length_pixels < kDegeneratePixels) {
            candidate.degenerate = true;
            candidate.distance = -1.0f;
            out.degenerate_count++;
            out.candidates.push_back(candidate);
            continue;
        }
        out.candidates.push_back(candidate);
    }
    out.ok = true;
    return out;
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
    const GizmoHandleGeometry geometry = gizmo_handle_geometry(request);
    if (!geometry.ok)
        return fail(geometry.error);
    hit.pivot_screen = geometry.pivot_screen;
    hit.view_forward = geometry.view_forward;
    hit.degenerate_count = geometry.degenerate_count;
    hit.candidates = geometry.candidates;

    for (GizmoHitCandidate &candidate : hit.candidates) {
        if (candidate.degenerate)
            continue;
        if (candidate.radius > 0.0f) { // 视图旋转那一格是圆环：点得中的是环，不是半径那一段。
            const float dx = px - candidate.screen_a.x;
            const float dy = py - candidate.screen_a.y;
            candidate.distance = std::fabs(std::sqrt(dx * dx + dy * dy) - candidate.radius);
            continue;
        }
        candidate.distance = distance_point_segment_pixels(Vec2{px, py}, candidate.screen_a, candidate.screen_b);
    }

    const GizmoHandleHit correct = decide_handle_hit_core(request, hit.candidates, false);
    std::string injection_warning;
    const bool nearest = gizmo_hit_injection_active(&injection_warning);
    hit.injected = nearest;
    const GizmoHandleHit decided = nearest ? decide_handle_hit_core(request, hit.candidates, true) : correct;
    hit.hit = decided.hit;
    hit.handle = decided.handle;
    hit.handle_name = decided.handle_name;
    hit.distance = decided.distance;
    hit.winner_index = decided.winner_index;
    if (nearest && (decided.hit != correct.hit || decided.handle != correct.handle)) {
        hit.violation =
            "[FAIL] gizmo hit: the injection made the verdict deviate from the correct verdict ($MMDM_GIZMO_HIT_NEAREST):"
            " correct verdict = " +
            decision_text(correct) + ", verdict after the injection = " + decision_text(decided) + " (tolerance " +
            float_text(request.tolerance_pixels) +
            " pixels)."
            " The ticket (counter-proof of acceptance 5b: always returning the nearest handle) requires that this injection MUST be caught.";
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
    out += ",\"pivot_screen\":[" + json::number(hit.pivot_screen.x) + "," + json::number(hit.pivot_screen.y) + "]";
    out += ",\"view_forward\":[" + json::number(hit.view_forward.x) + "," + json::number(hit.view_forward.y) + "," +
           json::number(hit.view_forward.z) + "]";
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
        if (i != 0)
            out += ",";
        out += "{\"name\":" + json::quote(candidate.name);
        out += ",\"index\":" + json::integer(static_cast<long long>(i));
        out += ",\"axis\":[" + json::number(candidate.axis.x) + "," + json::number(candidate.axis.y) + "," +
               json::number(candidate.axis.z) + "]";
        out += ",\"screen_a\":[" + json::number(candidate.screen_a.x) + "," + json::number(candidate.screen_a.y) + "]";
        out += ",\"screen_b\":[" + json::number(candidate.screen_b.x) + "," + json::number(candidate.screen_b.y) + "]";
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

}
}
