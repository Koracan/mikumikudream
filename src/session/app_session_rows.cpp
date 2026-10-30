#include "session/app_session.h"

#include "core/env.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <cstdio>
#include <cstring>
#include <string>

namespace mmdm {
namespace gui {
namespace {

//  反证缝：把键退成合并号那一个。默认不在，注入时自己报一行。
bool the_key_is_the_merged_version() {
    const char *text = mmdm::environment("MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return false;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr,
                     "[WARN] $MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1 is injected: the row model is remembered"
                     " under the session's merged edit version, so an edit that names one model throws away every"
                     " model's rows (counter-proof: 'editing model 1 leaves model 0's row model alone' must go"
                     " red). This is a TEST INJECTION, not a normal path.\n");
        std::fflush(stderr);
    }
    return true;
}

//  反证缝：把"一次版本只拼一份"钉回"谁问谁拼"。默认不在，注入时自己报一行。
bool every_ask_builds() {
    const char *text = mmdm::environment("MMDM_ROW_MODEL_EVERY_ASK_BUILDS");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return false;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr,
                     "[WARN] $MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1 is injected: every ask builds the row model again,"
                     " so the two views and the operator each pay for their own copy (counter-proof: 'asking twice"
                     " in one version builds once' must go red). This is a TEST INJECTION, not a normal path.\n");
        std::fflush(stderr);
    }
    return true;
}

}

const AppSession::RowModelSlot *AppSession::the_row_model_slot(int model) const {
    if (session_ == nullptr)
        return nullptr;
    const Scene &scene = session_->scene();
    const std::size_t count = scene.models.size();
    if (count != 0 && (model < 0 || static_cast<std::size_t>(model) >= count))
        return nullptr;
    //  一份模型也没有时场景里只剩工程那一行与镜头那一行：那一份也有它自己的一格。
    const std::size_t slot_index = count == 0 ? 0 : static_cast<std::size_t>(model);
    if (row_model_slots_.size() <= slot_index)
        row_model_slots_.resize(slot_index + 1);
    RowModelSlot &slot = row_model_slots_[slot_index];
    const long long merged = session_->edit_version();
    const long long its_own = count == 0 ? 0 : session_->edit_version_of(slot_index);
    const long long edit_version = the_key_is_the_merged_version() ? merged : its_own;
    const int identity = count == 0 ? -1 : scene.models[slot_index].identity;
    const std::string project_name = suggested_project_name();
    const bool holds = slot.holds && !every_ask_builds() && slot.session_generation == session_generation_ &&
                       slot.model == slot_index && slot.models == count && slot.model_identity == identity &&
                       slot.model_edit_version == edit_version && slot.project_name == project_name;
    if (holds)
        return &slot;
    slot.rows = build_row_model(scene, count == 0 ? 0 : model, project_name);
    slot.holds = true;
    slot.version = ++row_model_version_cursor_;
    slot.session_generation = session_generation_;
    slot.model = slot_index;
    slot.models = count;
    slot.model_identity = identity;
    slot.model_edit_version = edit_version;
    slot.project_name = project_name;
    return &slot;
}

const RowModel &AppSession::the_row_model(int model) const {
    static const RowModel kNoRows;
    const RowModelSlot *slot = the_row_model_slot(model);
    return slot == nullptr ? kNoRows : slot->rows;
}

long long AppSession::the_row_model_version(int model) const {
    const RowModelSlot *slot = the_row_model_slot(model);
    return slot == nullptr ? -1 : slot->version;
}

AppOutcome AppSession::select_row(const std::string &row, SelectMode mode, const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_row", action,
                            "select_row: refusing: '" + row + "' is not a row identity (" + row_identity_syntax_text() +
                                "); nothing was done");
    }
    const std::string asked = identity.text();
    if (session_ == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no session yet (first File -> New Project /"
                            " Import PMX . VMD / Open Project), so there is no row '" +
                                asked + "'; nothing was done");
    }
    const RowModel &model = the_row_model(static_cast<int>(current_model().index));
    const Row *found = find_row(model, identity);
    if (found == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no row '" + asked +
                                "' in this session's row model (it has " + std::to_string(model.rows.size()) +
                                " row(s): a root row (the model's, or the project's when the scene holds no model),"
                                " one row per display-frame group, one ungrouped group, the morph categories, one"
                                " camera row and one row per ik bone, plus the bones and morphs under those groups);"
                                " nothing was done");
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
    case RowKind::Morph: {
        gizmo_.select_morph(found->name, mode);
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
    case RowKind::Project:
        return note_refusal("select_row", action,
                            "select_row: the row '" + asked +
                                "' is the project itself (the root row of a scene that holds no model): the selection"
                                " holds bones and a model, and it has neither here; nothing was done");
    }
    return note_refusal("select_row", action,
                        "select_row: the row '" + asked +
                            "' is the camera row and the session's selection holds a bone or the model, so there"
                            " is nothing in it for the camera and the selection is unchanged; nothing was done");
}

}
}
