#if !defined(MMDM_SESSION_LIBRARY)
#error                                                                                                                 \
    "session/session_action_door_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H
#define MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H

#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

struct SessionLibraryDoor {
    static AppOutcome new_project(AppSession &session) { return session.new_project(); }
    static AppOutcome add_model(AppSession &session, const std::string &path) { return session.add_model(path); }
    static AppOutcome move_model(AppSession &session, const ModelAddress &identity, long long to) {
        return session.move_model(identity, to);
    }
    static AppOutcome open_motion(AppSession &session, const std::string &path) { return session.open_motion(path); }
    static AppOutcome open_camera(AppSession &session, const std::string &path) { return session.open_camera(path); }
    static AppOutcome open_project(AppSession &session, const std::string &path) { return session.open_project(path); }
    static AppOutcome save_project(AppSession &session, const std::string &path) { return session.save_project(path); }
    static AppOutcome export_baked_vmd(AppSession &session, const ModelAddress &model, const std::string &path) {
        return session.export_baked_vmd(model, path);
    }
    static AppOutcome export_camera(AppSession &session, const std::string &path) {
        return session.export_camera(path);
    }
    static AppOutcome dump_bones(AppSession &session, const std::string &path, const std::string &model_pin) {
        return session.dump_bones(path, std::string(), model_pin);
    }
    static AppOutcome set_frame(AppSession &session, int frame) { return session.set_frame(frame); }
    static AppOutcome select_bone(AppSession &session, GizmoGesture &gesture, int index) {
        return session.select_bone(gesture, index);
    }
    static AppOutcome select_bone_on(AppSession &session, GizmoGesture &gesture, int index, const ModelAddress &model) {
        return session.select_bone(gesture, index, SelectMode::Replace, std::string(), model);
    }
    static AppOutcome select_bone(AppSession &session, GizmoGesture &gesture, int index, SelectMode mode) {
        return session.select_bone(gesture, index, mode);
    }
    static AppOutcome pick(AppSession &session, GizmoGesture &gesture, float px, float py, ViewportSite site) {
        return session.pick(gesture, px, py, site);
    }
    static AppOutcome select_model(AppSession &session) { return session.select_model(session.current_model().index); }
    static AppOutcome delete_model(AppSession &session, const ModelAddress &model) {
        return session.delete_model(model);
    }
    static AppOutcome select_row(AppSession &session, GizmoGesture &gesture, const std::string &row, SelectMode mode) {
        return session.select_row(gesture, row, mode, "select_row");
    }
    static AppOutcome edit_pose(AppSession &session, GizmoGesture &gesture, const std::string &component,
                                double value) {
        return session.edit_pose(gesture, component, value);
    }
    static AppOutcome preview_pose(AppSession &session, const std::string &component, double value) {
        return session.preview_pose_component(component, value);
    }
    static AppOutcome camera_number(AppSession &session, const std::string &component, double value) {
        return session.edit_camera(component, value);
    }
    static AppOutcome preview_camera(AppSession &session, const std::string &component, double value) {
        return session.preview_camera_component(component, value);
    }
    static AppOutcome morph_weight(AppSession &session, const std::string &morph, double weight, MorphPhase phase,
                                   const ModelAddress &model) {
        return session.hold_morph_weight(morph, weight, phase, model);
    }
    static AppOutcome keypose(AppSession &session, GizmoGesture &gesture, const std::string &bone_name, int frame) {
        return session.keypose(gesture, bone_name, frame);
    }
    static AppOutcome camera_set_key(AppSession &session, int frame, const Vec3 &look_at, const Vec3 &angle,
                                     float distance, float fov_degrees, bool perspective) {
        return session.camera_set_key(frame, look_at, angle, distance, fov_degrees, perspective);
    }
    static AppOutcome set_controller_value(AppSession &session, const std::string &name, int frame, bool has_position,
                                           const Vec3 &position, bool has_rotation, const Vec4 &rotation,
                                           const ModelAddress &model) {
        return session.set_controller_value(name, frame, has_position, position, has_rotation, rotation, model);
    }
    static AppOutcome set_key_curve(AppSession &session, const std::string &bone, int frame, const std::string &channel,
                                    const InterpolationCurve &curve, const ModelAddress &model) {
        return session.set_key_curve(bone, frame, channel, curve, model);
    }
    static AppOutcome undo(AppSession &session, GizmoGesture &gesture) { return session.undo(gesture); }
    static AppOutcome redo(AppSession &session, GizmoGesture &gesture) { return session.redo(gesture); }
    static AppOutcome set_preview(AppSession &session, const std::string &name) { return session.set_preview(name); }
    static AppOutcome set_render_device(AppSession &session, const std::string &name) {
        return session.set_render_device(name);
    }
    static AppOutcome reset_physics(AppSession &session) { return session.reset_physics(); }
    static AppOutcome switch_physics(AppSession &session, bool on) { return session.switch_physics(on); }
    //   看的方式那两条（编辑器相机 / 面板显隐）：它们不改编辑数据，是会话上的动作（声明表里
    //   move_view 与 switch_panel 那两行）—— 于是外面照样只能经算子够到它们。
    static AppOutcome move_view(AppSession &session, EditorCameraGesture gesture, float dx, float dy, int steps,
                                ViewportSite site) {
        return session.move_view(gesture, dx, dy, steps, site);
    }
    static AppOutcome attach_view(AppSession &session, bool wanted, bool named) {
        return session.attach_view(wanted, named);
    }
    static AppOutcome switch_panel(AppSession &session, AppPanel panel, bool on) {
        return session.switch_panel(panel, on);
    }
    static AppOutcome render_display(AppSession &session, const cpu_render::DisplayOptions &wanted, bool overlay) {
        return session.render_display(wanted, overlay);
    }
    static AppOutcome build_ik_graph(AppSession &session, bool force, const ModelAddress &model) {
        return session.build_ik_graph(force, model);
    }
    static AppOutcome build_controllers(AppSession &session, bool force, const ModelAddress &model) {
        return session.build_controllers(force, model);
    }
    static AppOutcome collapse_controllers(AppSession &session, const ModelAddress &model) {
        return session.collapse_controllers(model);
    }
    static AppOutcome select_key(AppSession &session, const std::string &row, int frame) {
        return session.select_key(row, frame);
    }
    static AppOutcome delete_key(AppSession &session) { return session.delete_key(); }
    static AppOutcome step_frame(AppSession &session, int frames) { return session.step_frame(frames); }
    static AppOutcome cancel_export(AppSession &session) { return session.cancel_export(); }
    static AppOutcome discard_candidate_pose(AppSession &session, GizmoGesture &gesture) {
        return session.discard_candidate_pose(gesture);
    }
};

}
}

#endif
