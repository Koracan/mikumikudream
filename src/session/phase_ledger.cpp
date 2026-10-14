#include "session/phase_ledger.h"

#include "io/json_writer.h"   // 读数的 JSON 形态（那一份拼 JSON 的实现）

namespace mmdm {
namespace gui {
namespace {

//   累加器**只**活在这里：外面拿不到这个结构，只能经下面那三处读 / 清 / 出 JSON。
struct Accumulator {
    PhaseReading phase[kPhaseCount];
};

//   会话跑在窗口线程上，取这份读数的请求也由窗口线程答，所以这一段**没有锁**：它在结构上只被
//   一条线程碰得到（计时点全在窗口线程的调用里）。加锁会把"读数"变成"同步"，而这里没有第二方。
Accumulator &accumulator() {
    static Accumulator one;
    return one;
}

const char *const kPhaseNames[kPhaseCount] = {
    "edit_digest", "motion_encode", "viewport_assembly",
    "evaluation_replay", "state_and_log", "outline_and_live_range",
    "real_time_world_advance",
    "viewport_beat_present",
};

int index_of(Phase phase) { return static_cast<int>(phase); }

}  // namespace

const char *phase_name(Phase phase) {
    const int index = index_of(phase);
    return (index >= 0 && index < kPhaseCount) ? kPhaseNames[index] : "";
}

PhaseTotals phase_totals() {
    const Accumulator &one = accumulator();
    PhaseTotals totals;
    for (int i = 0; i < kPhaseCount; i++) totals.phase[i] = one.phase[i];
    return totals;
}

void phase_totals_reset() {
    Accumulator &one = accumulator();
    for (int i = 0; i < kPhaseCount; i++) one.phase[i] = PhaseReading{};
}

std::string phase_totals_json() {
    const Accumulator &one = accumulator();
    std::string out = "{";
    for (int i = 0; i < kPhaseCount; i++) {
        if (i != 0) out += ",";
        out += json::quote(kPhaseNames[i]) + ":{" + json::quote("calls") + ":" +
               json::integer(one.phase[i].calls) + "," + json::quote("ms") + ":" +
               json::number(one.phase[i].ms) + "}";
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

}  // namespace gui
}  // namespace mmdm
