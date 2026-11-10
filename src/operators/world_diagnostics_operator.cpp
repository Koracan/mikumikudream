#include "core/physics_stepper.h"
#include "core/log_line.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace session {

namespace {

constexpr const char *kWorldDiagnosticsOperatorName = "world_diagnostics";

}

//   诊断读数：这一次调用把钱付在哪。它是世界自己的账，不是答案的一部分 —— 没有键、没有位置，也没有"算了没有"。
Operator make_world_diagnostics_operator() {
    Operator op{kWorldDiagnosticsOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesNothing}};
    op.summary = "what this session's world has paid for, read now: how many times the world was built at all, how"
                 " many times a snapshot put it back, how many frames a snapshot's tail replayed, whether the last"
                 " read was a hit (the world took no substep), how many substeps the last read took, how many steps"
                 " the world has taken over its whole life, and how long the last read took in milliseconds. It is"
                 " not part of any answer: no key, no position; it is the cost's own reading";
    op.set_the_implementation([](const Params &, const ReadingContext &ticket) -> OperatorResult {
        const AppSession &session = static_cast<const AppSession &>(ticket.session);
        const WorldLedger &ledger = session.timeline_session().world_ledger();
        const PhysicsWorldReadings world = session.timeline_session().world_readings();
        std::string text = std::string("{") + "\"rebuilds\":" + json::integer(world.world_builds) +
                           ",\"snapshot_restores\":" + json::integer(ledger.snapshot_restores) +
                           ",\"replayed_frames\":" + json::integer(ledger.replayed_frames) +
                           ",\"hit\":" + std::string(ledger.hit ? "true" : "false") +
                           ",\"substeps\":" + json::integer(ledger.substeps) +
                           ",\"stepper_steps\":" + json::integer(world.steps) +
                           ",\"elapsed_ms\":" + json::number(ledger.elapsed_ms) + "}";
        OperatorResult result;
        result.ok = true;
        result.data_json = text;
        result.log.push_back(
            log_line(LogLevel::Ok, std::string(kWorldDiagnosticsOperatorName) + ": " +
                                       std::to_string(world.world_builds) + " world build(s), " +
                                       std::to_string(ledger.snapshot_restores) + " snapshot restore(s), " +
                                       std::to_string(ledger.replayed_frames) + " replayed frame(s), " +
                                       (ledger.hit ? "the last read was a hit" : "the last read was not a hit") + " (" +
                                       std::to_string(ledger.substeps) + " substep(s), " + std::to_string(world.steps) +
                                       " step(s) over this world's whole life, " + json::number(ledger.elapsed_ms) +
                                       " ms); this is a diagnostics reading: not one accounting line was written"));
        return result;
    });
    return op;
}

}
}
