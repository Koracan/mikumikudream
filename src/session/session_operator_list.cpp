#include "session/operator_list.h"

#include <string>
#include <utility>

#include "operators/interaction_context.h"
#include "session/session_decls.h"

namespace mmdm {

Operator make_beat_schedule_operator();
Operator make_phases_operator();
Operator make_gizmo_dump_operator();
Operator make_timeline_dump_operator();
Operator make_viewport_dump_operator();
Operator make_content_digest_operator();
Operator make_row_model_operator();

namespace {

unsigned requirements_of(SessionDeclContext context) {
    switch (context) {
    case SessionDeclContext::Session:
        return kNeedsWindow | kNeedsSession;
    case SessionDeclContext::None:
        break;
    }
    return kNeedsWindow;
}

}

OperatorResult invoke_the_session_row(const SessionDecl &row, const Params &params, InteractionContext &ctx) {
    OperatorResult out;
    if (ctx.session == nullptr) {
        out.refuse(missing_context_reason(kNeedsSession, row.name));
        return out;
    }
    return row.impl.run(*ctx.session, params, ctx.surface);
}

std::function<std::string(const Params &, const InteractionContext *)>
the_session_row_context_rule(const SessionDecl &row) {
    return [&row](const Params &params, const InteractionContext *context) -> std::string {
        if (context == nullptr)
            return std::string();
        if (context->session == nullptr)
            return missing_context_reason(kNeedsSession, row.name);
        return row.impl.refusal(context->session, params, context->surface);
    };
}

namespace {

Operator make_the_row_operator(const SessionDecl &row) {
    //   读 / 做 由这一行的 kind 说：NamedReading 那几条一行账都不写，其余每一条恰好一行；露不露面由这一行的
    //   visibility 说，这是这一格的唯一读者（内部动作仍可按名调用，只是不进清单）。
    Operator op{row.name, {kWayInvoke, false, true, row.visibility, row.kind == SessionDeclKind::NamedReading}};
    op.summary = row.doc;
    for (const SessionDeclParam &param : row.params) {
        op.params.push_back(
            OperatorParam{param.name, param.required, param.help, param.values, param.type, param.ways});
    }
    op.context_requirements = requirements_of(row.context);
    op.rules_of_the_context = the_session_row_context_rule(row);
    op.invoke = [&row](const Params &params, InteractionContext &ctx) {
        return invoke_the_session_row(row, params, ctx);
    };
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
    out.push_back(make_beat_schedule_operator());
    out.push_back(make_phases_operator());
    out.push_back(make_gizmo_dump_operator());
    out.push_back(make_timeline_dump_operator());
    out.push_back(make_viewport_dump_operator());
    out.push_back(make_content_digest_operator());
    out.push_back(make_row_model_operator());
    return out;
}

}
