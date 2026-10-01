// ★★ 票 12（.scratch/gui-wiring）：算子的**进度旁听出口** ★★
//
// 一句话：长算子（现在只有 bake）在它的长循环里把"已经走到哪儿"报出来；**前端**（窗口的导出进度条 /
// 探针的进度序列）装上旁听出口就能收到 —— **不装就什么都收不到**。这就是票面那条纪律在代码里的表达：
// **进度是旁听，不是第二条实现**（ADR-0007：一份烘焙，CLI 与 GUI 同一条算子路径）。
//
// 四条纪律（每一条都是本票验收的一部分）：
//
//   ① **不是产物**：进度事件不进 VMD、不进 manifest、不进 OperatorResult::log。
//      于是"开了进度之后产物逐字节相同（与不开时、与 CLI 那条命令）"是**构造上**的：
//      没有任何东西被写进产物，也没有任何新的日志行 —— CLI 那条路（不装出口）连一个字节都不变。
//   ② **每个线程一份**（thread_local，**本仓唯一的 thread_local**，理由写在这里）：
//      出口装在**跑算子的那个线程**上，别的线程装着的是别的东西 —— 于是工作线程装出口这件事
//      **不会**碰到 UI 线程的状态，也**不需要**跨线程共享一个"全局出口"（那才是要上锁的形状）。
//      谁装的、在哪个线程装的，写在 AppSession::do_export_baked_vmd 那一段（工作线程里装、装完清）。
//   ③ **出口抛异常不许打断算子**：report_* 自己兜住（出口是**旁听者**；旁听者坏了不该毁掉烘焙）。
//      前端那一侧的异常（进度回调）在**它自己的线程**上被兜住并**点名** —— 见 AppSession 的
//      drain 那一处（"进度回调抛异常不许把窗口卡住"是票面的验收项）。
//   ④ **默认什么都不做**：没人装出口时 operator_progress_listened() == false，report_* 是一句
//      "线程局部变量为空"的判断（7192 帧的代价可以忽略）；算子的行为、日志、产物、退出码一个字都不变。
//
// 事件只有两种（**没有"百分比"这种东西** —— 百分比是前端算出来的，算子只报它真的知道的两个数）：
//   * Frames —— 已烘焙帧 done / 总帧数 total（1 <= done <= total，每帧一条）；
//   * Stage  —— 进入了一个**有名字**的阶段（例如自洽核对的第 i/8 轮）：done/total 那一对在这里
//               没有意义（那一趟的帧早就数完了），所以它是**另一种**事件，不许混进帧序列
//               （混进去会让"帧序列单调、每帧 +1"这条判据失去意义）。
#pragma once

#include <functional>
#include <string>
#include <utility>

namespace mmdm {

// 一条进度事件。
struct OperatorProgress {
    enum class Kind { Frames, Stage };
    Kind kind = Kind::Frames;
    long long done = 0;       // Frames：已烘焙帧数（1 起）
    long long total = 0;      // Frames：这一趟要烘焙的总帧数（> 0）
    std::string stage;        // Stage：阶段名（ASCII，稳定；例如 "self-consistency"）
    long long step = 0;       // Stage：第几步（1 起；0 = 算子自己也不知道）
    long long steps = 0;      // Stage：一共几步（0 = 不知道 —— 例如自洽核对提前收敛）
};

using OperatorProgressSink = std::function<void(const OperatorProgress &)>;

// 本线程的出口（没有人装 ⇒ 空）。
inline OperatorProgressSink &operator_progress_sink() {
    thread_local OperatorProgressSink sink;
    return sink;
}

// 装 / 清（**清的那一处与装的那一处成对**：工作线程跑完就清，别留下一个指向已经死掉的对象的出口）。
inline void set_operator_progress_sink(OperatorProgressSink sink) { operator_progress_sink() = std::move(sink); }
inline void clear_operator_progress_sink() { operator_progress_sink() = nullptr; }
inline bool operator_progress_listened() { return static_cast<bool>(operator_progress_sink()); }

// 旁听的**唯一**入口（算子只调这两个）。出口抛异常 ⇒ 兜住并忽略（纪律③：旁听者坏了不该毁掉烘焙）。
inline void report_operator_progress(long long done, long long total) {
    const OperatorProgressSink &sink = operator_progress_sink();
    if (!sink) return;
    OperatorProgress event;
    event.kind = OperatorProgress::Kind::Frames;
    event.done = done;
    event.total = total;
    try {
        sink(event);
    } catch (...) {
        // 出口自己坏了：算子的这一趟继续跑（纪律③）。谁坏了由前端自己点名（AppSession 的 drain）。
    }
}

inline void report_operator_stage(const std::string &stage, long long step = 0, long long steps = 0) {
    const OperatorProgressSink &sink = operator_progress_sink();
    if (!sink) return;
    OperatorProgress event;
    event.kind = OperatorProgress::Kind::Stage;
    event.stage = stage;
    event.step = step;
    event.steps = steps;
    try {
        sink(event);
    } catch (...) {
    }
}

}  // namespace mmdm
