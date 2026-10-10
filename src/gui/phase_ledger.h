#pragma once

#include <chrono>
#include <string>

namespace mmdm {
namespace gui {

//   一条会话命令花在哪几相上：七个相位的**累计**读数。
//
//   为什么是累计、而不是逐请求存一份：一条命令的读数由**两次读的差**给出（读一次、跑一条命令、
//   再读一次），所以累加器根本不需要知道"哪一次请求算哪一条"，也就没有第二份按请求分的现场。
//
//   为什么名字要稳：判据按名字取值、不按位置，所以这七个字符串就是读数的名字。
enum class Phase {
    EditDigest,           // 整份编辑数据摘要（源字节 / 顶点 / 动作键都在它里面被走过）
    MotionEncode,         // 写回缝的整份动作编码 + 它的 sha256（同一笔账的两半）
    ViewportAssembly,     // 全顶点装配与它的指纹（含装配顺手触发的那一次重放）
    EvaluationReplay,     // 求值器重放（连续跑到目标帧）与重放之后那一次帧指纹
    StateAndLog,          // 会话状态快照与命令日志那一行的组装
    OutlineAndLiveRange,  // 大纲整树重建与活范围重算
    // 实时预览那一条**常驻推进**的一拍：在世界已经站在的那一帧上再走一帧的物理量，并把这一帧的
    // 结果重新算出来（画的人读的是它）。它**不是**重放：不推播放头、不重建世界、也不换世界帧号 ——
    // 所以它有自己的名字，读的人一眼看得出"慢在哪"不是"又重放了一遍"。
    RealTimeWorldAdvance,
    Count,
};

constexpr int kPhaseCount = static_cast<int>(Phase::Count);

const char* phase_name(Phase phase);

//   一个相位的**两条**读数：跑过几次、一共多少毫秒。
//   两者都要：计数回答"同一份东西算了几遍"，毫秒回答"时间去哪了"，任何一个单独都答不全。
struct PhaseReading {
    long long calls = 0;
    double ms = 0.0;
};

struct PhaseTotals {
    PhaseReading phase[kPhaseCount];
};

//   读一次（值拷贝）/ 清零 / JSON 形态。清零只在会话被换上来或清掉时发生：这份账属于那个会话，
//   跨会话的累计会把上一个会话的账读成这一个会话的。
PhaseTotals phase_totals();
void phase_totals_reset();
std::string phase_totals_json();

//   计时点的**唯一**帮手（RAII）：构造时记下时刻、析构时把这一段的毫秒数与一次调用记进那一相。
//   每个计时点都只是声明一个局部对象，所以"漏了某一处"不会变成第二份计时实现。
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

}  // namespace gui
}  // namespace mmdm
