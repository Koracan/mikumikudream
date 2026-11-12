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

void write_gesture(CanonicalBytes &out, const GestureOverride &gesture) {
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
    out.flag(panels.panels);
    out.flag(panels.console);
}

void write_display(CanonicalBytes &out, const cpu_render::DisplayOptions &display, bool overlay) {
    out.flag(display.gizmo);
    out.flag(display.grid);
    out.flag(display.axes);
    out.flag(overlay);
}

void write_playback(CanonicalBytes &out, bool playing) { out.flag(playing); }

}

View::View() {
    identity_ = compute();
    frame_key_ = compute_frame_key();
    picture_key_ = compute_picture_key();
}

View::View(FrameIndex cursor, Selection selection, GestureOverride gesture, std::string preview, bool attached,
           EditorCamera editor_camera, AppViewFlags panels, cpu_render::DisplayOptions display, bool overlay,
           bool playing)
    : cursor_(cursor), selection_(std::move(selection)), gesture_(std::move(gesture)), preview_(std::move(preview)),
      attached_(attached), editor_camera_(editor_camera), panels_(panels), display_(display), overlay_(overlay),
      playing_(playing) {
    identity_ = compute();
    frame_key_ = compute_frame_key();
    picture_key_ = compute_picture_key();
}

const GestureOverride *View::the_gesture_at(FrameIndex frame, int model_identity) const {
    if (!gesture_.belongs_to_the_frame(frame) || !gesture_.belongs_to(model_identity))
        return nullptr;
    return gesture_.holds() ? &gesture_ : nullptr;
}

Identity View::compute() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_selection(payload, selection_);
    write_gesture(payload, gesture_);
    payload.text(preview_);
    payload.flag(attached_);
    write_editor_camera(payload, editor_camera_);
    write_panels(payload, panels_);
    write_display(payload, display_, overlay_);
    write_playback(payload, playing_);
    return merkle_identity("view.root", nullptr, 0, payload.value());
}

Identity View::compute_frame_key() const {
    CanonicalBytes payload;
    write_gesture(payload, gesture_);
    payload.text(preview_);
    return merkle_identity("view.frame", nullptr, 0, payload.value());
}

Identity View::compute_picture_key() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_selection(payload, selection_);
    write_gesture(payload, gesture_);
    payload.flag(attached_);
    write_editor_camera(payload, editor_camera_);
    write_display(payload, display_, overlay_);
    return merkle_identity("view.picture", nullptr, 0, payload.value());
}

const bool *the_panel_cell(const AppViewFlags *flags, AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return &flags->viewport;
    case AppPanel::Timeline:
        return &flags->timeline;
    case AppPanel::Panels:
        return &flags->panels;
    case AppPanel::Console:
        return &flags->console;
    }
    return nullptr;
}

bool *the_panel_cell(AppViewFlags *flags, AppPanel panel) {
    return const_cast<bool *>(the_panel_cell(static_cast<const AppViewFlags *>(flags), panel));
}

const char *app_panel_name(AppPanel panel) {
    switch (panel) {
    case AppPanel::Viewport:
        return "viewport";
    case AppPanel::Timeline:
        return "timeline";
    case AppPanel::Panels:
        return "panels";
    case AppPanel::Console:
        return "console";
    }
    return "";
}

bool app_panel_from_name(const std::string &name, AppPanel *out) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    for (AppPanel panel : kThePanels) {
        if (name == app_panel_name(panel)) {
            if (out != nullptr)
                *out = panel;
            return true;
        }
    }
    return false;
}

std::string app_panel_names_text(const std::string &separator) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    std::string text;
    for (AppPanel panel : kThePanels) {
        if (!text.empty())
            text += separator;
        text += app_panel_name(panel);
    }
    return text;
}

std::string the_view_flags_text(const AppViewFlags &views) {
    static const AppPanel kThePanels[] = {AppPanel::Viewport, AppPanel::Timeline, AppPanel::Panels, AppPanel::Console};
    std::string text;
    for (AppPanel panel : kThePanels) {
        const bool *cell = the_panel_cell(&views, panel);
        if (cell == nullptr)
            continue;
        if (!text.empty())
            text += " ";
        text += std::string(app_panel_name(panel)) + "=" + (*cell ? "on" : "off");
    }
    return text;
}

}
}
