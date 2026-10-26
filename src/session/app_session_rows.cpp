#include "session/app_session.h"

#include "session/row_model.h"
#include "session/timeline.h"

#include <string>

namespace mmdm {
namespace gui {

AppOutcome AppSession::select_row(const std::string &row, SelectMode mode, const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_row", action,
                            "select_row: refusing: '" + row +
                                "' is not a row identity (a row is addressed as model:0, bone:<index>,"
                                " ik:<index>, group:<display frame index>, group:ungrouped,"
                                " group:morph.<category> or morph:<index>); nothing was done");
    }
    const std::string asked = identity.text();
    if (session_ == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no session yet (first File -> New Project /"
                            " Import PMX . VMD / Open Project), so there is no row '" +
                                asked + "'; nothing was done");
    }
    const RowModel model = build_row_model(session_->scene());
    const Row *found = find_row(model, identity);
    if (found == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no row '" + asked +
                                "' in this session's row model (it has " + std::to_string(model.rows.size()) +
                                " row(s): one model row, one row per display-frame group, one ungrouped group,"
                                " the morph categories, one camera row and one row per ik bone, plus the bones and"
                                " morphs under those groups); nothing was done");
    }
    switch (found->identity.kind) {
    case RowKind::Model:
        return select_model(action);
    case RowKind::Bone:
    case RowKind::Ik:
        return select_bone(found->identity.index, mode, action);
    case RowKind::Group:
        return note_refusal("select_row", action,
                            "select_row: the row '" + asked +
                                "' is a group: a group row only expands or collapses in the structure view and"
                                " the selection is unchanged; nothing was done");
    case RowKind::Morph:
        return note_refusal("select_row", action,
                            "select_row: the row '" + asked +
                                "' is a morph row, and this layer has no morph evaluation support: there is no"
                                " selection to put on it and the selection is unchanged; nothing was done");
    case RowKind::Controller: {
        //   非骨控制器那一行：名字即身份，选中的是它自己（它不在骨架里，所以没有骨下标可给）。
        if (!gizmo_.has_session()) {
            return note_refusal("select_row", action,
                                "select_row: the row '" + asked +
                                    "' is a controller, and there is no viewport session to put the selection on;"
                                    " nothing was done");
        }
        gizmo_.select_controller(found->name, mode);
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "select_row: the row '" + asked + "' is the controller '" + found->name +
                          "' (a name, not a bone): it is the selection and the chain it drives is solved by the"
                          " evaluator, so the picture shows where that controller puts the chain; nothing was written";
        return finish(std::move(outcome));
    }
    case RowKind::Camera:
        break;
    }
    return note_refusal("select_row", action,
                        "select_row: the row '" + asked +
                            "' is the camera row and the session's selection holds a bone or the model, so there"
                            " is nothing in it for the camera and the selection is unchanged; nothing was done");
}

}
}
