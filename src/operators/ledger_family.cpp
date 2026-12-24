module;
#include "core/physics_report.h"
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

//   The store's own account: the cells it holds, what each of them costs now, what a cap has dropped of it, the cap
//   itself, the total, the four counts a byte figure cannot say, and the controller half of the IK read on the frame in
//   hand. A call that moved the cap says so as written.
void write_ledger_data(OperatorData &data, const DerivedStore &store) {
    const DerivedStore::Account account = store.account();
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
}

void declare_ledger_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_ledger_data(data, derived_store());
}

//   The same account, and that this call is where the cap went.
void write_moved_ledger_data(OperatorData &data, const DerivedStore &store) {
    write_ledger_data(data, store);
    data.key("written").truth(true);
}

void declare_moved_ledger_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_moved_ledger_data(data, derived_store());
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

void declare_world_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_world_data(data, WorldAccount{});
}

void write_world_diagnostics_data(OperatorData data, const WorldAccount &account, const ExportWorldIdentity &identity) {
    write_world_data(data, account);
    data.key("frame").integer(identity.answered ? static_cast<long long>(identity.frame) : -1);
    data.key("state_identity").text(identity.has_state ? identity.state.hex() : std::string());
    data.key("prefix_identity").text(identity.answered ? identity.prefix.hex() : std::string());
}

void declare_world_diagnostics_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_world_diagnostics_data(data, WorldAccount{}, ExportWorldIdentity{});
}

void write_no_op_data(OperatorData data) { data.key("no_op").truth(true); }

void declare_no_op_data(io::DataSink &sink) { write_no_op_data(OperatorData(sink)); }

//   The world's account, read now. No cell of it is one of the three values: the world belongs to this layer, and this
//   answer is the cost's own reading - it fills nothing, drops nothing and moves no frame.
Verdict account_of_world(const op::_world_diagnostics &, OperatorData data, const EditData &, const session::View &view,
                         const session::EditStack &) {
    write_world_diagnostics_data(data, world_account_for_view(view), export_world_identity());
    Verdict answer;
    return answer;
}

//   The world the store holds, thrown away: every body, every snapshot and the key it was built on. The next read
//   builds one again. It is not an edit and it moves no frame, and the count of builds carries on because that number
//   belongs to the stepper, which is the machine and not the world it built. Only the real-time preview has a world
//   that carries its own history: the export preview replays it from the start frame on every read, so there is
//   nothing to reseed there and the call is refused by name.
Verdict world_thrown_away(const op::reset_physics &, const EditData &, const session::View &view,
                          const session::EditStack &) {
    Verdict answer;
    const OperatorId op = operators::op::reset_physics::operator_id;
    if (view.preview() != session::kPreviewRealTime) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: this session is in the '")
                          .literal(view.preview())
                          .literal("' preview and only the '")
                          .literal(session::kPreviewRealTime)
                          .literal("' preview has a world that carries its own history - in the '")
                          .literal(view.preview())
                          .literal("' preview every read that needs the world replays it from the start frame, so there"
                                   " is nothing to reseed (switch with ")
                          .literal(name_of(OperatorId::set_preview))
                          .literal("('")
                          .literal(session::kPreviewRealTime)
                          .literal("') first); nothing was done"));
        return answer;
    }
    if (!reset_world()) {
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
                          .literal(": refusing: this store holds no physics world (the edit data's physics"
                                   " cell is off, or no frame has been moved yet), so there is nothing to reseed;"
                                   " nothing was done"));
        return answer;
    }
    return answer;
}

//   The store's own account, read now. Nothing here is one of the three values: the store belongs to this layer, so the
//   answer is the account of a cache and not a cell of the session, and reading it fills and drops nothing.
Verdict account_of_store(const op::_derived_store &, OperatorData data, const EditData &, const session::View &,
                         const session::EditStack &) {
    write_ledger_data(data, derived_store());
    Verdict answer;
    return answer;
}

//   The cap the store settles to, moved by this call. The cell belongs to the store, and the store is reached through
//   its own door and not through a parameter: this call writes that cell and nothing else, which is what the
//   four-parameter form says. The settle itself is the door's, once per scope, so the account this answer carries is
//   the one that stands at the moment of the call.
Verdict cap_of_store(const op::_derived_store_budget &params, OperatorData data, const EditData &,
                     const session::View &, const session::EditStack &) {
    DerivedStore &store = derived_store();
    const long long bytes = *params.bytes;
    if (bytes <= 0) {
        Verdict answer;
        answer.refuse(TextBuilder()
                          .literal(name_of(params.operator_id))
                          .literal(": refusing: a cap of '")
                          .integer(bytes)
                          .literal("' bytes is not one - the store settles to a positive whole number of bytes, and a"
                                   " store with no cap is not this store; nothing was done"));
        return answer;
    }
    store.budget_bytes = bytes;
    write_moved_ledger_data(data, store);
    Verdict answer;
    return answer;
}

//   The cheapest call that still goes through the door: it reads none of the three values, writes none of them, and
//   answers that it did nothing.
Verdict no_op(const op::_no_op &, OperatorData data, const EditData &, const session::View &,
              const session::EditStack &) {
    write_no_op_data(data);
    Verdict answer;
    return answer;
}

//   The one call that only throws: nothing else in this repo throws on its own, so without it the road a layer takes
//   when a call throws cannot be judged from outside. It reads and writes nothing, so no value is at stake in it.
Verdict fail_on_purpose(const op::_fail_on_purpose &, const EditData &, const session::View &,
                        const session::EditStack &) {
    throw std::runtime_error("this operator throws on purpose, so a layer can be judged on a call that threw");
}

}

MMDM_BIND(_no_op, no_op, nullptr, declare_no_op_data,
          "do nothing and answer no_op; it reads no cell of the session's three values and writes none")

MMDM_BIND(_derived_store, account_of_store, nullptr, declare_ledger_data,
          "what the derived store holds: its cells, the bytes each stands for, the cap it settles to, how "
          "many cells the cap has dropped, and how many times an asset's surface was built. Parsed assets "
          "are not counted here")

MMDM_BIND(_derived_store_budget, cap_of_store, nullptr, declare_moved_ledger_data,
          "set the byte cap of the derived store; cells over the cap are dropped. It writes none of the session's "
          "three values; written says the cap moved")

MMDM_BIND(_world_diagnostics, account_of_world, nullptr, declare_world_diagnostics_data,
          "the world's cost counters, read now: builds, snapshots put back, frames replayed, the last read's hit "
          "and substep count, total steps, last read milliseconds, and the pre-roll run's seed lengths, bodies, "
          "steps and residuals. It changes nothing")

MMDM_BIND(_fail_on_purpose, fail_on_purpose, nullptr, declare_nothing,
          "throw an exception instead of answering; it takes no parameter and changes nothing")

MMDM_BIND(reset_physics, world_thrown_away, nullptr, declare_nothing,
          "discard the current physics world so the next read starts from a fresh one; the frame does not move "
          "and the motion is untouched. A world that has nothing to reset is refused by name")

}
}
