module;

#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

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
