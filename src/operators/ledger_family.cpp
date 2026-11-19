#include "operators/ledger_family.h"

#include "core/log_line.h"
#include "eval/ik_apply.h"
#include "io/json_writer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/world.h"

#include <string>

namespace mmdm {
namespace operators {

namespace {

//   Which edition of this reading a reader is looking at: the cells it names and what each of them holds. A number that
//   never moves would leave two runs of the program comparing two different accounts as if they were one.
constexpr long long kTheLedgerVersion = 9;

//   The controller half's own account: what the last run of it read on the frame in hand, and how many times this store
//   has run it. Every count is the half's and not the process's - the constraints, the ones a controller drove, solved,
//   refused, left without a value, switched off, the worst residual and the constraint it belongs to, and what the half
//   paid to say anything at all.
std::string the_ik_half_text(const DerivedStore &store) {
    const IkApplyReadings &readings = store.the_ik_half();
    return "{\"ran\":" + std::string(readings.ran ? "true" : "false") +
           ",\"runs\":" + json::integer(store.the_ik_half_runs()) +
           ",\"constraints\":" + json::integer(static_cast<long long>(readings.constraints)) +
           ",\"controller_sourced\":" + json::integer(static_cast<long long>(readings.controller_sourced)) +
           ",\"solved\":" + json::integer(static_cast<long long>(readings.solved)) +
           ",\"refused\":" + json::integer(static_cast<long long>(readings.refused)) +
           ",\"without_a_value\":" + json::integer(static_cast<long long>(readings.without_a_value)) +
           ",\"switched_off\":" + json::integer(static_cast<long long>(readings.switched_off)) +
           ",\"max_residual\":" + json::number(readings.max_residual) + ",\"worst\":" + json::quote(readings.worst) +
           ",\"entries\":" + json::integer(static_cast<long long>(readings.entries.size())) +
           ",\"pose_copies\":" + json::integer(static_cast<long long>(readings.pose_copies)) +
           ",\"sampler_builds\":" + json::integer(static_cast<long long>(readings.sampler_builds)) +
           ",\"controller_samples\":" + json::integer(static_cast<long long>(readings.controller_samples)) +
           ",\"hierarchy_builds\":" + json::integer(static_cast<long long>(readings.hierarchy_builds)) +
           ",\"internal_pose_copies\":" + json::integer(static_cast<long long>(readings.internal_pose_copies)) + "}";
}

//   The account as the text it is answered with: one row per cell, the same rows read twice (what each cell costs now
//   and what a cap has dropped of it), plus the cap, the total, and the three counts a byte figure cannot say.
std::string the_ledger_text(const DerivedStore &store) {
    const DerivedStore::Account account = store.the_account();
    std::string held;
    std::string dropped;
    for (const DerivedStore::CellAccount &cell : account.cells) {
        held += (held.empty() ? "" : ",") + json::quote(cell.name) + ":" + json::integer(cell.bytes);
        dropped += (dropped.empty() ? "" : ",") + json::quote(cell.name) + ":" + json::integer(cell.dropped);
    }
    return "{\"version\":" + json::integer(kTheLedgerVersion) +
           ",\"budget_bytes\":" + json::integer(store.budget_bytes) +
           ",\"held_bytes\":" + json::integer(store.held_bytes()) + ",\"held\":{" + held + "},\"dropped\":{" + dropped +
           "},\"frames_held\":" + json::integer(static_cast<long long>(store.frames.size())) +
           ",\"evidence_slots\":" + json::integer(static_cast<long long>(store.product_evidence.size())) +
           ",\"states_computed\":" + json::integer(store.state.changes) + ",\"ik_half\":" + the_ik_half_text(store) +
           "}";
}

//   The same account in one sentence: what the store holds, what it settles to, and what a cap has cost it so far.
std::string the_account_line(const DerivedStore &store) {
    const DerivedStore::Account account = store.the_account();
    long long dropped = 0;
    std::string names;
    for (const DerivedStore::CellAccount &cell : account.cells) {
        dropped += cell.dropped;
        names += (names.empty() ? "" : ", ") + std::string(cell.name);
    }
    return "the store holds " + std::to_string(store.held_bytes()) + " byte(s) against a cap of " +
           std::to_string(store.budget_bytes) + " over " + std::to_string(account.cells.size()) + " cell(s) (" + names +
           "), and a cap has dropped " + std::to_string(dropped) +
           " cell(s) so far; the parsed assets are the asset cache's own account and stand outside this one";
}

//   The world's own account as the text it is answered with: the cells of one world, each its own number.
std::string the_world_text(const WorldAccount &account) {
    return "{\"world_builds\":" + json::integer(account.world_builds) +
           ",\"snapshot_restores\":" + json::integer(account.snapshot_restores) +
           ",\"replayed_frames\":" + json::integer(account.replayed_frames) +
           ",\"hit\":" + (account.hit ? "true" : "false") + ",\"substeps\":" + json::integer(account.substeps) +
           ",\"steps\":" + json::integer(account.steps) + ",\"moves\":" + json::integer(account.moves) +
           ",\"elapsed_ms\":" + json::number(account.elapsed_ms) + "}";
}

//   The same account in one sentence: what the world has paid, and whether the last read moved it at all.
std::string the_world_line(const WorldAccount &account) {
    return "the world has been built " + std::to_string(account.world_builds) + " time(s) and has taken " +
           std::to_string(account.steps) + " step(s) over its whole life; its last read " +
           (account.hit ? "was a hit (it took no substep)"
                        : "took " + std::to_string(account.substeps) + " substep(s)") +
           ", a snapshot has put it back " + std::to_string(account.snapshot_restores) + " time(s) and replayed " +
           std::to_string(account.replayed_frames) + " frame(s) in those tails";
}

//   The world's account, read now. No cell of it is one of the three values: the world belongs to this layer, and this
//   answer is the cost's own reading - it fills nothing, drops nothing and moves no frame.
Answer the_account_of_the_world(const Params &, const EditData &, const session::View &, const session::EditStack &) {
    const WorldAccount account = the_world_account();
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_world_text(account);
    answer.log.assign(1, log_line(LogLevel::Ok, "world_diagnostics: " + the_world_line(account) +
                                                    "; this is a diagnostics reading: not one accounting line was"
                                                    " written"));
    return answer;
}

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. The next read
//   builds one again. It is not an edit and it moves no frame, and the count of builds carries on because that number
//   belongs to the stepper, which is the machine and not the world it built. Only the real-time preview has a world
//   that carries its own history: the export preview replays it from the start frame on every read, so there is
//   nothing to reseed there and the call is refused by name.
Answer the_world_thrown_away(const Params &, const EditData &, const session::View &view, const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    if (view.preview() != session::kPreviewRealTime) {
        answer.refuse("reset_physics: refusing: this session is in the '" + view.preview() +
                      "' preview and only the '" + session::kPreviewRealTime +
                      "' preview has a world that carries its own history - in the '" + view.preview() +
                      "' preview every read that needs the world replays it from the start frame, so there is nothing"
                      " to reseed (switch with set_preview('" +
                      session::kPreviewRealTime + "') first); nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    if (!reset_the_world()) {
        answer.refuse("reset_physics: refusing: this store holds no physics world (the document's physics cell is off,"
                      " or no frame has been moved yet), so there is nothing to reseed; nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::string message =
        "reset physics: the world the store held is gone - every body, every snapshot and the key it was built on - and"
        " the next read that needs it builds one again (" +
        the_world_line(the_world_account()) +
        "). It is not an edit: the frame number does not move, the motion is untouched and no undo entry is made";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The store's own account, read now. Nothing here is one of the three values: the store belongs to this layer, so the
//   answer is the account of a cache and not a cell of the session, and reading it fills and drops nothing.
Answer the_account_of_the_store(const Params &, const EditData &, const session::View &, const session::EditStack &) {
    const DerivedStore &store = the_derived_store();
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_ledger_text(store);
    answer.log.assign(1, log_line(LogLevel::Ok, "derived_store: " + the_account_line(store) + "; " +
                                                    ik_apply_text(store.the_ik_half()) + ", and that half has run " +
                                                    std::to_string(store.the_ik_half_runs()) +
                                                    " time(s) in this store's life; this is a reading: it wrote"
                                                    " nothing"));
    return answer;
}

//   The cap the store settles to, moved by this call. The cell belongs to the store, and the store is reached through
//   its own door and not through a parameter: this call writes that cell and nothing else, which is what the
//   four-parameter form says. The settle itself is the door's, once per scope, so the account this answer carries is
//   the one that stands at the moment of the call.
Answer the_cap_of_the_store(const Params &params, const EditData &, const session::View &, const session::EditStack &) {
    DerivedStore &store = the_derived_store();
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = the_ledger_text(store);
    const std::string written = param_text(params, "bytes");
    int bytes = 0;
    const std::string problem = param_integer(params, "derived_store_budget", "bytes", &bytes);
    if (!problem.empty() || bytes <= 0) {
        answer.refuse("derived_store_budget: refusing: " +
                      (problem.empty() ? "a cap of '" + written +
                                             "' bytes is not one - the store settles to a positive whole number of"
                                             " bytes, and a store with no cap is not this store"
                                       : problem) +
                      "; nothing was done");
        return answer;
    }
    store.budget_bytes = bytes;
    answer.reading.text = the_ledger_text(store);
    answer.log.assign(1, log_line(LogLevel::Ok, "derived_store_budget: the cap is now " + std::to_string(bytes) +
                                                    " byte(s), and the store settles to it when this call's scope"
                                                    " closes; " +
                                                    the_account_line(store)));
    return answer;
}

//   The cheapest call that still goes through the door: it reads none of the three values, writes none of them, and
//   answers one line. What one call costs when the call is the only thing it does.
Answer the_no_op(const Params &, const EditData &, const session::View &, const session::EditStack &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = "no_op: the call reached the door and did nothing";
    answer.log.assign(1, log_line(LogLevel::Ok, "no_op: nothing was read of the three values and nothing was written"));
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The cap and the world's reset move a cell of the store and still take four parameters, because the cell
//   they move is the store's and not the layer's state.
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cap_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_world)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_world_thrown_away)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cap_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_world)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_world_thrown_away)>);
static_assert(writes_of_the_implementation<decltype(&the_no_op)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_no_op)>);

template <class Implementation>
Operator a_ledger_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

//   The cells the account's two tables hold, in the order it writes them: the same row read twice (what each cell
//   costs now and what a cap has dropped of it), so the two tables declare one list.
const std::vector<DataField> &the_ledger_cells() {
    static const std::vector<DataField> cells{{"gesture", DataType::Integer},
                                              {"profile", DataType::Integer},
                                              {"timeline_end", DataType::Integer},
                                              {"parsed_graphs", DataType::Integer},
                                              {"derived_graphs", DataType::Integer},
                                              {"controller_graph", DataType::Integer},
                                              {"row_model", DataType::Integer},
                                              {"frames", DataType::Integer},
                                              {"product_evidence", DataType::Integer},
                                              {"assembly", DataType::Integer},
                                              {"rig", DataType::Integer},
                                              {"state", DataType::Integer},
                                              {"world", DataType::Integer}};
    return cells;
}

//   The account as a declaration: the two readings of it answer the same text, so they declare it once.
AnswerData the_ledger_declaration() {
    return AnswerData{
        "the cells this layer's store holds and what each of them costs, the cap it settles to, the cells a cap has"
        " dropped, and what the controller half of the IK read on the frame in hand",
        {{"version", DataType::Integer, false, {}, "which edition of this account a reader is looking at"},
         {"budget_bytes", DataType::Integer},
         {"held_bytes", DataType::Integer},
         {"held", DataType::Object, false, the_ledger_cells()},
         {"dropped", DataType::Object, false, the_ledger_cells()},
         {"frames_held", DataType::Integer},
         {"evidence_slots", DataType::Integer},
         {"states_computed", DataType::Integer},
         {"ik_half",
          DataType::Object,
          false,
          {{"ran", DataType::Boolean, false, {}, "whether the half ran on the frame in hand"},
           {"runs", DataType::Integer},
           {"constraints", DataType::Integer},
           {"controller_sourced", DataType::Integer},
           {"solved", DataType::Integer},
           {"refused", DataType::Integer},
           {"without_a_value", DataType::Integer},
           {"switched_off", DataType::Integer},
           {"max_residual", DataType::Number},
           {"worst", DataType::Text, false, {}, "the constraint the worst residual belongs to"},
           {"entries", DataType::Integer},
           {"pose_copies", DataType::Integer},
           {"sampler_builds", DataType::Integer},
           {"controller_samples", DataType::Integer},
           {"hierarchy_builds", DataType::Integer},
           {"internal_pose_copies", DataType::Integer}}}}};
}

}

void register_the_ledger_family() {
    Operator derived_store = a_ledger_reading("derived_store", OperatorVisibility::Internal, the_account_of_the_store);
    derived_store.summary =
        "this layer's store, read now: the cells it holds, the bytes each of them stands for, the cap"
        " it settles to, and how many cells a cap has dropped so far. The parsed assets are the"
        " asset cache's own account and are not in this one. It is a reading: no cell is filled or"
        " dropped by it";
    derived_store.answer_data = the_ledger_declaration();
    add_operator(derived_store);

    Operator derived_store_budget =
        a_ledger_reading("derived_store_budget", OperatorVisibility::Internal, the_cap_of_the_store);
    derived_store_budget.summary =
        "set the cap this layer's store settles to: bytes = the cap in bytes (a positive whole number; 0 and negative"
        " are refused by name). A cap over the store drops whole cells the cheapest to rebuild first - the resolved"
        " profile, where the timeline ends, the frame notebook, then a model's product evidence - and the store settles"
        " when the call's scope closes. It writes none of the three values";
    derived_store_budget.params = {OperatorParam{"bytes", true,
                                                 "the cap in bytes, a positive whole number; 0 and negative are refused"
                                                 " by name",
                                                 "", ParamType::Integer, false}};
    derived_store_budget.answer_data = the_ledger_declaration();
    add_operator(derived_store_budget);

    Operator world_diagnostics =
        a_ledger_reading("world_diagnostics", OperatorVisibility::Internal, the_account_of_the_world);
    world_diagnostics.summary =
        "what this layer's world has paid, read now: how many times it was built over the stepper's whole life, how"
        " many times a snapshot put it back, how many frames such a tail replayed, whether the last read was a hit (the"
        " world took no substep), how many substeps that read took, how many steps the world has taken over its whole"
        " life, and how long the last read took in milliseconds. None of it is a cell of any of the three values: it is"
        " the cost's own reading, and it fills and moves nothing";
    world_diagnostics.answer_data = AnswerData{
        "what this layer's world has paid: how often it was built, restored and replayed, and what its last read"
        " cost",
        {{"world_builds", DataType::Integer},
         {"snapshot_restores", DataType::Integer},
         {"replayed_frames", DataType::Integer},
         {"hit", DataType::Boolean},
         {"substeps", DataType::Integer},
         {"steps", DataType::Integer},
         {"moves", DataType::Integer},
         {"elapsed_ms", DataType::Number}}};
    add_operator(world_diagnostics);

    Operator no_op = a_ledger_reading("no_op", OperatorVisibility::Internal, the_no_op);
    no_op.summary =
        "reach the door and return: this call reads no cell of the three values, writes none, and answers one line."
        " It is what one call costs when the call itself is the only thing the call does";
    add_operator(no_op);

    Operator reset_physics = a_ledger_reading("reset_physics", OperatorVisibility::Visible, the_world_thrown_away);
    reset_physics.summary =
        "discard the world this layer's store holds: every body, every snapshot and the key it was built on go with it,"
        " the next read builds one again, the frame number does not move, the motion is untouched, nothing enters the"
        " undo stack, and the count of builds carries on because it belongs to the stepper. A store that holds no world"
        " has nothing to reseed and is refused by name";
    add_operator(reset_physics);
}

}
}
