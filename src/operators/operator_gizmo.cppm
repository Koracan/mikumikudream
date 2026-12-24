module;

#include <memory>
#include <string>
#include <vector>
#include "core/viewport_site.h"

export module mmdm.operator_gizmo;

import mmdm.edit;
import mmdm.gizmo;
import mmdm.model;
import mmdm.session;
import mmdm.types;

export namespace mmdm {
namespace operators {

//   The cells a caller knows about the model it is putting into a value: the file it comes from, and the record and
//   the action that stand beside that file.
struct ModelFileCells {
    std::string path;
    std::string reference;
    MotionValue motion;
};

//   A model read from its own file: the asset behind it and the value that names that asset. The number a model
//   carries is the pool's business, so it is not here.
struct ModelFileRead {
    std::shared_ptr<const ModelAsset> asset;
    Model model;
    std::string problem;
};

//   The one road from a model file to a model value: the file is read through the store's one asset cache, so a file
//   this run already parsed is parsed once however many models stand for it, and every caller that puts a model into a
//   value comes through here.
ModelFileRead model_a_file_holds(const ModelFileCells &cells);

}
}

export namespace mmdm {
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
