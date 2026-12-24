module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "core/camera.h"

#include <cmath>
#include <utility>
#include "core/viewport_site.h"
#include <cstddef>
#include <string>
#include <vector>
#include <memory>

module mmdm.operator_gizmo;

import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.types;

namespace mmdm {
namespace operators {
namespace gizmo_helpers {

using session::GizmoDragBone;
using session::GizmoGesture;
using session::View;
using values::GizmoDragOutcome;
using values::GizmoDragRequest;

bool parse_numeric_text(const std::string &text, float *out) {
    if (text.empty() || out == nullptr)
        return false;
    bool negative = false;
    std::size_t at = 0;
    if (text[at] == '-') {
        negative = true;
        ++at;
    } else if (text[at] == '+') {
        ++at;
    }
    bool any_digit = false;
    bool fraction = false;
    double value = 0.0;
    double scale = 0.1;
    for (; at < text.size(); ++at) {
        const char one = text[at];
        if (one >= '0' && one <= '9') {
            any_digit = true;
            if (!fraction) {
                value = value * 10.0 + static_cast<double>(one - '0');
            } else {
                value += static_cast<double>(one - '0') * scale;
                scale *= 0.1;
            }
        } else if (one == '.' && !fraction) {
            fraction = true;
            scale = 0.1;
        } else {
            return false;
        }
    }
    if (!any_digit)
        value = 0.0;
    const double signed_value = negative ? -value : value;
    if (!std::isfinite(signed_value) || std::fabs(signed_value) > 1.0e9)
        return false;
    const float result = static_cast<float>(signed_value);
    if (!std::isfinite(result))
        return false;
    *out = result;
    return true;
}

DragModifiers modifier_rules(bool ctrl, bool shift, bool rotates) {
    if (ctrl)
        return DragModifiers{false, shift ? (rotates ? 1.0f : 0.01f) : (rotates ? 5.0f : 0.1f)};
    return DragModifiers{shift, 0.0f};
}

void edit_numeric_text(std::string &text, const std::string &token) {
    if (token.size() == 1 && token[0] >= '0' && token[0] <= '9') {
        int digits = 0;
        for (const char one : text) {
            if (one >= '0' && one <= '9')
                digits++;
        }
        if (digits >= 9 || text.size() >= 16)
            return;
        text.push_back(token[0]);
        return;
    }
    if (token == "period" || token == "decimal" || token == ".") {
        if (text.find('.') == std::string::npos && text.size() < 16)
            text.push_back('.');
        return;
    }
    if (token == "minus") {
        if (!text.empty() && text[0] == '-')
            text.erase(text.begin());
        else if (text.size() < 16)
            text.insert(text.begin(), '-');
        return;
    }
    if (token == "plus") {
        if (!text.empty() && (text[0] == '-' || text[0] == '+'))
            text.erase(text.begin());
        return;
    }
    if (token == "backspace" && !text.empty())
        text.pop_back();
}

void fill_screen_drag(const EditData &edit, const View &view, FrameIndex frame, const ViewportSite &site, float px,
                      float py, values::GizmoDragRequest &request) {
    if (!site.known()) {
        request.has_screen = false;
        return;
    }
    const CameraParameters camera = camera_viewport_looks_through(edit, view, frame).camera;
    const CameraViewProjection projection = camera_view_projection(camera, site.aspect());
    request.has_screen = true;
    request.view = projection.view;
    request.projection = projection.projection;
    request.width = site.width;
    request.height = site.height;
    const Mat4 world = mat4_inverse_rigid(projection.view);
    request.view_forward = normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));
    request.view_right = normalize(mat4_transform_direction(world, Vec3{1.0f, 0.0f, 0.0f}));
    request.view_up = normalize(mat4_transform_direction(world, Vec3{0.0f, 1.0f, 0.0f}));
    request.world_per_pixel = 0.0f;
    (void)world_per_pixel_at(projection.view, projection.projection, site.height, request.pivot,
                             &request.world_per_pixel, nullptr);
    Vec2 pivot_pixel;
    if (project_world_to_pixel(projection.view, projection.projection, site.width, site.height, request.pivot,
                               &pivot_pixel, nullptr))
        request.pivot_pixel = pivot_pixel;
    request.start_pixel = Vec2{px, py};
    request.current_pixel = Vec2{px, py};
    request.previous_pixel = Vec2{px, py};
}

void update_stored_pointer(GizmoGesture &gesture, const ViewportSite &site, float px, float py) {
    gesture.drag_pointer_x = px;
    gesture.drag_pointer_y = py;
    if (site.known()) {
        gesture.drag_width = site.width;
        gesture.drag_height = site.height;
    }
    gesture.drag_pointer_known = true;
}

void sync_feedback(GizmoGesture &gesture, const View &view, const GizmoDragOutcome *outcome, int moved, int skipped,
                   const std::string &unavailable) {
    values::GizmoFeedback feedback;
    feedback.active = gesture.dragging || outcome != nullptr;
    feedback.modal = gesture.modal_dragging;
    feedback.numeric = !gesture.numeric_text.empty();
    feedback.numeric_text = gesture.numeric_text;
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    feedback.mode = rotates ? "rotate" : "translate";
    feedback.space = gesture.drag_spec.space == values::GizmoSpace::Local ? "local" : "world";
    feedback.constraint = values::gizmo_constraint_name(gesture.drag_spec.constraint);
    feedback.handle = values::gizmo_handle_name(gesture.drag_spec.handle);
    feedback.axis_name = outcome != nullptr ? outcome->axis_name : gesture.move_axis_name;
    if (feedback.axis_name.empty())
        feedback.axis_name = values::gizmo_handle_name(gesture.drag_spec.handle);
    feedback.axis = outcome != nullptr ? outcome->axis : gesture.move_axis_vector;
    feedback.translation = outcome != nullptr ? outcome->world_translate : Vec3{};
    feedback.amount = outcome != nullptr ? outcome->amount : gesture.move_amount;
    feedback.degrees = rotates ? feedback.amount * 180.0f / kPi : 0.0f;
    feedback.snapped = outcome != nullptr ? outcome->snapped : gesture.move_snapped;
    feedback.precision = gesture.drag_request.precision;
    feedback.snap_step = outcome != nullptr ? outcome->snap_step : gesture.drag_request.snap;
    feedback.moved_bones = moved;
    feedback.skipped_bones = skipped;
    feedback.selected_bones = static_cast<int>(view.selection().bones.size()) +
                              (view.selection().controller.empty() ? 0 : 1) +
                              (view.selection().on_scene_camera ? 1 : 0);
    feedback.unavailable = unavailable;
    gesture.feedback = std::move(feedback);
}

bool bone_follows_axis(const GizmoDragBone &bone, const Vec3 &gesture_axis, bool rotates) {
    if (!rotates || length(bone.fixed_axis) <= 0.0f)
        return true;
    const Vec3 key_axis = values::gizmo_key_axis(gesture_axis, bone.parent_world);
    if (length(key_axis) <= 0.0f)
        return true;
    return std::fabs(dot(normalize(key_axis), normalize(bone.fixed_axis))) >= 1.0f - 1.0e-4f;
}

}
}
}
