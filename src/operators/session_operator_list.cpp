#include "operators/session_operator_list.h"

#include <string>
#include <type_traits>
#include <utility>
#include <variant>

#include "core/__TO_REMOVE_operator_call.h"
#include "operators/operator_call.h"
#include "session/app_session.h"
#include "operators/reading_operators.h"
#include "operators/session_decls.h"

namespace mmdm {
namespace session {

Operator make_phases_operator();
Operator make_world_diagnostics_operator();
Operator make_derived_store_operator();
Operator make_derived_store_budget_operator();
Operator make_content_digest_operator();
Operator make_row_model_operator();

std::function<std::string(const Params &, const ReadingContext &)> the_session_row_refusal(const SessionDecl &row) {
    return [&row](const Params &params, const ReadingContext &context) -> std::string {
        return row.impl.refusal(context, params, context.surface);
    };
}

namespace {

Operator make_the_row_operator(const SessionDecl &row) {
    //   露不露面由这一行的 visibility 说，这是这一格的唯一读者（内部动作仍可按名调用，只是不进清单）。
    //   这一次调用写哪一份输入由这一行的 writes 说，声明里那一格就是它。
    Operator op{row.name, {row.answer_shape, row.visibility, row.writes}};
    op.summary = row.doc;
    for (const SessionDeclParam &param : row.params) {
        op.params.push_back(OperatorParam{param.name, param.required, param.help, param.values, param.type});
    }
    //   这一行的实现收哪一半，由它自己的类型说。会写的那一行在声明表这一处把会话那一份取出来（它是唯一知道
    //   "可写的那一半就是这一份会话"的地方），不写的那一行拿到的是借条上那半只读的。
    std::visit(
        [&op](const auto &impl) {
            using Impl = std::decay_t<decltype(impl)>;
            if constexpr (std::is_same_v<Impl, SessionReadingImpl>) {
                op.set_the_implementation(
                    [&impl](const Params &params, const ReadingContext &read) { return impl.run(read, params); });
            } else {
                op.set_the_implementation([&impl](const Params &params, WritingContext &context) {
                    return impl.run(context.session, context.read, params);
                });
            }
        },
        row.impl.run);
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
