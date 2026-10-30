#include "session/row_model.h"

#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace {

const char *const kRowModelOperatorName = "row_model";

OperatorResult run_the_row_model(const Params &params, InteractionContext &ctx) {
    (void)params;
    const gui::AppSession *session =
        ctx.session == nullptr ? nullptr : static_cast<const gui::AppSession *>(ctx.session);
    //  同一次会话里这一问与两块视图那一问是同一个键：第二次问命中会话手里那一份，不再拼一遍。
    const gui::RowModel without_a_session =
        session == nullptr && ctx.scene_read != nullptr ? gui::build_row_model(*ctx.scene_read) : gui::RowModel();
    const gui::RowModel &model =
        session != nullptr && ctx.scene_read != nullptr ? session->the_row_model() : without_a_session;
    OperatorResult out;
    out.ok = true;
    out.data_json = gui::row_model_json(model);
    out.log.assign(1, log_line(LogLevel::Ok,
                               std::string(kRowModelOperatorName) + ": " + std::to_string(model.rows.size()) +
                                   " row(s) over " + std::to_string(model.roots.size()) + " root row(s) (" +
                                   std::to_string(model.groups) + " group(s), " + std::to_string(model.bone_rows) +
                                   " bone(s), " + std::to_string(model.morph_rows) + " morph(s), " +
                                   std::to_string(model.camera_rows) + " camera row, " + std::to_string(model.ik_rows) +
                                   " ik row(s), " + std::to_string(model.controller_rows) +
                                   " controller row(s)); every morph row says whether a weight on it changes"
                                   " the picture; this is a reading: not one accounting line was written"));
    return out;
}

}

Operator make_row_model_operator() {
    Operator op{kRowModelOperatorName, {kWayInvoke, false, true, OperatorVisibility::Visible, true}};
    op.summary = "the row model of this session, read now: one row per model / display-frame group / ungrouped"
                 " group / morph category / morph / camera / ik bone / controller (the controllers group holds the"
                 " controllers that are not bones, one row each; a controller that is also a bone is only its bone"
                 " row), each with its stable identity, its display"
                 " name, its level and the frames it has a key on. It renders every model of the session and the"
                 " scene's own camera lane: the camera row and one row per model sit at the top level, and a later"
                 " model's rows carry its prefix (model:1/bone:3) while the first model's keep the spelling they"
                 " always had (bone:3). Rows are addressed by identity, not by visible position, and each morph row"
                 " answers, for its own kind, whether a weight on it changes the picture";
    op.context_requirements = kNeedsWindow;
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_the_row_model(params, ctx); };
    return op;
}

}
