#include "operators/ledger_family.h"

#include "eval/ik_apply.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/world.h"

#include <stdexcept>
#include <string>

namespace mmdm {
namespace operators {

namespace {

//   Which edition of this reading a reader is looking at: the cells it names and what each of them holds. A number that
//   never moves would leave two runs of the program comparing two different accounts as if they were one.
constexpr long long kTheLedgerVersion = 20;

//   The store's own account: the cells it holds, what each of them costs now, what a cap has dropped of it, the cap
//   itself, the total, the four counts a byte figure cannot say, and the controller half of the IK read on the frame in
//   hand. A call that moved the cap says so as written.
void write_ledger_data(OperatorData &data, const DerivedStore &store, bool written) {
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
    data.key("crossings_geometry_builds").integer(store.builds_of_crossings_geometry());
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

//   The pre-roll the world in hand ran: whether there was one to ask, the two lengths it was seeded with, the dynamic
//   bodies it moved, the steps it took and the three residuals it settled to. It is a reading of this run, not a
//   judgement: nothing here says whether a residual is too large.
void write_preroll_data(OperatorData &data, const WorldAccount &account) {
    const PhysicsSettlingReport &preroll = account.preroll;
    data.key("recorded").truth(account.has_preroll);
    data.key("blend_steps").integer(preroll.blend_steps);
    data.key("hold_steps").integer(preroll.hold_steps);
    data.key("dynamic_bodies").integer(preroll.dynamic_bodies);
    data.key("steps").integer(preroll.steps);
    data.key("max_linear_velocity").number(static_cast<double>(preroll.max_linear_velocity));
    data.key("max_angular_velocity").number(static_cast<double>(preroll.max_angular_velocity));
    data.key("max_step_displacement").number(static_cast<double>(preroll.max_step_displacement));
}

//   The world's own account: the cells of one world, each its own number.
void write_world_data(OperatorData &data, const WorldAccount &account) {
    data.key("world_builds").integer(account.world_builds);
    data.key("snapshot_restores").integer(account.snapshot_restores);
    data.key("replayed_frames").integer(account.replayed_frames);
    data.key("hit").truth(account.hit);
    data.key("substeps").integer(account.substeps);
    data.key("steps").integer(account.steps);
    data.key("moves").integer(account.moves);
    data.key("elapsed_ms").number(account.elapsed_ms);
    data.key("preroll").begin_object();
    write_preroll_data(data, account);
    data.end_object();
}

//   The world's account, read now. No cell of it is one of the three values: the world belongs to this layer, and this
//   answer is the cost's own reading - it fills nothing, drops nothing and moves no frame.
Answer account_of_world(const Params &, OperatorData data, const EditData &, const session::View &,
                        const session::EditStack &) {
    write_world_data(data, world_account());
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
        answer.refuse(TextBuilder()
                          .literal("reset_physics: refusing: this session is in the '")
                          .literal(view.preview())
                          .literal("' preview and only the '")
                          .literal(session::kPreviewRealTime)
                          .literal("' preview has a world that carries its own history - in the '")
                          .literal(view.preview())
                          .literal("' preview every read that needs the world replays it from the start frame, so there"
                                   " is nothing to reseed (switch with set_preview('")
                          .literal(session::kPreviewRealTime)
                          .literal("') first); nothing was done"));
        return answer;
    }
    if (!reset_world()) {
        answer.refuse(
            TextBuilder().literal("reset_physics: refusing: this store holds no physics world (the document's physics"
                                  " cell is off, or no frame has been moved yet), so there is nothing to reseed;"
                                  " nothing was done"));
        return answer;
    }
    data.key("written").truth(true);
    write_world_data(data, world_account());
    return answer;
}

//   The store's own account, read now. Nothing here is one of the three values: the store belongs to this layer, so the
//   answer is the account of a cache and not a cell of the session, and reading it fills and drops nothing.
Answer account_of_store(const Params &, OperatorData data, const EditData &, const session::View &,
                        const session::EditStack &) {
    write_ledger_data(data, derived_store(), false);
    Answer answer;
    return answer;
}

//   The cap the store settles to, moved by this call. The cell belongs to the store, and the store is reached through
//   its own door and not through a parameter: this call writes that cell and nothing else, which is what the
//   four-parameter form says. The settle itself is the door's, once per scope, so the account this answer carries is
//   the one that stands at the moment of the call.
Answer cap_of_store(const Params &params, OperatorData data, const EditData &, const session::View &,
                    const session::EditStack &) {
    DerivedStore &store = derived_store();
    const long long bytes = param_integer(params, "bytes");
    if (bytes <= 0) {
        Answer answer;
        answer.refuse(TextBuilder()
                          .literal("derived_store_budget: refusing: a cap of '")
                          .integer(bytes)
                          .literal("' bytes is not one - the store settles to a positive whole number of bytes, and a"
                                   " store with no cap is not this store; nothing was done"));
        return answer;
    }
    store.budget_bytes = bytes;
    write_ledger_data(data, store, true);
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

//   The one call that only throws: nothing else in this repo throws on its own, so without it the road a layer takes
//   when a call throws cannot be judged from outside. It reads and writes nothing, so no value is at stake in it.
Answer fail_on_purpose(const Params &, const EditData &, const session::View &, const session::EditStack &) {
    throw std::runtime_error("this operator throws on purpose, so a layer can be judged on a call that threw");
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The cap and the world's reset move a cell of the store and still take four parameters, because the cell
//   they move is the store's and not the layer's state.
static_assert(writes_of_implementation<decltype(&account_of_store)>.empty());
static_assert(writes_of_implementation<decltype(&cap_of_store)>.empty());
static_assert(writes_of_implementation<decltype(&account_of_world)>.empty());
static_assert(writes_of_implementation<decltype(&world_thrown_away)>.empty());
static_assert(!touches_state_of_implementation<decltype(&account_of_store)>);
static_assert(!touches_state_of_implementation<decltype(&cap_of_store)>);
static_assert(!touches_state_of_implementation<decltype(&account_of_world)>);
static_assert(!touches_state_of_implementation<decltype(&world_thrown_away)>);
static_assert(writes_of_implementation<decltype(&no_op)>.empty());
static_assert(!touches_state_of_implementation<decltype(&no_op)>);
static_assert(writes_of_implementation<decltype(&fail_on_purpose)>.empty());
static_assert(!touches_state_of_implementation<decltype(&fail_on_purpose)>);

template <class Implementation>
Operator a_ledger_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_ledger_family() {
    Operator derived_store_op = a_ledger_reading("derived_store", OperatorVisibility::Internal, account_of_store);
    derived_store_op.summary =
        "this layer's store, read now: the cells it holds, the bytes each of them stands for, the cap"
        " it settles to, how many cells a cap has dropped so far, and how many times the surface of one"
        " asset was built. The parsed assets are the asset cache's own account and are not in this one."
        " It is a reading: no cell is filled or dropped by it";
    derived_store_op.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_ledger_data(data, derived_store(), false);
    };
    add_operator(derived_store_op);

    Operator derived_store_budget =
        a_ledger_reading("derived_store_budget", OperatorVisibility::Internal, cap_of_store);
    derived_store_budget.summary =
        "set the cap this layer's store settles to: bytes = the cap in bytes (a positive whole number; 0 and negative"
        " are refused by name). A cap over the store drops whole cells the cheapest to rebuild first - the resolved"
        " profile, where the keys of one leaf reach, the frame notebook, then a model's product evidence - and the store"
        " settles when the call's scope closes. It writes none of the three values; written says the cap moved";
    derived_store_budget.params = {OperatorParam{"bytes", true,
                                                 "the cap in bytes, a positive whole number; 0 and negative are refused"
                                                 " by name",
                                                 "", ParamType::Integer, false}};
    derived_store_budget.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_ledger_data(data, derived_store(), true);
        write_ledger_data(data, derived_store(), false);
    };
    add_operator(derived_store_budget);

    Operator world_diagnostics = a_ledger_reading("world_diagnostics", OperatorVisibility::Internal, account_of_world);
    world_diagnostics.summary =
        "what this layer's world has paid, read now: how many times it was built over the stepper's whole life, how"
        " many times a snapshot put it back, how many frames such a tail replayed, whether the last read was a hit (the"
        " world took no substep), how many substeps that read took, how many steps the world has taken over its whole"
        " life, and how long the last read took in milliseconds. Its preroll object is what the pre-roll of the world in"
        " hand ran: whether there was a world to ask, the two lengths it was seeded with, the dynamic bodies it moved,"
        " the steps it took and the three residuals it settled to (reported, never judged). None of it is a cell of any"
        " of the three values: it is the cost's own reading, and it fills and moves nothing";
    world_diagnostics.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_world_data(data, WorldAccount{});
    };
    add_operator(world_diagnostics);

    Operator no_op_operator = a_ledger_reading("no_op", OperatorVisibility::Internal, no_op);
    no_op_operator.summary =
        "reach the door and return: this call reads no cell of the three values, writes none, and answers no_op. It is"
        " what one call costs when the call itself is the only thing the call does";
    no_op_operator.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("no_op").truth(true);
    };
    add_operator(no_op_operator);

    Operator fail_on_purpose_operator =
        a_ledger_reading("fail_on_purpose", OperatorVisibility::Internal, fail_on_purpose);
    fail_on_purpose_operator.summary =
        "throw instead of answering: the one call this table has so that what a layer does with a call that threw can be"
        " judged from outside. It takes no parameter, reads and writes none of the three values, and never answers";
    fail_on_purpose_operator.declares_data = [](io::DataSink &) {};
    add_operator(fail_on_purpose_operator);

    Operator reset_physics = a_ledger_reading("reset_physics", OperatorVisibility::Visible, world_thrown_away);
    reset_physics.summary =
        "discard the world this layer's store holds: every body, every snapshot and the key it was built on go with it,"
        " the next read builds one again, the frame number does not move, the motion is untouched, and the count of"
        " builds carries on because it belongs to the stepper. A store that holds no world"
        " has nothing to reseed and is refused by name; written says there was a world to throw away and this call is"
        " where it went";
    reset_physics.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        data.key("written").truth(true);
        write_world_data(data, WorldAccount{});
    };
    add_operator(reset_physics);
}

}
}
