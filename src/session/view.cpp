module;

#include <utility>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace session {

void SelectedKeyBytes::write(CanonicalBytes &out, const SelectedKey &value) {
    out.i64(static_cast<long long>(value.row.kind));
    out.i64(value.row.index);
    out.i64(static_cast<long long>(value.row.group));
    out.i64(value.row.model);
    out.i64(value.frame);
}

namespace {

//   Each set goes in as the identity it carries: a view is a value of values, and the elements under a set are
//   already hashed into it, so no write here walks a set.
void write_selection(CanonicalBytes &out, const Selection &selection) {
    out.i64(selection.model_identity);
    out.identity(selection.bones.identity());
    out.text(selection.controller);
    out.identity(selection.morphs.identity());
    out.flag(selection.on_scene_camera);
    out.identity(selection.keys.keys.identity());
    out.i64(static_cast<long long>(selection.keys.anchor.row.kind));
    out.i64(selection.keys.anchor.row.index);
    out.i64(static_cast<long long>(selection.keys.anchor.row.group));
    out.i64(selection.keys.anchor.row.model);
    out.i64(selection.keys.anchor.frame);
}

void write_transform(CanonicalBytes &out, const values::GizmoTransform &transform) {
    out.vec3(transform.translate);
    out.vec4(Vec4{transform.rotate.x, transform.rotate.y, transform.rotate.z, transform.rotate.w});
}

void write_drag_spec(CanonicalBytes &out, const GizmoDragSpec &spec) {
    out.i64(static_cast<long long>(spec.handle));
    out.i64(static_cast<long long>(spec.space));
    out.i64(static_cast<long long>(spec.constraint));
    out.f32(spec.snap);
}

void write_feedback(CanonicalBytes &out, const values::GizmoFeedback &feedback) {
    out.flag(feedback.active);
    out.flag(feedback.modal);
    out.flag(feedback.numeric);
    out.text(feedback.numeric_text);
    out.text(feedback.mode);
    out.text(feedback.space);
    out.text(feedback.constraint);
    out.text(feedback.handle);
    out.text(feedback.axis_name);
    out.vec3(feedback.axis);
    out.vec3(feedback.translation);
    out.f32(feedback.amount);
    out.f32(feedback.degrees);
    out.flag(feedback.snapped);
    out.flag(feedback.precision);
    out.f32(feedback.snap_step);
    out.i64(feedback.moved_bones);
    out.i64(feedback.selected_bones);
    out.i64(feedback.skipped_bones);
    out.text(feedback.unavailable);
}

void write_candidate(CanonicalBytes &out, const GestureOverride &candidate) {
    out.i64(candidate.frame);
    out.i64(candidate.model_identity);
    out.size(candidate.bones.size());
    for (const GestureOverrideBone &bone : candidate.bones) {
        out.i64(bone.bone);
        out.flag(bone.has_translation);
        out.vec3(bone.translation);
        out.flag(bone.has_rotation);
        out.vec4(Vec4{bone.rotation.x, bone.rotation.y, bone.rotation.z, bone.rotation.w});
    }
    out.size(candidate.controllers.size());
    for (const GestureOverrideController &controller : candidate.controllers) {
        out.text(controller.name);
        out.flag(controller.has_position);
        out.vec3(controller.position);
        out.flag(controller.has_rotation);
        out.vec4(Vec4{controller.rotation.x, controller.rotation.y, controller.rotation.z, controller.rotation.w});
    }
    out.size(candidate.morphs.size());
    for (const GestureOverrideMorph &morph : candidate.morphs) {
        out.text(morph.name);
        out.f32(morph.weight);
    }
    out.flag(candidate.curve.held);
    out.flag(candidate.curve.on_camera);
    out.text(candidate.curve.name);
    out.i64(candidate.curve.frame);
    out.u64(candidate.curve.given);
    for (const InterpolationCurve &curve : candidate.curve.curves) {
        out.i64(curve.x1);
        out.i64(curve.y1);
        out.i64(curve.x2);
        out.i64(curve.y2);
    }
    out.flag(candidate.preroll_curve.held);
    out.i64(candidate.preroll_curve.curve.x1);
    out.i64(candidate.preroll_curve.curve.y1);
    out.i64(candidate.preroll_curve.curve.x2);
    out.i64(candidate.preroll_curve.curve.y2);
    out.flag(candidate.camera.held);
    out.i64(candidate.camera.camera.frame);
    out.vec3(candidate.camera.camera.look_at);
    out.vec4(Vec4{candidate.camera.camera.rotation.x, candidate.camera.camera.rotation.y,
                  candidate.camera.camera.rotation.z, candidate.camera.camera.rotation.w});
    out.f32(candidate.camera.camera.distance);
    out.f32(candidate.camera.camera.fov_degrees);
    out.flag(candidate.camera.camera.perspective);
    out.vec3(candidate.camera.camera.eye);
}

//   Every cell of the gesture, in the order the struct declares them: the picture is drawn while the pointer is in
//   the middle of a gesture (the handles it moves), so "the picture did not change" must be read off the whole cell
//   and not off a list somebody keeps up to date by hand.
void write_gesture(CanonicalBytes &out, const GizmoGesture &gesture) {
    out.flag(gesture.pointer_held);
    out.f32(gesture.pointer_x);
    out.f32(gesture.pointer_y);
    out.i64(gesture.frame);
    out.i64(gesture.evaluated_frame);
    out.flag(gesture.upload_evidence);
    write_transform(out, gesture.transform);
    out.i64(static_cast<long long>(gesture.drag_request.handle));
    out.i64(static_cast<long long>(gesture.drag_request.space));
    out.i64(static_cast<long long>(gesture.drag_request.constraint));
    out.vec3(gesture.drag_request.pivot);
    out.vec4(Vec4{gesture.drag_request.basis.x, gesture.drag_request.basis.y, gesture.drag_request.basis.z,
                  gesture.drag_request.basis.w});
    out.vec3(gesture.drag_request.view_forward);
    write_transform(out, gesture.drag_request.start);
    out.vec3(gesture.drag_request.start_ray.origin);
    out.vec3(gesture.drag_request.start_ray.direction);
    out.f32(gesture.drag_request.snap);
    out.vec3(gesture.drag_request.turn_around);
    out.flag(gesture.drag_request.has_screen);
    out.i64(gesture.drag_request.width);
    out.i64(gesture.drag_request.height);
    out.f32(gesture.drag_request.start_pixel.x);
    out.f32(gesture.drag_request.start_pixel.y);
    out.f32(gesture.drag_request.current_pixel.x);
    out.f32(gesture.drag_request.current_pixel.y);
    out.f32(gesture.drag_request.previous_pixel.x);
    out.f32(gesture.drag_request.previous_pixel.y);
    out.f32(gesture.drag_request.pivot_pixel.x);
    out.f32(gesture.drag_request.pivot_pixel.y);
    out.vec3(gesture.drag_request.view_right);
    out.vec3(gesture.drag_request.view_up);
    out.f32(gesture.drag_request.world_per_pixel);
    out.flag(gesture.drag_request.has_previous);
    out.vec3(gesture.drag_request.previous_ray.origin);
    out.vec3(gesture.drag_request.previous_ray.direction);
    out.f32(gesture.drag_request.previous_raw_amount);
    out.f32(gesture.drag_request.previous_effective_amount);
    out.vec3(gesture.drag_request.previous_raw_translate);
    out.vec3(gesture.drag_request.previous_effective_translate);
    out.flag(gesture.drag_request.precision);
    out.flag(gesture.drag_request.has_numeric);
    out.f32(gesture.drag_request.numeric_value);
    write_transform(out, gesture.drag_start);
    out.vec4(Vec4{gesture.drag_parent_world.x, gesture.drag_parent_world.y, gesture.drag_parent_world.z,
                  gesture.drag_parent_world.w});
    out.size(gesture.drag_bones.size());
    for (const GizmoDragBone &bone : gesture.drag_bones) {
        out.i64(bone.bone);
        write_transform(out, bone.key_space);
        out.vec4(Vec4{bone.parent_world.x, bone.parent_world.y, bone.parent_world.z, bone.parent_world.w});
        out.vec3(bone.fixed_axis);
    }
    out.size(gesture.drag_main);
    out.text(gesture.drag_controller.name);
    write_transform(out, gesture.drag_controller.key_space);
    out.vec4(Vec4{gesture.drag_controller.parent_world.x, gesture.drag_controller.parent_world.y,
                  gesture.drag_controller.parent_world.z, gesture.drag_controller.parent_world.w});
    out.vec3(gesture.drag_controller.pivot);
    out.vec3(gesture.drag_controller.parent_origin);
    out.flag(gesture.drags_a_controller);
    out.flag(gesture.drags_camera);
    out.i64(gesture.camera_drag_start.frame);
    out.vec3(gesture.camera_drag_start.look_at);
    out.vec4(Vec4{gesture.camera_drag_start.rotation.x, gesture.camera_drag_start.rotation.y,
                  gesture.camera_drag_start.rotation.z, gesture.camera_drag_start.rotation.w});
    out.f32(gesture.camera_drag_start.distance);
    out.f32(gesture.camera_drag_start.fov_degrees);
    out.flag(gesture.camera_drag_start.perspective);
    out.vec3(gesture.camera_drag_start.eye);
    write_transform(out, gesture.controller_value);
    out.size(gesture.group.size());
    for (const GizmoBoneKey &key : gesture.group) {
        out.i64(key.bone);
        out.text(key.bone_name);
        write_transform(out, key.transform);
    }
    write_drag_spec(out, gesture.drag_spec);
    out.flag(gesture.drag_armed);
    out.flag(gesture.dragging);
    write_drag_spec(out, gesture.grab_spec);
    out.i64(static_cast<long long>(gesture.grab_mode));
    out.flag(gesture.grab_armed);
    out.f32(gesture.move_amount);
    out.flag(gesture.move_snapped);
    out.text(gesture.move_axis_name);
    out.vec3(gesture.move_axis_vector);
    out.vec4(Vec4{gesture.local_basis.x, gesture.local_basis.y, gesture.local_basis.z, gesture.local_basis.w});
    out.f32(gesture.drag_pointer_x);
    out.f32(gesture.drag_pointer_y);
    out.i64(gesture.drag_width);
    out.i64(gesture.drag_height);
    out.flag(gesture.drag_pointer_known);
    out.text(gesture.numeric_text);
    write_feedback(out, gesture.feedback);
    out.i64(gesture.candidate_seed_bone);
    out.text(gesture.candidate_seed_pose_sha256);
    out.text(gesture.candidate_seed_bone_world);
    write_candidate(out, gesture.candidate_before_drag);
    out.flag(gesture.candidate_saved);
}

void write_editor_camera(CanonicalBytes &out, const EditorCamera &camera) {
    out.flag(camera.active);
    out.vec3(camera.pivot);
    out.f32(camera.yaw);
    out.f32(camera.pitch);
    out.f32(camera.roll);
    out.f32(camera.distance);
    out.f32(camera.fov_degrees);
    out.flag(camera.perspective);
}

void write_panels(CanonicalBytes &out, const AppViewFlags &panels) {
    out.flag(panels.viewport);
    out.flag(panels.timeline);
    out.flag(panels.structure);
    out.flag(panels.properties);
    out.flag(panels.console);
    out.flag(panels.help);
}

void write_display(CanonicalBytes &out, const cpu_render::DisplayOptions &display, bool overlay) {
    out.flag(display.gizmo);
    out.flag(display.grid);
    out.flag(display.axes);
    out.flag(overlay);
}

void write_playback(CanonicalBytes &out, bool playing) { out.flag(playing); }

}

void write_candidate_bytes(CanonicalBytes &out, const GestureOverride &candidate) { write_candidate(out, candidate); }

View::View() {
    identity_ = compute();
    frame_key_ = compute_frame_key();
    picture_key_ = compute_picture_key();
}

View::View(FrameIndex cursor, Selection selection, GestureOverride candidate, std::string preview, bool attached,
           EditorCamera editor_camera, AppViewFlags panels, cpu_render::DisplayOptions display, bool overlay,
           bool playing, std::string render_device, GizmoGesture gesture)
    : cursor_(cursor), selection_(std::move(selection)), candidate_(std::move(candidate)), preview_(std::move(preview)),
      attached_(attached), editor_camera_(editor_camera), panels_(panels), display_(display), overlay_(overlay),
      playing_(playing), render_device_(std::move(render_device)), gesture_(std::move(gesture)) {
    identity_ = compute();
    frame_key_ = compute_frame_key();
    picture_key_ = compute_picture_key();
}

Identity View::compute() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_selection(payload, selection_);
    write_candidate(payload, candidate_);
    payload.text(preview_);
    payload.flag(attached_);
    write_editor_camera(payload, editor_camera_);
    write_panels(payload, panels_);
    write_display(payload, display_, overlay_);
    write_playback(payload, playing_);
    payload.text(render_device_);
    return merkle_identity("view.root", nullptr, 0, payload.value());
}

Identity View::compute_frame_key() const {
    CanonicalBytes payload;
    write_candidate(payload, candidate_);
    payload.text(preview_);
    return merkle_identity("view.frame", nullptr, 0, payload.value());
}

Identity View::compute_picture_key() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_selection(payload, selection_);
    write_candidate(payload, candidate_);
    write_gesture(payload, gesture_);
    //   The preview cell says how the world walks to this frame, so two previews are two pictures.
    payload.text(preview_);
    //   Two renderers draw two pictures of one batch, so a picture drawn by another one is another picture.
    payload.text(render_device_);
    payload.flag(attached_);
    write_editor_camera(payload, editor_camera_);
    write_display(payload, display_, overlay_);
    return merkle_identity("view.picture", nullptr, 0, payload.value());
}

const bool *panel_cell(const AppViewFlags *flags, AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return &flags->viewport;
    case AppPanel::Timeline:
        return &flags->timeline;
    case AppPanel::Structure:
        return &flags->structure;
    case AppPanel::Properties:
        return &flags->properties;
    case AppPanel::Console:
        return &flags->console;
    case AppPanel::Help:
        return &flags->help;
    }
    return nullptr;
}

bool *panel_cell(AppViewFlags *flags, AppPanel panel) {
    return const_cast<bool *>(panel_cell(static_cast<const AppViewFlags *>(flags), panel));
}

const char *app_panel_name(AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return "viewport";
    case AppPanel::Timeline:
        return "timeline";
    case AppPanel::Structure:
        return "structure";
    case AppPanel::Properties:
        return "properties";
    case AppPanel::Console:
        return "console";
    case AppPanel::Help:
        return "help";
    }
    return "";
}

const std::vector<AppPanel> &app_panels() {
    static const std::vector<AppPanel> panels = {AppPanel::Viewport,   AppPanel::Timeline, AppPanel::Structure,
                                                 AppPanel::Properties, AppPanel::Console,  AppPanel::Help};
    return panels;
}

bool app_panel_from_name(const std::string &name, AppPanel *out) {
    for (AppPanel panel : app_panels()) {
        if (name == app_panel_name(panel)) {
            if (out != nullptr)
                *out = panel;
            return true;
        }
    }
    return false;
}

std::vector<std::string> app_panel_names() {
    std::vector<std::string> names;
    for (AppPanel panel : app_panels())
        names.emplace_back(app_panel_name(panel));
    return names;
}

}
}
