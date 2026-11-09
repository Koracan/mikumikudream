#include "session/operator_list.h"

#include <string>
#include <utility>

#include "operators/interaction_context.h"
#include "session/reading_operators.h"
#include "session/session_decls.h"

namespace mmdm {
namespace session {

Operator make_phases_operator();
Operator make_world_diagnostics_operator();
Operator make_derived_store_operator();
Operator make_derived_store_budget_operator();
Operator make_content_digest_operator();
Operator make_row_model_operator();

OperatorResult invoke_the_session_row(const SessionDecl &row, const Params &params, ReadingContext &ctx) {
    return row.impl.run(ctx, params, ctx.surface);
}

std::function<std::string(const Params &, const InteractionContext &)>
the_session_row_context_rule(const SessionDecl &row) {
    return [&row](const Params &params, const InteractionContext &context) -> std::string {
        return row.impl.refusal(context, params, context.surface);
    };
}

namespace {

Operator make_the_row_operator(const SessionDecl &row) {
    //   露不露面由这一行的 visibility 说，这是这一格的唯一读者（内部动作仍可按名调用，只是不进清单）。
    //   一次调用改不改会话由这一行的 readonly 说：它决定这一条算子带着哪一半答案（见下面的两臂）。
    Operator op{row.name, {row.answer_shape, row.visibility}};
    op.summary = row.doc;
    for (const SessionDeclParam &param : row.params) {
        op.params.push_back(OperatorParam{param.name, param.required, param.help, param.values, param.type});
    }
    op.rules_of_the_context = the_session_row_context_rule(row);
    if (row.readonly) {
        op.set_reads(
            [&row](const Params &params, ReadingContext &ctx) { return invoke_the_session_row(row, params, ctx); });
    } else {
        op.set_does(
            [&row](const Params &params, InteractionContext &ctx) { return invoke_the_session_row(row, params, ctx); });
    }
    return op;
}

}

std::vector<Operator> session_operators() {
    std::vector<Operator> out;
    for (const SessionDecl &row : session_decls()) {
        if (!row.face_note.empty())
            continue;
        out.push_back(make_the_row_operator(row));
    }
    out.push_back(make_phases_operator());
    out.push_back(make_world_diagnostics_operator());
    out.push_back(make_derived_store_operator());
    out.push_back(make_derived_store_budget_operator());
    out.push_back(make_content_digest_operator());
    out.push_back(make_row_model_operator());
    out.push_back(make_open_session_operator());
    out.push_back(make_set_profile_operator());
    //  窗口每一拍读的那五条不是声明表里的行：它们没有"状态文档的一族"这条形状，各有自己的答案。
    for (Operator &op : reading_operators())
        out.push_back(std::move(op));
    return out;
}

} // namespace session
}
