#pragma once

#include <chrono>
#include <string>

namespace mmdm {

namespace values {

enum class Phase {
    EditDigest,
    MotionEncode,
    ViewportAssembly,
    EvaluationReplay,
    State,
    //  拼一份行模型：结构视图与时间视图读的是同一份，一次版本只在这里付一次钱。
    RowModel,
    OutlineAndLiveRange,
    RealTimeWorldAdvance,
    //   A beat that found the picture it would assemble already in hand: it assembled nothing and handed
    //   nothing over, so for this cell only the count says anything.
    ViewportBeatSkipped,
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
