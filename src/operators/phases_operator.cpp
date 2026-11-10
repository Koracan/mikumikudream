#include "core/log_line.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/phase_ledger.h"

#include <string>

namespace mmdm {
namespace session {

Operator make_phases_operator() {
    Operator op{kPhasesOperatorName, {AnswerShape::Text, OperatorVisibility::Internal, kWritesNothing}};
    op.summary = "how long each phase of this session's work has taken so far, read off the one ledger every host"
                 " keeps: a call count and a total in milliseconds per phase";
    op.set_the_implementation([](const Params &, const ReadingContext &) -> OperatorResult {
        OperatorResult result;
        result.data_json = session::phase_totals_json();
        const session::PhaseTotals totals = session::phase_totals();
        long long calls = 0;
        for (int i = 0; i < session::kPhaseCount; i++)
            calls += totals.phase[i].calls;
        result.log.push_back(log_line(LogLevel::Ok, std::string(kPhasesOperatorName) + ": " +
                                                        std::to_string(session::kPhaseCount) + " phase(s), " +
                                                        std::to_string(calls) +
                                                        " call(s) so far, each with a call count and a total in"
                                                        " milliseconds; this is a reading: not one accounting line was"
                                                        " written"));
        return result;
    });
    return op;
}

} // namespace session
}
