#pragma once

#include <chrono>
#include <string>

namespace mmdm {
namespace gui {

enum class Phase {
    EditDigest,
    MotionEncode,
    ViewportAssembly,
    EvaluationReplay,
    StateAndLog,
    OutlineAndLiveRange,
    RealTimeWorldAdvance,
    ViewportBeatHandOver,
    ViewportBeatUploadAndDraw,
    Count,
};

constexpr int kPhaseCount = static_cast<int>(Phase::Count);

const char *phase_name(Phase phase);

struct PhaseReading {
    long long calls = 0;
    double ms = 0.0;
};

struct PhaseTotals {
    PhaseReading phase[kPhaseCount];
};

PhaseTotals phase_totals();
void phase_totals_reset();
std::string phase_totals_json();

class PhaseTimer {
  public:
    explicit PhaseTimer(Phase phase);
    ~PhaseTimer();
    PhaseTimer(const PhaseTimer &) = delete;
    PhaseTimer &operator=(const PhaseTimer &) = delete;

  private:
    Phase phase_;
    std::chrono::steady_clock::time_point began_;
};

}
}
