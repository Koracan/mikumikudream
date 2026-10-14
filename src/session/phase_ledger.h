#pragma once

#include <chrono>
#include <string>

namespace mmdm {
namespace gui {

//   一次会话上的动作花在哪几相上：八个相位的**累计**读数。
//
//   为什么是累计、而不是逐请求存一份：一条命令的读数由**两次读的差**给出（读一次、跑一条命令、
//   再读一次），所以累加器根本不需要知道"哪一次请求算哪一条"，也就没有第二份按请求分的现场。
//
//   为什么名字要稳：判据按名字取值、不按位置，所以这八个字符串就是读数的名字。
enum class Phase {
    //   整份编辑数据摘要（源字节 / 顶点 / 动作键都在它里面被走过）：只在**这一条请求点名要它**时算
    //   一次 —— 没点名时这一格一次都不增长，它不是一个顺手付的尾巴。
    EditDigest,
    //   写回缝那一份产物的整份动作编码 + 它的 sha256（同一笔账的两半，一次点名算一次）。这条路上
    //   没有第二份编码器：用的就是写回那一刻用的那一个。
    MotionEncode,
    //   全顶点装配与它交出来的那一批的**身份**（帧号 / 起始帧 / 预览态 / 序号 / 几格条数）：装配
    //   只拼这几格数，一个字节都不喂给 sha256。装配顺手在会话没站在那一帧上时触发的那一次重放
    //   另记在重放那一相里（两笔账各自成立）。
    ViewportAssembly,
    //   求值器重放（连续跑到目标帧）与重放真的发生之后那一帧的摘要：那一枚只在**这一条请求真的
    //   重放了**的时候才有，没有重放时那几格是**缺席**（不是上一帧的旧值）。
    EvaluationReplay,
    StateAndLog,          // 会话状态快照与命令日志那一行的组装
    OutlineAndLiveRange,  // 大纲整树重建与活范围重算
    // 实时预览那一条**常驻推进**的一拍：在世界已经站在的那一帧上再走一帧的物理量，并把这一帧的
    // 结果重新算出来（画的人读的是它）。它**不是**重放：不推播放头、不重建世界、也不换世界帧号 ——
    // 所以它有自己的名字，读的人一眼看得出"慢在哪"不是"又重放了一遍"。
    RealTimeWorldAdvance,
    //   常驻那一拍里"交给窗口 + 画出去"那一半：装配好的这一批交给视口控件（它收下并标脏），以及
    //   紧接着那个事件循环回合里**真的画出去**（建 GPU 缓冲 / 上传 / 画）。两段都记在这一格里，各记一次
    //   调用（一拍两次），毫秒是两段之和 —— 画出去那一段**不在**上面那一拍的调用里（交下去只是排队重画），
    //   所以它按它真的发生的位置计时，不拿一次空的 update() 冒充。
    ViewportBeatPresent,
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
