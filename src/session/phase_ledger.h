#pragma once

#include <chrono>
#include <string>
#include <vector>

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
    //   画进视口控件的那个回合的三段：交接并提交（把这一批交给绘制处、把排队的更新送进设备）、上传（把这
    //   一拍变脏的字节与贴图铺进更新批）、绘制（把这一帧记进调用方的目标）。三段由控件与绘制核心各自
    //   计时，记在这里，于是每一段都有次数、累计与逐拍样本。
    ViewportBeatHandOver,
    ViewportBeatUpload,
    ViewportBeatDraw,
    Count,
};

constexpr int kPhaseCount = static_cast<int>(Phase::Count);

//   每一格留多少个最近的读数：够一轮拍子的中位数与 p95，又仍然只是一条读数。
constexpr int kPhaseSamples = 4096;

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
//   Each phase's cell, plus - when samples_wanted is above zero - the last that many durations of it in
//   microseconds, oldest first. A mean cannot answer a median, so the samples travel with the cell.
std::string phase_totals_json(int samples_wanted = 0);

//   One reading of a phase the caller measured itself, in microseconds: the same count and duration the
//   timer's own destructor records, for a phase whose stretch is measured somewhere else.
void phase_note_us(Phase phase, double us);

//   How many samples of one phase the ledger holds right now.
int phase_sample_count(Phase phase);

//   The last that many durations of one phase in microseconds, oldest first: what a reader that wants a median asks
//   for, and never more than the ledger holds.
std::vector<double> phase_recent_us(Phase phase, int wanted);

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
