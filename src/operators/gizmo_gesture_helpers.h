#pragma once

import mmdm.types;
#include "core/viewport_site.h"
#include "session/edit_data.h"
#include "session/gizmo.h"
#include "session/gizmo_gesture.h"
#include "session/view.h"

#include <string>

namespace mmdm {
namespace operators {
namespace gizmo_helpers {

struct DragModifiers {
    bool precision = false;
    float snap = 0.0f;
};

bool parse_numeric_text(const std::string &text, float *out);
DragModifiers modifier_rules(bool ctrl, bool shift, bool rotates);
void edit_numeric_text(std::string &text, const std::string &token);
void fill_screen_drag(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                      float px, float py, values::GizmoDragRequest &request);
void update_stored_pointer(session::GizmoGesture &gesture, const ViewportSite &site, float px, float py);
void sync_feedback(session::GizmoGesture &gesture, const session::View &view, const values::GizmoDragOutcome *outcome,
                   int moved, int skipped, const std::string &unavailable);
bool bone_follows_axis(const session::GizmoDragBone &bone, const Vec3 &gesture_axis, bool rotates);

}
}
}
