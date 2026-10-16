// **进度是旁听，不是第二条实现**（一份烘焙，CLI 与 GUI 同一条算子路径）。
//   ① **不是产物**：进度事件不进 VMD、不进 manifest、不进 OperatorResult::log。
//      于是"开了进度之后产物逐字节相同（与不开时、与 CLI 那条命令）"是**构造上**的：
//      没有任何东西被写进产物，也没有任何新的日志行 —— CLI 那条路（不装出口）连一个字节都不变。
//   ② **每个线程一份**（thread_local，**本仓唯一的 thread_local**，理由写在这里）：
//      出口装在**跑算子的那个线程**上，别的线程装着的是别的东西 —— 于是工作线程装出口这件事
//      **不会**碰到 UI 线程的状态，也**不需要**跨线程共享一个"全局出口"（那才是要上锁的形状）。
//   ③ **出口抛异常不许打断算子**：report_* 自己兜住（出口是**旁听者**；旁听者坏了不该毁掉烘焙）。
//   ④ **默认什么都不做**：没人装出口时 operator_progress_listened() == false，report_* 是一句
//      "线程局部变量为空"的判断（7192 帧的代价可以忽略）；算子的行为、日志、产物、退出码一个字都不变。
//   ⑤ **判据那条自报出口**（load 族票 13，见 operators/export_report.h）：$MMDM_EXPORT_PROGRESS=stdout
//      时每一条事件**也**逐行写到 stdout。它因此排在"装没装出口"这个判断**之前** —— CLI 那条路从不装出
//      口（也就从不报进度），而判据要判的正是产品**自己**那一侧的进度件数；不设那个变量时那一句是空判断，
//      产品逐字不变（只多一次结构体构造，7192 帧的代价可以忽略）。
// 事件只有两种（**没有"百分比"这种东西** —— 百分比是前端算出来的，算子只报它真的知道的两个数）：
//   * Frames —— 已烘焙帧 done / 总帧数 total（1 <= done <= total，每帧一条）；
//               没有意义（那一趟的帧早就数完了），所以它是**另一种**事件，不许混进帧序列
#pragma once

#include "operators/export_report.h"

#include <functional>
#include <string>
#include <utility>

namespace mmdm {

struct OperatorProgress {
    enum class Kind { Frames, Stage };
    Kind kind = Kind::Frames;
    long long done = 0;       // Frames：已烘焙帧数（1 起）
    long long total = 0;      // Frames：这一趟要烘焙的总帧数（> 0）
    std::string stage;        // Stage：阶段名（ASCII，稳定；例如 "finalize"）
    long long step = 0;       // Stage：第几步（1 起；0 = 算子自己也不知道）
    long long steps = 0;      // Stage：一共几步（1 起；0 = 不知道 —— 算子没报分母时这一格才是 0）
};

using OperatorProgressSink = std::function<void(const OperatorProgress &)>;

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
    report_export_frame_event(done, total);   // 判据那条自报出口（缺省不存在：不设它时是空判断）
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
    report_export_stage_event(stage, step, steps);   // 同上：判据那条自报出口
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
