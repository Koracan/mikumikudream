#include "session/app_session.h"

#include "session/row_model.h"
#include "session/timeline.h"

#include <string>
#include <utility>

namespace mmdm {
namespace session {

const DerivedStore::RowModelSlot *AppSession::the_row_model_slot() const {
    DerivedStore::RowModelSlot &slot = derived_.row_model;
    const Identity edit_version = timeline_session().edit().identity();
    //   拼它的是这份编辑数据与这一份会话解析过的资产：两格都还在原处，这一份行模型才算答案。
    if (slot.holds && slot.edit_version == edit_version && slot.session == timeline_session().session_sequence())
        return &slot;
    slot.rows = build_row_model(timeline_session().edit(), timeline_session().assets());
    slot.holds = true;
    slot.edit_version = edit_version;
    slot.session = timeline_session().session_sequence();
    slot.cursor += 1;
    return &slot;
}

const RowModel &AppSession::the_row_model() const {
    static const RowModel kNoRows;
    const DerivedStore::RowModelSlot *slot = the_row_model_slot();
    return slot == nullptr ? kNoRows : slot->rows;
}

AppOutcome AppSession::select_row(GizmoGesture &gesture, const std::string &row, SelectMode mode,
                                  const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_row", action,
                            "select_row: refusing: '" + row + "' is not a row identity (" + row_identity_syntax_text() +
                                "); nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel &model = the_row_model();
    const Row *found = find_row(model, identity);
    if (found == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no row '" + asked +
                                "' in this session's row model (it has " + std::to_string(model.rows.size()) +
                                " row(s): the camera lane's row, one root row per model, one row per display-frame"
                                " group, one ungrouped group, the morph categories, one row per ik bone, plus the"
                                " bones and morphs under those groups); nothing was done");
    }
    const RowKind kind = found->identity.kind;
    const CurrentModel standing = current_model();
    const bool a_model_object =
        kind == RowKind::Bone || kind == RowKind::Ik || kind == RowKind::Morph || kind == RowKind::Controller;
    const int row_model = found->identity.model;
    if (a_model_object && standing.present && row_model != static_cast<int>(standing.index)) {
        if (mode != SelectMode::Replace) {
            return note_refusal("select_row", action,
                                "select_row: refusing: the row '" + asked + "' belongs to model " +
                                    std::to_string(row_model) + " and the selection stands on model " +
                                    std::to_string(standing.index) +
                                    ": Ctrl (add) and Shift (extend) across models are refused because the"
                                    " selection is one model's; neither the selection nor the current model moved;"
                                    " nothing was done");
        }
        //   普通点击落在别的模型的一行上：先把当前模型换成那一份，再选中这一行。
        stand_on_the_model(static_cast<std::size_t>(row_model));
    }
    switch (kind) {
    case RowKind::Model:
        return select_model(static_cast<std::size_t>(row_model), action);
    case RowKind::Bone:
    case RowKind::Ik:
        return select_bone(gesture, found->identity.index, mode, action);
    case RowKind::Group:
        return note_refusal("select_row", action,
                            "select_row: the row '" + asked +
                                "' is a group: a group row only expands or collapses in the structure view and"
                                " the selection is unchanged; nothing was done");
    case RowKind::Morph: {
        gizmo().select_morph(found->name, mode);
        const AppState now = state();
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            "select_row: the row '" + asked + "' is the morph '" + found->name + "' of this model (mode " +
            select_mode_name(mode) + "): the selection holds " + std::to_string(now.selected_morphs.size()) +
            " morph(s), and its main one (the one the properties panel shows the weight of) is '" + now.selected_morph +
            "'. A morph is not a bone: the bone group and the model are not selected, and the weight this morph has on"
            " this frame is the number that panel shows; nothing was written";
        return finish(std::move(outcome));
    }
    case RowKind::Controller: {
        //   非骨控制器那一行：名字即身份，选中的是它自己（它不在骨架里，所以没有骨下标可给）。
        gizmo().select_controller(found->name, mode);
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "select_row: the row '" + asked + "' is the controller '" + found->name +
                          "' (a name, not a bone): it is the selection and the chain it drives is solved by the"
                          " evaluator, so the picture shows where that controller puts the chain; nothing was written";
        return finish(std::move(outcome));
    }
    case RowKind::Camera: {
        //   镜头那一行选中的是场景相机自己：它不在骨架里、也没有骨下标，所以骨、控制器与形态那三组都清空。
        gizmo().select_camera(mode);
        const AppState now = state();
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            "select_row: the row '" + asked + "' is the scene camera (mode " + select_mode_name(mode) +
            "): the selection is the camera (selected_camera=" + (now.selected_camera ? "true" : "false") +
            ", selected_bone=" + std::to_string(now.selected_bone) + ", selected_bones=[" +
            std::to_string(now.selected_bones.size()) +
            " bone(s)]) - the camera is one per"
            " scene, it is not a bone of any model and not a member of the model pool, so the bone group, the"
            " controller and the morph group are all empty while it is the selection; nothing was written";
        return finish(std::move(outcome));
    }
    }
}

}
}
