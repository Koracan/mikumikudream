#if !defined(MMDM_SESSION_LIBRARY)
#error "session/session_action_door_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H
#define MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H

#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace gui {

struct SessionLibraryDoor {
    static AppOutcome new_project(AppSession& session) { return session.new_project(); }
    static AppOutcome open_model(AppSession& session, const std::string& path) {
        return session.open_model(path);
    }
    static AppOutcome open_motion(AppSession& session, const std::string& path) {
        return session.open_motion(path);
    }
    static AppOutcome open_project(AppSession& session, const std::string& path) {
        return session.open_project(path);
    }
    static AppOutcome save_project(AppSession& session, const std::string& path) {
        return session.save_project(path);
    }
    static AppOutcome export_baked_vmd(AppSession& session, const std::string& path) {
        return session.export_baked_vmd(path);
    }
    static AppOutcome dump_bones(AppSession& session, const std::string& path,
                                 const std::string& model_pin) {
        return session.dump_bones(path, std::string(), model_pin);
    }
    static AppOutcome set_frame(AppSession& session, int frame) { return session.set_frame(frame); }
    static AppOutcome select_bone(AppSession& session, int index) { return session.select_bone(index); }
    static AppOutcome pick(AppSession& session, float px, float py) {
        return session.pick(px, py);
    }
    static AppOutcome select_model(AppSession& session) { return session.select_model(); }
    static AppOutcome edit_pose(AppSession& session, const std::string& component, double value) {
        return session.edit_pose(component, value);
    }
    static AppOutcome keypose(AppSession& session, const std::string& bone_name, int frame) {
        return session.keypose(bone_name, frame);
    }
    static AppOutcome undo(AppSession& session) { return session.undo(); }
    static AppOutcome redo(AppSession& session) { return session.redo(); }
    static AppOutcome set_preview(AppSession& session, const std::string& name) {
        return session.set_preview(name);
    }
    static AppOutcome reset_physics(AppSession& session) { return session.reset_physics(); }
    static AppOutcome toggle_physics(AppSession& session) { return session.toggle_physics(); }
};

}
}

#endif
