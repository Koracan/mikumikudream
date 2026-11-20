#include "session/phase_ledger.h"

#include "io/json_writer.h"

namespace mmdm {
namespace values {
namespace {

//   一格最近的读数：环形，满了就盖掉最老的那一条。
struct Recent {
    float us[kPhaseSamples] = {};
    int at = 0;
    int count = 0;
};

struct Accumulator {
    PhaseReading phase[kPhaseCount];
    Recent recent[kPhaseCount];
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
    "viewport_beat_upload",
    "viewport_beat_draw",
};

int index_of(Phase phase) { return static_cast<int>(phase); }

bool index_stands(Phase phase) {
    const int index = index_of(phase);
    return index >= 0 && index < kPhaseCount;
}

void note_into(Accumulator &one, Phase phase, double us) {
    const int index = index_of(phase);
    one.phase[index].calls += 1;
    one.phase[index].ms += us / 1000.0;
    Recent &ring = one.recent[index];
    ring.us[ring.at] = static_cast<float>(us);
    ring.at = (ring.at + 1) % kPhaseSamples;
    if (ring.count < kPhaseSamples)
        ring.count += 1;
}

}

const char *phase_name(Phase phase) { return index_stands(phase) ? kPhaseNames[index_of(phase)] : ""; }

PhaseTotals phase_totals() {
    const Accumulator &one = accumulator();
    PhaseTotals totals;
    for (int i = 0; i < kPhaseCount; i++)
        totals.phase[i] = one.phase[i];
    return totals;
}

void phase_totals_reset() {
    Accumulator &one = accumulator();
    for (int i = 0; i < kPhaseCount; i++) {
        one.phase[i] = PhaseReading{};
        one.recent[i] = Recent{};
    }
}

int phase_sample_count(Phase phase) { return index_stands(phase) ? accumulator().recent[index_of(phase)].count : 0; }

std::string phase_totals_json(int samples_wanted) {
    const Accumulator &one = accumulator();
    //   一个读数只答它手里真有的那几条：要得再多也不补零，缺的那几条不是耗时为零的那几拍。
    const int wanted = samples_wanted < kPhaseSamples ? samples_wanted : kPhaseSamples;
    std::string out = "{";
    for (int i = 0; i < kPhaseCount; i++) {
        if (i != 0)
            out += ",";
        out += json::quote(kPhaseNames[i]) + ":{" + json::quote("calls") + ":" + json::integer(one.phase[i].calls) +
               "," + json::quote("ms") + ":" + json::number(one.phase[i].ms);
        if (wanted > 0) {
            const Recent &ring = one.recent[i];
            const int held = wanted < ring.count ? wanted : ring.count;
            out += "," + json::quote("samples_us") + ":[";
            for (int at = 0; at < held; at++) {
                const int slot = (ring.at - held + at + kPhaseSamples) % kPhaseSamples;
                if (at != 0)
                    out += ",";
                out += json::number(ring.us[slot]);
            }
            out += "]";
        }
        out += "}";
    }
    out += "}";
    return out;
}

std::vector<double> phase_recent_us(Phase phase, int wanted) {
    std::vector<double> out;
    if (!index_stands(phase) || wanted <= 0)
        return out;
    const Recent &ring = accumulator().recent[index_of(phase)];
    const int bound = wanted < kPhaseSamples ? wanted : kPhaseSamples;
    const int held = bound < ring.count ? bound : ring.count;
    out.reserve(static_cast<std::size_t>(held));
    for (int at = 0; at < held; at++)
        out.push_back(ring.us[(ring.at - held + at + kPhaseSamples) % kPhaseSamples]);
    return out;
}

void phase_note_us(Phase phase, double us) {
    if (!index_stands(phase))
        return;
    note_into(accumulator(), phase, us);
}

PhaseTimer::PhaseTimer(Phase phase) : phase_(phase), began_(std::chrono::steady_clock::now()) {}

PhaseTimer::~PhaseTimer() {
    const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - began_).count();
    if (!index_stands(phase_))
        return;
    note_into(accumulator(), phase_, us);
}

} // namespace values
}
