#include "session/gizmo.h"
#include "core/env.h"

#include "core/camera.h"
#include "core/text_builder.h"
#include "report/digest.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace mmdm {
namespace values {
namespace {

constexpr float kEpsilon = 1e-6f;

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
    case GizmoHandle::TranslateView:
    case GizmoHandle::RotateZ:
    case GizmoHandle::RotateView:
        return Vec3{0.0f, 0.0f, 1.0f};
    }
    return Vec3{0.0f, 0.0f, 1.0f};
}

bool is_plane_handle(GizmoHandle handle) {
    return handle == GizmoHandle::TranslateYZ || handle == GizmoHandle::TranslateZX ||
           handle == GizmoHandle::TranslateXY || handle == GizmoHandle::TranslateView;
}
bool is_rotate_handle(GizmoHandle handle) {
    return handle == GizmoHandle::RotateX || handle == GizmoHandle::RotateY || handle == GizmoHandle::RotateZ ||
           handle == GizmoHandle::RotateView;
}

bool closest_axis_param(const session::Ray &ray, const Vec3 &pivot, const Vec3 &axis, float *u_out) {
    const Vec3 w0 = pivot - ray.origin;
    const float a = dot(axis, axis);
    const float b = dot(axis, ray.direction);
    const float c = dot(ray.direction, ray.direction);
    const float d = dot(axis, w0);
    const float e = dot(ray.direction, w0);
    const float denom = a * c - b * b;
    if (!(std::fabs(denom) > 1.0e-5f * a * c))
        return false;
    *u_out = (b * e - c * d) / denom;
    return true;
}

bool plane_hit(const session::Ray &ray, const Vec3 &point, const Vec3 &normal, Vec3 *out) {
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

struct PlaneAxes {
    Vec3 u;
    Vec3 v;
};

PlaneAxes canonical_plane_axes(GizmoHandle handle, const Quat &basis) {
    Vec3 u{1.0f, 0.0f, 0.0f};
    Vec3 v{0.0f, 1.0f, 0.0f};
    switch (handle) {
    case GizmoHandle::TranslateYZ:
        u = Vec3{0.0f, 1.0f, 0.0f};
        v = Vec3{0.0f, 0.0f, 1.0f};
        break;
    case GizmoHandle::TranslateZX:
        u = Vec3{0.0f, 0.0f, 1.0f};
        v = Vec3{1.0f, 0.0f, 0.0f};
        break;
    case GizmoHandle::TranslateXY:
    case GizmoHandle::TranslateView:
        u = Vec3{1.0f, 0.0f, 0.0f};
        v = Vec3{0.0f, 1.0f, 0.0f};
        break;
    case GizmoHandle::TranslateX:
    case GizmoHandle::RotateX:
        u = Vec3{0.0f, 1.0f, 0.0f};
        v = Vec3{0.0f, 0.0f, 1.0f};
        break;
    case GizmoHandle::TranslateY:
    case GizmoHandle::RotateY:
        u = Vec3{0.0f, 0.0f, 1.0f};
        v = Vec3{1.0f, 0.0f, 0.0f};
        break;
    case GizmoHandle::TranslateZ:
    case GizmoHandle::RotateZ:
    case GizmoHandle::RotateView:
        u = Vec3{1.0f, 0.0f, 0.0f};
        v = Vec3{0.0f, 1.0f, 0.0f};
        break;
    }
    return PlaneAxes{normalize(quat_rotate(basis, u)), normalize(quat_rotate(basis, v))};
}

void view_axes_of(const GizmoDragRequest &request, Vec3 *right, Vec3 *up, Vec3 *forward) {
    Vec3 f = normalize(request.view_forward);
    if (length(f) < kEpsilon)
        f = Vec3{0.0f, 0.0f, 1.0f};
    Vec3 r = request.view_right;
    Vec3 u = request.view_up;
    if (length(r) < kEpsilon || length(u) < kEpsilon) {
        Vec3 hint{0.0f, 1.0f, 0.0f};
        if (std::fabs(dot(f, hint)) > 0.98f)
            hint = Vec3{1.0f, 0.0f, 0.0f};
        r = normalize(cross(f, hint));
        u = normalize(cross(r, f));
    } else {
        r = normalize(r);
        u = normalize(u);
    }
    *right = r;
    *up = u;
    *forward = f;
}

bool project_point_of(const GizmoDragRequest &request, const Vec3 &world, Vec2 *out) {
    if (request.width <= 0 || request.height <= 0)
        return false;
    return project_world_to_pixel(request.view, request.projection, request.width, request.height, world, out, nullptr);
}

Vec2 pixel_delta(const Vec2 &from, const Vec2 &to) { return Vec2{to.x - from.x, to.y - from.y}; }

float pixel_length(const Vec2 &v) { return std::sqrt(v.x * v.x + v.y * v.y); }

bool pseudo_pixel_of_ray(const GizmoDragRequest &request, const session::Ray &ray, const Vec3 &right, const Vec3 &up,
                         const Vec3 &forward, Vec2 *out) {
    Vec3 point;
    if (!plane_hit(ray, request.pivot, forward, &point))
        return false;
    const Vec3 offset = point - request.pivot;
    *out = Vec2{dot(offset, right), -dot(offset, up)};
    return true;
}

bool screen_axis_amount(const GizmoDragRequest &request, const session::Ray &ray, const Vec3 &axis, float *out) {
    if (request.has_screen) {
        Vec2 pivot_px;
        bool pivot_ok = project_point_of(request, request.pivot, &pivot_px);
        const float scale = request.world_per_pixel > 0.0f ? request.world_per_pixel : 1.0f;
        Vec2 end_px;
        if (pivot_ok && project_point_of(request, request.pivot + axis * scale, &end_px)) {
            const Vec2 along = pixel_delta(pivot_px, end_px);
            const float length_px = pixel_length(along);
            if (length_px > 1.0e-3f) {
                const Vec2 move = pixel_delta(request.start_pixel, request.current_pixel);
                const float projected = (move.x * along.x + move.y * along.y) / length_px;
                *out = projected * scale / length_px;
                return true;
            }
        }
        float world_per_pixel = request.world_per_pixel;
        if (!(world_per_pixel > 0.0f) && request.height > 0)
            (void)world_per_pixel_at(request.view, request.projection, request.height, request.pivot, &world_per_pixel,
                                     nullptr);
        if (world_per_pixel > 0.0f) {
            const Vec2 move = pixel_delta(request.start_pixel, request.current_pixel);
            *out = -move.y * world_per_pixel;
            return true;
        }
    }
    Vec3 right;
    Vec3 up;
    Vec3 forward;
    view_axes_of(request, &right, &up, &forward);
    Vec3 p0;
    Vec3 p1;
    if (!plane_hit(request.start_ray, request.pivot, forward, &p0) || !plane_hit(ray, request.pivot, forward, &p1))
        return false;
    *out = dot(p1 - p0, up);
    return true;
}

bool screen_plane_delta(const GizmoDragRequest &request, const session::Ray &, const Vec3 &u, const Vec3 &v,
                        const Vec3 &, Vec3 *out) {
    if (!(request.has_screen && request.world_per_pixel > 0.0f))
        return false;
    Vec2 pivot_px;
    Vec2 u_px;
    Vec2 v_px;
    if (!project_point_of(request, request.pivot, &pivot_px) ||
        !project_point_of(request, request.pivot + u * request.world_per_pixel, &u_px) ||
        !project_point_of(request, request.pivot + v * request.world_per_pixel, &v_px))
        return false;
    const Vec2 du = pixel_delta(pivot_px, u_px);
    const Vec2 dv = pixel_delta(pivot_px, v_px);
    const float lu = pixel_length(du);
    const float lv = pixel_length(dv);
    const Vec2 move = pixel_delta(request.start_pixel, request.current_pixel);
    const float det = du.x * dv.y - du.y * dv.x;
    if (lu * lv > 1.0e-8f && std::fabs(det) > 0.05f * lu * lv) {
        const float cu = (move.x * dv.y - move.y * dv.x) / det;
        const float cv = (du.x * move.y - du.y * move.x) / det;
        *out = u * cu + v * cv;
        return true;
    }
    if (lu < 1.0e-5f && lv < 1.0e-5f)
        return false;
    Vec3 primary = u;
    Vec3 other = v;
    Vec2 projected = du;
    float projected_length = lu;
    if (lv > lu) {
        primary = v;
        other = u;
        projected = dv;
        projected_length = lv;
    }
    if (projected_length < 1.0e-5f)
        return false;
    const Vec2 unit{projected.x / projected_length, projected.y / projected_length};
    const float primary_amount = (move.x * unit.x + move.y * unit.y) * request.world_per_pixel / projected_length;
    const Vec2 perpendicular{-unit.y, unit.x};
    const float residual = move.x * perpendicular.x + move.y * perpendicular.y;
    const float other_amount = residual * request.world_per_pixel;
    *out = primary * primary_amount + other * other_amount;
    return true;
}

float fallback_rotation_delta(const GizmoDragRequest &request, const session::Ray &prev_ray, const session::Ray &ray,
                              const Vec3 &axis, const Vec2 &pivot_px, const Vec2 &prev_px, const Vec2 &cur_px,
                              bool screen_units, float world_per_pixel) {
    Vec3 right;
    Vec3 up;
    Vec3 forward;
    view_axes_of(request, &right, &up, &forward);
    (void)prev_ray;
    (void)ray;
    const float wpp = screen_units && world_per_pixel > 0.0f ? world_per_pixel : 1.0f;
    const float axis_along_view = std::fabs(dot(axis, forward));
    Vec3 radial;
    if (axis_along_view < 0.15f) {
        const float radius_px = screen_units ? kGizmoHandlePixels : 1.0f;
        radial = -forward * (radius_px * wpp);
    } else {
        const Vec2 from_pivot = pixel_delta(pivot_px, cur_px);
        const float distance_px = pixel_length(from_pivot);
        const float min_px = screen_units ? 8.0f : 1.0e-4f;
        Vec2 clamped = from_pivot;
        if (distance_px < min_px) {
            if (distance_px > 1.0e-6f)
                clamped = Vec2{from_pivot.x * (min_px / distance_px), from_pivot.y * (min_px / distance_px)};
            else
                clamped = Vec2{min_px, 0.0f};
        }
        radial = right * (clamped.x * wpp) - up * (clamped.y * wpp);
    }
    const Vec3 velocity = cross(axis, radial);
    const Vec2 derivative{dot(velocity, right) / wpp, -dot(velocity, up) / wpp};
    const float denominator = derivative.x * derivative.x + derivative.y * derivative.y;
    if (!(denominator > 1.0e-8f))
        return 0.0f;
    const Vec2 move = pixel_delta(prev_px, cur_px);
    return (move.x * derivative.x + move.y * derivative.y) / denominator;
}

//  这一次手势的约束是哪一个。
GizmoConstraint effective_constraint(const GizmoDragRequest &request) { return request.constraint; }

std::string vec3_text(const Vec3 &value) {
    return TextBuilder()
        .literal("(")
        .number(value.x)
        .literal(", ")
        .number(value.y)
        .literal(", ")
        .number(value.z)
        .literal(")")
        .take();
}

}

const std::vector<std::string> &select_mode_names() {
    static const std::vector<std::string> names = {"replace", "add", "remove"};
    return names;
}

bool parse_select_mode(const std::string &text, SelectMode *out) {
    const auto &names = select_mode_names();
    for (std::size_t i = 0; i < names.size(); ++i) {
        if (text == names[i]) {
            *out = static_cast<SelectMode>(i);
            return true;
        }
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
    case GizmoHandle::TranslateView:
        return "translate_view";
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
    case GizmoHandle::TranslateView:
        return false;
    }
    return false;
}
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
    const auto &names = select_mode_names();
    const auto index = static_cast<std::size_t>(mode);
    return index < names.size() ? names[index].c_str() : "?";
}
std::string gizmo_handle_list() {
    return "translate_x|translate_y|translate_z|translate_yz|translate_zx|translate_xy|"
           "translate_view|rotate_x|rotate_y|rotate_z|rotate_view";
}

Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis) {
    return normalize(quat_rotate(basis, canonical_direction(handle)));
}

Vec3 gizmo_rotation_axis(const GizmoDragRequest &request, bool *request_named_axis) {
    const bool named =
        request.handle != GizmoHandle::RotateView && effective_constraint(request) != GizmoConstraint::View;
    if (request_named_axis != nullptr)
        *request_named_axis = named;
    if (length(request.turn_around) > 0.0f)
        return normalize(request.turn_around);
    if (!named)
        return normalize(request.view_forward);
    return gizmo_handle_axis(request.handle, request.basis);
}

Vec3 gizmo_key_axis(const Vec3 &world_axis, const Quat &parent_world_rotation) {
    return quat_rotate(quat_conjugate(quat_normalize(parent_world_rotation)), world_axis);
}

Vec3 gizmo_world_axis(const Vec3 &key_axis, const Quat &parent_world_rotation) {
    return quat_rotate(quat_normalize(parent_world_rotation), key_axis);
}

GizmoDragOutcome gizmo_drag(const GizmoDragRequest &request, const session::Ray &ray) {
    GizmoDragOutcome outcome;
    outcome.axis_name = gizmo_handle_name(request.handle);
    const bool rotate = is_rotate_handle(request.handle);
    const GizmoConstraint effective = effective_constraint(request);
    outcome.used_constraint = effective;
    outcome.precision = request.precision;
    outcome.snap_step = request.snap;
    outcome.numeric = request.has_numeric;

    if (rotate) {
        if (request.handle == GizmoHandle::RotateView && request.constraint != GizmoConstraint::View) {
            outcome.error = TextBuilder()
                                .literal("[FAIL] gizmo: rotate_view only accepts constraint=view (it rotates the line"
                                         " of sight); constraint=")
                                .literal(gizmo_constraint_name(request.constraint))
                                .literal(" is undefined here.")
                                .take();
            return outcome;
        }
        const Vec3 world_axis = gizmo_rotation_axis(request);
        if (length(request.turn_around) > 0.0f)
            outcome.axis_name = "fixed";
        else if (request.handle == GizmoHandle::RotateView || effective == GizmoConstraint::View)
            outcome.axis_name = "view";
        outcome.rotates = true;
        if (request.has_numeric) {
            const float angle = request.numeric_value * kPi / 180.0f;
            outcome.axis = world_axis;
            outcome.amount = angle;
            outcome.raw_amount = angle;
            outcome.effective_amount = angle;
            outcome.ok = true;
            return outcome;
        }
        const float factor = request.precision ? 0.1f : 1.0f;
        const bool incremental = request.has_previous;
        const session::Ray prev_ray = incremental ? request.previous_ray : request.start_ray;
        const float center_eps = request.has_screen && request.world_per_pixel > 0.0f
                                     ? std::max(request.world_per_pixel * 2.0f, 1.0e-5f)
                                     : 1.0e-4f;
        const auto plane_point = [&](const session::Ray &one, Vec3 *point) {
            if (!plane_hit(one, request.pivot, world_axis, point))
                return false;
            const float along = std::fabs(dot(normalize(world_axis), normalize(one.direction)));
            if (along < 0.15f)
                return false;
            return length(*point - request.pivot) > center_eps;
        };
        Vec3 v0;
        Vec3 v1;
        float delta = 0.0f;
        if (plane_point(prev_ray, &v0) && plane_point(ray, &v1)) {
            const Vec3 r0 = v0 - request.pivot;
            const Vec3 r1 = v1 - request.pivot;
            delta = std::atan2(dot(world_axis, cross(r0, r1)), dot(r0, r1));
        } else if (request.has_screen) {
            Vec2 pivot_px;
            if (!project_point_of(request, request.pivot, &pivot_px))
                pivot_px = request.pivot_pixel;
            const Vec2 prev_px = incremental ? request.previous_pixel : request.start_pixel;
            const Vec2 cur_px = request.current_pixel;
            delta = fallback_rotation_delta(request, prev_ray, ray, world_axis, pivot_px, prev_px, cur_px, true,
                                            request.world_per_pixel);
        } else {
            Vec3 right;
            Vec3 up;
            Vec3 forward;
            view_axes_of(request, &right, &up, &forward);
            Vec2 prev_px;
            Vec2 cur_px;
            if (pseudo_pixel_of_ray(request, prev_ray, right, up, forward, &prev_px) &&
                pseudo_pixel_of_ray(request, ray, right, up, forward, &cur_px))
                delta =
                    fallback_rotation_delta(request, prev_ray, ray, world_axis, Vec2{}, prev_px, cur_px, false, 1.0f);
        }
        float raw_total = delta;
        float effective_angle = delta * factor;
        if (incremental) {
            raw_total = request.previous_raw_amount + delta;
            effective_angle = request.previous_effective_amount + delta * factor;
        }
        outcome.raw_amount = raw_total;
        outcome.effective_amount = effective_angle;
        float angle = effective_angle;
        if (request.snap > 0.0f) {
            const float degrees = angle * 180.0f / kPi;
            const float snapped_degrees = snap_value(degrees, request.snap);
            if (snapped_degrees != degrees) {
                outcome.snapped = true;
                angle = snapped_degrees * kPi / 180.0f;
            }
        }
        outcome.amount = angle;
        outcome.axis = world_axis;
        outcome.ok = true;
        return outcome;
    }

    if (is_plane_handle(request.handle) && effective == GizmoConstraint::Axis) {
        outcome.error =
            TextBuilder()
                .literal("[FAIL] gizmo: the translation handle ")
                .literal(gizmo_handle_name(request.handle))
                .literal(" with constraint=axis is undefined (a plane handle has no single axis). Either use"
                         " constraint=plane, or switch to an axis handle (")
                .literal(gizmo_handle_list())
                .literal(") - it must not silently degrade into another path.")
                .take();
        return outcome;
    }
    const Vec3 axis = gizmo_handle_axis(request.handle, request.basis);
    if (request.has_numeric) {
        Vec3 direction = axis;
        if (effective == GizmoConstraint::View) {
            Vec3 right;
            Vec3 up;
            Vec3 forward;
            view_axes_of(request, &right, &up, &forward);
            if (is_plane_handle(request.handle)) {
                direction = right;
            } else {
                const Vec3 projected = axis - forward * dot(forward, axis);
                direction = length(projected) >= kEpsilon ? normalize(projected) : axis;
            }
        } else if (effective == GizmoConstraint::Plane) {
            if (request.handle == GizmoHandle::TranslateView) {
                Vec3 right;
                Vec3 up;
                Vec3 forward;
                view_axes_of(request, &right, &up, &forward);
                direction = right;
            } else {
                direction = canonical_plane_axes(request.handle, request.basis).u;
            }
        }
        outcome.world_translate = direction * request.numeric_value;
        outcome.raw_translate = outcome.world_translate;
        outcome.effective_translate = outcome.world_translate;
        outcome.axis = direction;
        outcome.amount = request.numeric_value;
        outcome.ok = true;
        return outcome;
    }

    Vec3 raw_delta;
    Vec3 used_axis = axis;
    bool axis_measure = false;
    if (effective == GizmoConstraint::Axis) {
        float u0 = 0.0f;
        float u1 = 0.0f;
        if (closest_axis_param(request.start_ray, request.pivot, axis, &u0) &&
            closest_axis_param(ray, request.pivot, axis, &u1)) {
            raw_delta = axis * (u1 - u0);
        } else {
            float amount = 0.0f;
            if (!screen_axis_amount(request, ray, axis, &amount)) {
                outcome.error = TextBuilder()
                                    .literal("[FAIL] gizmo: the handle axis ")
                                    .literal(vec3_text(axis))
                                    .literal(" cannot be computed from this view - no delta is guessed.")
                                    .take();
                return outcome;
            }
            raw_delta = axis * amount;
        }
        used_axis = axis;
        axis_measure = true;
    } else if (effective == GizmoConstraint::Plane) {
        Vec3 p0;
        Vec3 p1;
        if (plane_hit(request.start_ray, request.pivot, axis, &p0) && plane_hit(ray, request.pivot, axis, &p1)) {
            raw_delta = p1 - p0;
        } else {
            Vec3 right;
            Vec3 up;
            Vec3 forward;
            view_axes_of(request, &right, &up, &forward);
            PlaneAxes axes = request.handle == GizmoHandle::TranslateView
                                 ? PlaneAxes{right, up}
                                 : canonical_plane_axes(request.handle, request.basis);
            if (!screen_plane_delta(request, ray, axes.u, axes.v, forward, &raw_delta)) {
                outcome.error = TextBuilder()
                                    .literal("[FAIL] gizmo: the handle plane (normal ")
                                    .literal(vec3_text(axis))
                                    .literal(") is parallel to the ray or its intersection is behind - no point on"
                                             " the plane can be obtained.")
                                    .take();
                return outcome;
            }
        }
        used_axis = axis;
    } else {
        Vec3 right;
        Vec3 up;
        Vec3 forward;
        view_axes_of(request, &right, &up, &forward);
        if (is_plane_handle(request.handle)) {
            Vec3 p0;
            Vec3 p1;
            if (plane_hit(request.start_ray, request.pivot, forward, &p0) &&
                plane_hit(ray, request.pivot, forward, &p1)) {
                raw_delta = p1 - p0;
            } else if (!screen_plane_delta(request, ray, right, up, forward, &raw_delta)) {
                outcome.error =
                    "[FAIL] gizmo: the view plane is parallel to the ray - no point on the plane can be obtained.";
                return outcome;
            }
            used_axis = forward;
        } else {
            const Vec3 projected = axis - forward * dot(forward, axis);
            if (length(projected) < kEpsilon) {
                float amount = 0.0f;
                if (!screen_axis_amount(request, ray, axis, &amount)) {
                    outcome.error = TextBuilder()
                                        .literal("[FAIL] gizmo: the handle axis ")
                                        .literal(vec3_text(axis))
                                        .literal(" is parallel to the line of sight and no pixel motion can map"
                                                 " it - no delta is guessed.")
                                        .take();
                    return outcome;
                }
                raw_delta = axis * amount;
                used_axis = axis;
            } else {
                used_axis = normalize(projected);
                float u0 = 0.0f;
                float u1 = 0.0f;
                if (closest_axis_param(request.start_ray, request.pivot, used_axis, &u0) &&
                    closest_axis_param(ray, request.pivot, used_axis, &u1)) {
                    raw_delta = used_axis * (u1 - u0);
                } else {
                    float amount = 0.0f;
                    if (!screen_axis_amount(request, ray, used_axis, &amount)) {
                        outcome.error =
                            "[FAIL] gizmo: the handle axis projected onto the view plane is parallel to the ray -"
                            " the handle parameter cannot be computed.";
                        return outcome;
                    }
                    raw_delta = used_axis * amount;
                }
            }
            axis_measure = true;
        }
    }

    const float factor = request.precision ? 0.1f : 1.0f;
    const Vec3 effective_delta =
        request.previous_effective_translate + (raw_delta - request.previous_raw_translate) * factor;
    outcome.raw_translate = raw_delta;
    outcome.effective_translate = effective_delta;
    Vec3 snapped_delta = effective_delta;
    bool snapped = false;
    if (request.snap > 0.0f) {
        const float step = request.snap;
        if (effective == GizmoConstraint::Axis || (effective == GizmoConstraint::View && axis_measure)) {
            const float along = dot(effective_delta, used_axis);
            const float snapped_along = snap_value(along, step);
            snapped = snapped_along != along;
            snapped_delta = used_axis * snapped_along;
        } else if (effective == GizmoConstraint::View) {
            Vec3 right;
            Vec3 up;
            Vec3 forward;
            view_axes_of(request, &right, &up, &forward);
            const float du = dot(effective_delta, right);
            const float dv = dot(effective_delta, up);
            const float su = snap_value(du, step);
            const float sv = snap_value(dv, step);
            snapped = su != du || sv != dv;
            snapped_delta = right * su + up * sv;
        } else {
            PlaneAxes axes = canonical_plane_axes(request.handle, request.basis);
            if (request.handle == GizmoHandle::TranslateView) {
                Vec3 right;
                Vec3 up;
                Vec3 forward;
                view_axes_of(request, &right, &up, &forward);
                axes = PlaneAxes{right, up};
            }
            const float du = dot(effective_delta, axes.u);
            const float dv = dot(effective_delta, axes.v);
            const float su = snap_value(du, step);
            const float sv = snap_value(dv, step);
            snapped = su != du || sv != dv;
            snapped_delta = axes.u * su + axes.v * sv;
        }
    }
    outcome.world_translate = snapped_delta;
    outcome.snapped = snapped;
    outcome.component_snap = 0.0f;
    outcome.axis = used_axis;
    outcome.amount = axis_measure ? dot(snapped_delta, used_axis) : 0.0f;
    if (effective == GizmoConstraint::View && !is_plane_handle(request.handle) && axis_measure)
        outcome.amount = dot(snapped_delta, used_axis);
    outcome.ok = true;
    return outcome;
}

GizmoKeySpace gizmo_key_space(const GizmoTransform &start, const GizmoDragOutcome &drag,
                              const Quat &parent_world_rotation) {
    GizmoKeySpace out;
    const Quat to_key_space = quat_conjugate(quat_normalize(parent_world_rotation));
    if (drag.rotates) {
        const Vec3 key_axis = gizmo_key_axis(drag.axis, parent_world_rotation);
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

}

const char *gizmo_handle_mode_name(GizmoHandleMode mode) {
    return mode == GizmoHandleMode::Translate ? "translate" : "rotate";
}

std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode) {
    if (mode == GizmoHandleMode::Translate) {
        return {GizmoHandle::TranslateX, GizmoHandle::TranslateY, GizmoHandle::TranslateZ};
    }
    return {GizmoHandle::RotateX, GizmoHandle::RotateY, GizmoHandle::RotateZ, GizmoHandle::RotateView};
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
        return fail(TextBuilder()
                        .literal("[FAIL] gizmo hit: the handle length must be > 0 pixels (got ")
                        .number(request.handle_pixels)
                        .literal(")")
                        .take());
    }
    if (!(request.tolerance_pixels >= 0.0f)) {
        return fail(TextBuilder()
                        .literal("[FAIL] gizmo hit: the hit tolerance must be >= 0 pixels (got ")
                        .number(request.tolerance_pixels)
                        .literal(")")
                        .take());
    }
    std::string why;
    if (!project_world_to_pixel(request.view, request.projection, request.width, request.height, request.pivot,
                                &out.pivot_screen, &why)) {
        return fail(TextBuilder()
                        .literal("[FAIL] gizmo hit: the pivot (")
                        .literal(vec3_text(request.pivot))
                        .literal(") does not project to screen coordinates:")
                        .literal(why)
                        .take());
    }
    const Mat4 world = mat4_inverse_rigid(request.view);
    out.view_forward = normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));

    float world_per_pixel = 0.0f;
    if (!world_per_pixel_at(request.view, request.projection, request.height, request.pivot, &world_per_pixel, &why)) {
        return fail(TextBuilder()
                        .literal("[FAIL] gizmo hit: the world length of the handle cannot be computed: ")
                        .literal(why)
                        .take());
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

    const GizmoHandleHit decided = decide_handle_hit_core(request, hit.candidates, false);
    hit.hit = decided.hit;
    hit.handle = decided.handle;
    hit.handle_name = decided.handle_name;
    hit.distance = decided.distance;
    hit.winner_index = decided.winner_index;
    hit.ok = true;
    return hit;
}

}
}
