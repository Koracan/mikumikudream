#include "session/view.h"

#include <utility>

namespace mmdm {
namespace session {

namespace {

void write_selection(CanonicalBytes &out, const Selection &selection) {
    out.i64(selection.model_identity);
    out.size(selection.bones.size());
    for (BoneIndex bone : selection.bones)
        out.i64(bone);
    out.text(selection.controller);
    out.size(selection.morphs.size());
    for (const std::string &morph : selection.morphs)
        out.text(morph);
    out.flag(selection.on_the_scene_camera);
    out.flag(selection.key.present);
    out.text(selection.key.row);
    out.i64(selection.key.frame);
}

void write_gesture(CanonicalBytes &out, const GestureValue &gesture) {
    out.i64(gesture.frame);
    out.i64(gesture.model_identity);
    out.size(gesture.bones.size());
    for (const GestureOverrideBone &bone : gesture.bones) {
        out.i64(bone.bone);
        out.flag(bone.has_translation);
        out.vec3(bone.translation);
        out.flag(bone.has_rotation);
        out.vec4(Vec4{bone.rotation.x, bone.rotation.y, bone.rotation.z, bone.rotation.w});
    }
    out.size(gesture.controllers.size());
    for (const GestureOverrideController &controller : gesture.controllers) {
        out.text(controller.name);
        out.flag(controller.has_position);
        out.vec3(controller.position);
        out.flag(controller.has_rotation);
        out.vec4(Vec4{controller.rotation.x, controller.rotation.y, controller.rotation.z, controller.rotation.w});
    }
    out.size(gesture.morphs.size());
    for (const GestureOverrideMorph &morph : gesture.morphs) {
        out.text(morph.name);
        out.f32(morph.weight);
    }
    out.flag(gesture.camera.held);
    out.i64(gesture.camera.camera.frame);
    out.vec3(gesture.camera.camera.look_at);
    out.vec3(gesture.camera.camera.angle);
    out.f32(gesture.camera.camera.distance);
    out.f32(gesture.camera.camera.fov_degrees);
    out.flag(gesture.camera.camera.perspective);
    out.vec3(gesture.camera.camera.eye);
}

void write_display(CanonicalBytes &out, const DisplaySwitches &display) {
    out.flag(display.gizmo);
    out.flag(display.grid);
    out.flag(display.axes);
    out.flag(display.overlay);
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

}

bool GestureValue::holds() const {
    if (camera.holds())
        return true;
    for (const GestureOverrideBone &bone : bones) {
        if (bone.holds())
            return true;
    }
    for (const GestureOverrideController &controller : controllers) {
        if (controller.holds())
            return true;
    }
    for (const GestureOverrideMorph &morph : morphs) {
        if (morph.holds())
            return true;
    }
    return false;
}

View::View() { identity_ = compute(); }

View::View(FrameIndex cursor, Selection selection, GestureValue gesture, std::string preview,
           DisplaySwitches display, bool attached, EditorCamera editor_camera)
    : cursor_(cursor), selection_(std::move(selection)), gesture_(std::move(gesture)), preview_(std::move(preview)),
      display_(display), attached_(attached), editor_camera_(editor_camera) {
    identity_ = compute();
}

const GestureValue *View::the_gesture_at(FrameIndex frame, int model_identity) const {
    if (gesture_.frame != frame || gesture_.model_identity != model_identity)
        return nullptr;
    return gesture_.holds() ? &gesture_ : nullptr;
}

Identity View::compute() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_selection(payload, selection_);
    write_gesture(payload, gesture_);
    payload.text(preview_);
    write_display(payload, display_);
    payload.flag(attached_);
    write_editor_camera(payload, editor_camera_);
    return merkle_identity("view.root", nullptr, 0, payload.value());
}

}
}
