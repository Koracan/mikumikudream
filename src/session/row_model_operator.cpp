#include "session/row_model.h"

#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

#include <memory>
#include <string>

namespace mmdm {
namespace session {
namespace {

const char *const kRowModelOperatorName = "row_model";

OperatorResult run_the_row_model(const Params &params, ReadingContext &ctx) {
    (void)params;
    const session::AppSession &session = static_cast<const session::AppSession &>(ctx.session);
    //  同一次会话里这一问与两块视图那一问是同一个键：第二次问命中会话手里那一份，不再拼一遍。
    const OperatorAnswer answer = ctx.scene_read != nullptr
                                      ? row_model_answer(session)
                                      : OperatorAnswer::of_row_model(std::make_shared<const session::RowModel>(),
                                                                     session::row_model_json(session::RowModel()));
    const session::RowModel &model = *answer.row_model();
    OperatorResult out;
    out.ok = true;
    out.answer = answer;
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

OperatorAnswer row_model_answer(const AppSession &session) {
    const std::shared_ptr<const RowModel> model = std::make_shared<const RowModel>(session.the_row_model());
    return OperatorAnswer::of_row_model(model, row_model_json(*model));
}

Operator make_row_model_operator() {
    Operator op{kRowModelOperatorName, {AnswerShape::RowModel, OperatorVisibility::Visible}};
    op.summary = "the row model of this session, read now: one row per model / display-frame group / ungrouped"
                 " group / morph category / morph / camera / ik bone / controller (the controllers group holds the"
                 " controllers that are not bones, one row each; a controller that is also a bone is only its bone"
                 " row), each with its stable identity, its display"
                 " name, its level and the frames it has a key on. It renders every model of the session and the"
                 " scene's own camera lane: the camera row and one row per model sit at the top level, and a later"
                 " model's rows carry its prefix (model:1/bone:3) while the first model's keep the spelling they"
                 " always had (bone:3). Rows are addressed by identity, not by visible position, and each morph row"
                 " answers, for its own kind, whether a weight on it changes the picture";
    op.set_reads([](const Params &params, ReadingContext &ctx) { return run_the_row_model(params, ctx); });
    return op;
}

} // namespace session
}
