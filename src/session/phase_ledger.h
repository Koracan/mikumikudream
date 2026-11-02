#pragma once

#include <chrono>
#include <string>

namespace mmdm {

//  这张表的读数有两个入口（算子那一条与端口那一格），名字只有这一处。
constexpr const char *kPhasesOperatorName = "phases";

namespace session {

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

//   相位之外那几件"算过几次"与相位同一处量：它不在会话身上，所以两个会话共用的这一本是唯一的一处。
long long content_digests_computed();
void note_a_content_digest_was_computed();

//   交下去的一笔可以比它所属的那份账活得更久（交下去的那一批要到下一次画才记进"上传+画"那一格）：
//   重置之后活过头的那一笔不许记进新账，所以它得有个名字说出自己属于哪份账。
long long phase_epoch();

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
