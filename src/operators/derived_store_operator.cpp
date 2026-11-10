#include "core/log_line.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

namespace {

constexpr const char *kDerivedStoreOperatorName = "derived_store";
constexpr const char *kDerivedStoreBudgetOperatorName = "derived_store_budget";

}

//   存储自己的账：每一类占了多少字节、预算下丢过几格、帧缓存问过几次答过几次。它是读数，不是答案的一部分。
Operator make_derived_store_operator() {
    Operator op{kDerivedStoreOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesNothing}};
    op.summary = "the derived store's own ledger, read now (version 2: the picture left the store, so the first"
                 " class is the assembly alone): the byte budget, the bytes held per class (assembly / row model and"
                 " digests / frame cache and per-frame records / parsed graphs / world and snapshot), how many slots a"
                 " budget dropped per class, how frames are held, and how many frame cache queries were asked and"
                 " answered. It is a reading: no cache is filled or dropped by it";
    op.set_the_implementation([](const Params &, const ReadingContext &ticket) -> OperatorResult {
        const AppSession &session = static_cast<const AppSession &>(ticket.session);
        OperatorResult result;
        result.ok = true;
        result.data_json = session.derived_store_ledger_json();
        result.log.push_back(log_line(LogLevel::Ok, std::string(kDerivedStoreOperatorName) + ": " +
                                                        one_line(session.derived_store_ledger_text())));
        return result;
    });
    return op;
}

//   预算是一格可点的上限：点它就是把上限说成这个字节数（正数）。丢什么由存储按可重算性自己说。
Operator make_derived_store_budget_operator() {
    Operator op{kDerivedStoreBudgetOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesNothing}};
    op.summary = "set the byte budget of the derived store: bytes = the cap the store settles to after every call."
                 " Over the cap it drops whole classes in the order assembly, row model and digests, frame cache and"
                 " per-frame records, parsed graphs; the world and its snapshot are never dropped by a budget (the"
                 " world changes only with its own key), and neither is the picture the host holds. Answers the ledger"
                 " after this settle";
    op.params.push_back(OperatorParam{"bytes", true,
                                      "the cap in bytes (a positive whole number; 0 and negative are refused by"
                                      " name)",
                                      "", ParamType::Integer});
    op.set_the_implementation([](const Params &params, WritingContext &ticket) -> OperatorResult {
        AppSession &session = static_cast<AppSession &>(ticket.session);
        OperatorResult result;
        int bytes = 0;
        const std::string problem = param_integer(params, kDerivedStoreBudgetOperatorName, "bytes", &bytes);
        if (!problem.empty()) {
            result.refuse(problem);
            return result;
        }
        std::string why;
        if (!session.set_the_derived_store_budget(bytes, &why)) {
            result.refuse(std::string(kDerivedStoreBudgetOperatorName) + ": refusing: " + why + "; nothing was done");
            return result;
        }
        session.settle_the_derived_budget();
        result.ok = true;
        result.data_json = session.derived_store_ledger_json();
        result.log.push_back(log_line(LogLevel::Ok, std::string(kDerivedStoreBudgetOperatorName) +
                                                        ": the derived"
                                                        " store's budget is now " +
                                                        std::to_string(bytes) + " bytes; " +
                                                        one_line(session.derived_store_ledger_text())));
        return result;
    });
    return op;
}

}
}
