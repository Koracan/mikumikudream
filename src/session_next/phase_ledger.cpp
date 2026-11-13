#include "session_next/phase_ledger.h"

#include "io/json_writer.h"

namespace mmdm {
namespace values {
namespace {

struct Accumulator {
    PhaseReading phase[kPhaseCount];
};

Accumulator &accumulator() {
    static Accumulator one;
    return one;
}

const char *const kPhaseNames[kPhaseCount] = {
    "edit_digest",
    "motion_encode",
    "viewport_assembly",
    "evaluation_replay",
    "state",
    "row_model",
    "outline_and_live_range",
    "real_time_world_advance",
    "viewport_beat_skipped",
    "viewport_beat_hand_over",
    "viewport_beat_upload_and_draw",
};

int index_of(Phase phase) { return static_cast<int>(phase); }

}

const char *phase_name(Phase phase) {
    const int index = index_of(phase);
    return (index >= 0 && index < kPhaseCount) ? kPhaseNames[index] : "";
}

PhaseTotals phase_totals() {
    const Accumulator &one = accumulator();
    PhaseTotals totals;
    for (int i = 0; i < kPhaseCount; i++)
        totals.phase[i] = one.phase[i];
    return totals;
}

void phase_totals_reset() {
    Accumulator &one = accumulator();
    for (int i = 0; i < kPhaseCount; i++)
        one.phase[i] = PhaseReading{};
}

std::string phase_totals_json() {
    const Accumulator &one = accumulator();
    std::string out = "{";
    for (int i = 0; i < kPhaseCount; i++) {
        if (i != 0)
            out += ",";
        out += json::quote(kPhaseNames[i]) + ":{" + json::quote("calls") + ":" + json::integer(one.phase[i].calls) +
               "," + json::quote("ms") + ":" + json::number(one.phase[i].ms) + "}";
    }
    out += "}";
    return out;
}

PhaseTimer::PhaseTimer(Phase phase) : phase_(phase), began_(std::chrono::steady_clock::now()) {}

PhaseTimer::~PhaseTimer() {
    const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - began_).count();
    PhaseReading &reading = accumulator().phase[index_of(phase_)];
    reading.calls += 1;
    reading.ms += ms;
}

} // namespace values
}
