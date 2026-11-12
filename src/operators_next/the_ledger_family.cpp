#include "operators_next/the_ledger_family.h"

#include "core/log_line.h"
#include "io/json_writer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/the_answer.h"

#include <array>
#include <string>

namespace mmdm {
namespace operators {

namespace {

//   Which edition of this reading a reader is looking at: the cells it names and what each of them holds. A number that
//   never moves would leave two runs of the program comparing two different accounts as if they were one.
constexpr long long kTheLedgerVersion = 4;

//   The account as the text it is answered with: one row per cell, the same rows read twice (what each cell costs now
//   and what a cap has dropped of it), plus the cap, the total, and the three counts a byte figure cannot say.
std::string the_ledger_text(const DerivedStore &store) {
    const std::array<DerivedStore::CellAccount, kDerivedCellCount> cells = store.the_account();
    std::string held;
    std::string dropped;
    for (const DerivedStore::CellAccount &cell : cells) {
        held += (held.empty() ? "" : ",") + json::quote(cell.name) + ":" + json::integer(cell.bytes);
        dropped += (dropped.empty() ? "" : ",") + json::quote(cell.name) + ":" + json::integer(cell.dropped);
    }
    return "{\"version\":" + json::integer(kTheLedgerVersion) +
           ",\"budget_bytes\":" + json::integer(store.budget_bytes) +
           ",\"held_bytes\":" + json::integer(store.held_bytes()) + ",\"held\":{" + held + "},\"dropped\":{" + dropped +
           "},\"frames_held\":" + json::integer(static_cast<long long>(store.frames.size())) +
           ",\"evidence_slots\":" + json::integer(static_cast<long long>(store.product_evidence.size())) +
           ",\"states_computed\":" + json::integer(store.state.changes) + "}";
}

//   The same account in one sentence: what the store holds, what it settles to, and what a cap has cost it so far.
std::string the_account_line(const DerivedStore &store) {
    const std::array<DerivedStore::CellAccount, kDerivedCellCount> cells = store.the_account();
    long long dropped = 0;
    std::string names;
    for (const DerivedStore::CellAccount &cell : cells) {
        dropped += cell.dropped;
        names += (names.empty() ? "" : ", ") + std::string(cell.name);
    }
    return "the store holds " + std::to_string(store.held_bytes()) + " byte(s) against a cap of " +
           std::to_string(store.budget_bytes) + " over " + std::to_string(cells.size()) + " cell(s) (" + names +
           "), and a cap has dropped " + std::to_string(dropped) +
           " cell(s) so far; the parsed assets are the asset cache's own account and stand outside this one";
}

//   The store's own account, read now. Nothing here is one of the three values: the store belongs to this layer, so the
//   answer is the account of a cache and not a cell of the session, and reading it fills and drops nothing.
AnswerNothing the_account_of_the_store(const Params &, const EditData &, const session::View &,
                                       const session::EditStack &) {
    const DerivedStore &store = the_derived_store();
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_ledger_text(store);
    answer.log.assign(1, log_line(LogLevel::Ok, "derived_store: " + the_account_line(store) +
                                                    "; this is a reading: it wrote nothing"));
    return answer;
}

//   The cap the store settles to, read or moved. The cell belongs to the store, and the store is reached through its
//   own door and not through a parameter: this call writes that cell and nothing else, which is what the four-parameter
//   form says. The settle itself is the door's, once per scope, so the account this answer carries is the one that
//   stands at the moment of the call.
AnswerNothing the_cap_of_the_store(const Params &params, const EditData &, const session::View &,
                                   const session::EditStack &) {
    DerivedStore &store = the_derived_store();
    std::string refusal;
    bool moved = false;
    if (param_named(params, "bytes")) {
        const std::string written = param_text(params, "bytes");
        int bytes = 0;
        const std::string problem = param_integer(params, "derived_store_budget", "bytes", &bytes);
        if (!problem.empty() || bytes <= 0) {
            refusal = "derived_store_budget: refusing: " +
                      (problem.empty() ? "a cap of '" + written +
                                             "' bytes is not one - the store settles to a positive whole number of"
                                             " bytes, and a store with no cap is not this store"
                                       : problem) +
                      "; nothing was done";
        } else {
            store.budget_bytes = bytes;
            moved = true;
        }
    }
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_ledger_text(store);
    if (!refusal.empty()) {
        answer.refuse(refusal);
        return answer;
    }
    answer.log.assign(
        1,
        log_line(LogLevel::Ok, moved ? "derived_store_budget: the cap is now " + std::to_string(store.budget_bytes) +
                                           " byte(s), and the store settles to it when this call's scope closes; " +
                                           the_account_line(store)
                                     : "derived_store_budget: the cap stands at " + std::to_string(store.budget_bytes) +
                                           " byte(s) and this call moved nothing; " + the_account_line(store)));
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The cap's call moves a cell of the store and still takes four parameters, because the cell it moves is
//   the store's and not the layer's state.
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cap_of_the_store)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cap_of_the_store)>);

template <class Implementation>
Operator a_ledger_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_ledger_family() {
    Operator derived_store = a_ledger_reading("derived_store", OperatorVisibility::Internal, the_account_of_the_store);
    derived_store.summary =
        "this layer's store, read now: the cells it holds, the bytes each of them stands for, the cap"
        " it settles to, and how many cells a cap has dropped so far. The parsed assets are the"
        " asset cache's own account and are not in this one. It is a reading: no cell is filled or"
        " dropped by it";
    add_operator(derived_store);

    Operator derived_store_budget =
        a_ledger_reading("derived_store_budget", OperatorVisibility::Internal, the_cap_of_the_store);
    derived_store_budget.summary =
        "the cap this layer's store settles to, read or moved: bytes = the cap in bytes (a positive whole number; 0"
        " and negative are refused by name), or left out for the cap it stands at now. A cap over the store drops whole"
        " cells the cheapest to rebuild first - the resolved profile, where the timeline ends, the frame notebook, then"
        " a model's product evidence - and the store settles when the call's scope closes. It writes none of the three"
        " values";
    derived_store_budget.params = {OperatorParam{"bytes", false,
                                                 "the cap in bytes, a positive whole number; 0 and negative are refused"
                                                 " by name. Left out, this call reads the cap and moves nothing",
                                                 "", ParamType::Integer, false}};
    add_operator(derived_store_budget);
}

}
}
