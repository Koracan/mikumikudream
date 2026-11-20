#include "operators/ledger_family.h"

#include "eval/ik_apply.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/world.h"

#include <string>

namespace mmdm {
namespace operators {

namespace {

//   Which edition of this reading a reader is looking at: the cells it names and what each of them holds. A number that
//   never moves would leave two runs of the program comparing two different accounts as if they were one.
constexpr long long kTheLedgerVersion = 9;

//   The store's own account: the cells it holds, what each of them costs now, what a cap has dropped of it, the cap
//   itself, the total, the three counts a byte figure cannot say, and the controller half of the IK read on the frame in
//   hand. A call that moved the cap says so as written.
void write_the_ledger_data(OperatorData &data, const DerivedStore &store, bool written) {
    const DerivedStore::Account account = store.account();
    data.key("version").integer(kTheLedgerVersion);
    data.key("budget_bytes").integer(store.budget_bytes);
    data.key("held_bytes").integer(account.total());
    data.key("held").begin_object();
    for (const DerivedStore::CellAccount &cell : account.cells)
        data.key(cell.name).integer(cell.bytes);
    data.end_object();
    data.key("dropped").begin_object();
    for (const DerivedStore::CellAccount &cell : account.cells)
        data.key(cell.name).integer(cell.dropped);
    data.end_object();
    data.key("frames_held").integer(static_cast<long long>(store.frames.size()));
    data.key("evidence_slots").integer(static_cast<long long>(store.product_evidence.size()));
    data.key("states_computed").integer(store.state.changes);
    const IkApplyReadings &ik = store.ik_half();
    data.key("ik_half").begin_object();
    data.key("ran").truth(ik.ran);
    data.key("runs").integer(store.ik_half_runs());
    data.key("constraints").integer(static_cast<long long>(ik.constraints));
    data.key("controller_sourced").integer(static_cast<long long>(ik.controller_sourced));
    data.key("solved").integer(static_cast<long long>(ik.solved));
    data.key("refused").integer(static_cast<long long>(ik.refused));
    data.key("without_a_value").integer(static_cast<long long>(ik.without_a_value));
    data.key("switched_off").integer(static_cast<long long>(ik.switched_off));
    data.key("max_residual").number(ik.max_residual);
    data.key("worst").text(ik.worst);
    data.key("entries").integer(static_cast<long long>(ik.entries.size()));
    data.key("pose_copies").integer(static_cast<long long>(ik.pose_copies));
    data.key("sampler_builds").integer(static_cast<long long>(ik.sampler_builds));
    data.key("controller_samples").integer(static_cast<long long>(ik.controller_samples));
    data.key("hierarchy_builds").integer(static_cast<long long>(ik.hierarchy_builds));
    data.key("internal_pose_copies").integer(static_cast<long long>(ik.internal_pose_copies));
    data.end_object();
    if (written)
        data.key("written").truth(true);
}

//   The world's own account: the cells of one world, each its own number.
void write_the_world_data(OperatorData &data, const WorldAccount &account) {
    data.key("world_builds").integer(account.world_builds);
    data.key("snapshot_restores").integer(account.snapshot_restores);
    data.key("replayed_frames").integer(account.replayed_frames);
    data.key("hit").truth(account.hit);
    data.key("substeps").integer(account.substeps);
    data.key("steps").integer(account.steps);
    data.key("moves").integer(account.moves);
    data.key("elapsed_ms").number(account.elapsed_ms);
}

//   The world's account, read now. No cell of it is one of the three values: the world belongs to this layer, and this
//   answer is the cost's own reading - it fills nothing, drops nothing and moves no frame.
Answer account_of_the_world(const Params &, OperatorData data, const EditData &, const session::View &,
                            const session::EditStack &) {
    write_the_world_data(data, world_account());
    Answer answer;
    return answer;
}

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. The next read
//   builds one again. It is not an edit and it moves no frame, and the count of builds carries on because that number
//   belongs to the stepper, which is the machine and not the world it built. Only the real-time preview has a world
//   that carries its own history: the export preview replays it from the start frame on every read, so there is
//   nothing to reseed there and the call is refused by name.
Answer world_thrown_away(const Params &, OperatorData data, const EditData &, const session::View &view,
                         const session::EditStack &) {
    Answer answer;
    if (view.preview() != session::kPreviewRealTime) {
        answer.refuse("reset_physics: refusing: this session is in the '" + view.preview() +
                      "' preview and only the '" + session::kPreviewRealTime +
                      "' preview has a world that carries its own history - in the '" + view.preview() +
                      "' preview every read that needs the world replays it from the start frame, so there is nothing"
                      " to reseed (switch with set_preview('" +
                      session::kPreviewRealTime + "') first); nothing was done");
        return answer;
    }
    if (!reset_the_world()) {
        answer.refuse("reset_physics: refusing: this store holds no physics world (the document's physics cell is off,"
                      " or no frame has been moved yet), so there is nothing to reseed; nothing was done");
        return answer;
    }
    data.key("written").truth(true);
    write_the_world_data(data, world_account());
    return answer;
}

//   The store's own account, read now. Nothing here is one of the three values: the store belongs to this layer, so the
//   answer is the account of a cache and not a cell of the session, and reading it fills and drops nothing.
Answer account_of_the_store(const Params &, OperatorData data, const EditData &, const session::View &,
                            const session::EditStack &) {
    write_the_ledger_data(data, derived_store(), false);
    Answer answer;
    return answer;
}

//   The cap the store settles to, moved by this call. The cell belongs to the store, and the store is reached through
//   its own door and not through a parameter: this call writes that cell and nothing else, which is what the
//   four-parameter form says. The settle itself is the door's, once per scope, so the account this answer carries is
//   the one that stands at the moment of the call.
Answer cap_of_the_store(const Params &params, OperatorData data, const EditData &, const session::View &,
                        const session::EditStack &) {
    DerivedStore &store = derived_store();
    const std::string written = param_text(params, "bytes");
    int bytes = 0;
    const std::string problem = param_integer(params, "derived_store_budget", "bytes", &bytes);
    if (!problem.empty() || bytes <= 0) {
        Answer answer;
        answer.refuse("derived_store_budget: refusing: " +
                      (problem.empty() ? "a cap of '" + written +
                                             "' bytes is not one - the store settles to a positive whole number of"
                                             " bytes, and a store with no cap is not this store"
                                       : problem) +
                      "; nothing was done");
        return answer;
    }
    store.budget_bytes = bytes;
    write_the_ledger_data(data, store, true);
    Answer answer;
    return answer;
}

//   The cheapest call that still goes through the door: it reads none of the three values, writes none of them, and
//   answers that it did nothing.
Answer no_op(const Params &, OperatorData data, const EditData &, const session::View &, const session::EditStack &) {
    data.key("no_op").truth(true);
    Answer answer;
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The cap and the world's reset move a cell of the store and still take four parameters, because the cell
//   they move is the store's and not the layer's state.
static_assert(writes_of_the_implementation<decltype(&account_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&cap_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&account_of_the_world)>.empty());
static_assert(writes_of_the_implementation<decltype(&world_thrown_away)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&account_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&cap_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&account_of_the_world)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&world_thrown_away)>);
static_assert(writes_of_the_implementation<decltype(&no_op)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&no_op)>);

template <class Implementation>
Operator a_ledger_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_ledger_family() {
    Operator derived_store_op = a_ledger_reading("derived_store", OperatorVisibility::Internal, account_of_the_store);
    derived_store_op.summary =
        "this layer's store, read now: the cells it holds, the bytes each of them stands for, the cap"
        " it settles to, and how many cells a cap has dropped so far. The parsed assets are the"
        " asset cache's own account and are not in this one. It is a reading: no cell is filled or"
        " dropped by it";
    derived_store_op.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_ledger_data(data, derived_store(), false);
    };
    add_operator(derived_store_op);

    Operator derived_store_budget =
        a_ledger_reading("derived_store_budget", OperatorVisibility::Internal, cap_of_the_store);
    derived_store_budget.summary =
        "set the cap this layer's store settles to: bytes = the cap in bytes (a positive whole number; 0 and negative"
        " are refused by name). A cap over the store drops whole cells the cheapest to rebuild first - the resolved"
        " profile, where the timeline ends, the frame notebook, then a model's product evidence - and the store settles"
        " when the call's scope closes. It writes none of the three values; written says the cap moved";
    derived_store_budget.params = {OperatorParam{"bytes", true,
                                                 "the cap in bytes, a positive whole number; 0 and negative are refused"
                                                 " by name",
                                                 "", ParamType::Integer, false}};
    derived_store_budget.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_ledger_data(data, derived_store(), true);
        write_the_ledger_data(data, derived_store(), false);
    };
    add_operator(derived_store_budget);

    Operator world_diagnostics =
        a_ledger_reading("world_diagnostics", OperatorVisibility::Internal, account_of_the_world);
    world_diagnostics.summary =
        "what this layer's world has paid, read now: how many times it was built over the stepper's whole life, how"
        " many times a snapshot put it back, how many frames such a tail replayed, whether the last read was a hit (the"
        " world took no substep), how many substeps that read took, how many steps the world has taken over its whole"
        " life, and how long the last read took in milliseconds. None of it is a cell of any of the three values: it is"
        " the cost's own reading, and it fills and moves nothing";
    world_diagnostics.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_world_data(data, WorldAccount{});
    };
    add_operator(world_diagnostics);

    Operator no_op_operator = a_ledger_reading("no_op", OperatorVisibility::Internal, no_op);
    no_op_operator.summary =
        "reach the door and return: this call reads no cell of the three values, writes none, and answers no_op. It is"
        " what one call costs when the call itself is the only thing the call does";
    no_op_operator.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("no_op").truth(true);
    };
    add_operator(no_op_operator);

    Operator reset_physics = a_ledger_reading("reset_physics", OperatorVisibility::Visible, world_thrown_away);
    reset_physics.summary =
        "discard the world this layer's store holds: every body, every snapshot and the key it was built on go with it,"
        " the next read builds one again, the frame number does not move, the motion is untouched, nothing enters the"
        " undo stack, and the count of builds carries on because it belongs to the stepper. A store that holds no world"
        " has nothing to reseed and is refused by name; written says there was a world to throw away and this call is"
        " where it went";
    reset_physics.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("written").truth(true);
        write_the_world_data(data, WorldAccount{});
    };
    add_operator(reset_physics);
}

}
}
