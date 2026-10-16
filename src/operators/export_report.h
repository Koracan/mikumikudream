// 判据那一侧要的「产品自报」出口（验收注入，不是产品行为）：$MMDM_EXPORT_PROGRESS=stdout
//
//   设了它 ⇒ 这一次导出把它**自己**那一侧的事实逐行写到 stdout：
//     * 每一条进度事件一行：[PROGRESS] export event=<n> frame=<done>/<total>（或 stage=<名> step=<s>/<ss>）
//       —— 序号由产品自己编（1 起，一条一分），于是"那些事件我一眼不落地看着"这句话是**可判**的：判据
//       按「产品报一条事件，我就看那条最终路径一眼」说话，缺一条 / 重一条 / 乱一条都当场露出来。
//     * 产物装盘那一刻（那一次 rename）一行：[COMMIT] export event=rename path=<绝对路径> bytes=<n>
//       sha256=<摘要> events=<这一趟报出的进度事件条数> —— 哪条路径、提交是哪个事件、写出来的摘要是什么。
//
//   为什么要有它（load 族票 13）：那条判据要判「产品的最终路径从来没出现过半份文件」，而"我看了多少眼"
//   这件事**不许**由判据自己的睡眠次数决定 —— 机器一忙探针睡得少，那条判据今天就**会**因负载变红。诚实
//   的证人是产品自报的进度事件与提交事件：判据一次读完就能下结论（读的是产品写下的事实，不是它自己掐
//   的秒）。它同时是那条读回**只有一次**的前提：产品说出"哪条路径、提交是哪个事件、摘要是什么"，判据
//   读一次就够，不必靠重试磨机器。
//
//   三条纪律（与 $MMDM_EXPORT_HOLD 同形，spec §Implementation Decisions 8）：
//     ① **只开窗口**：不改任何答案、任何产物字节、任何退出码 —— 写的是 stdout 上的行；
//     ② **缺省不存在**：不设它（或设成别的值）时这一段一步都不走，产品逐字不变（下面每个入口第一句
//        都是那个空判断）；
//     ③ **它有判据**：tests/test_70_atomic_bake_products.py 判「设了它 ⇒ 每条事件一行、序号 1..N 无缺
//        无重、提交那一行点名路径与摘要而那条路径上就是这份摘要；不设它 ⇒ 一行都没有」。
//
//   落点只有两处（不是两套实现）：
//     * 进度事件 —— 算子**唯一**那条上报入口（operators/progress.h 的 report_operator_progress /
//       report_operator_stage）：两台宿主（CLI 那条命令与窗口那一台）经过的是同一个函数；
//     * 提交事件 —— **做那次 rename 的那一处**：算子把自己的产物装进输出目录（src/bake），会话把它装进
//       目标路径（src/session）。两边报的是各自真的装上的那份（路径 / 字节数 / 摘要）。
#pragma once

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>

namespace mmdm {

//: 那条缝的名字与它要的那个值。判据那一侧（tests/test_70_atomic_bake_products.py 的 REPORT_SEAM /
//: REPORT_MODE）写着同一对字面量，两边都注明了出处 —— 判据不读产品源码。
inline const char *export_report_env() { return "MMDM_EXPORT_PROGRESS"; }
inline const char *export_report_value() { return "stdout"; }

inline bool export_report_to_stdout() {
    static const bool on = []() {
        const char *const mode = std::getenv(export_report_env());
        return mode != nullptr && std::string(mode) == std::string(export_report_value());
    }();
    return on;
}

// 本线程（= 本趟导出）已经报出去的进度事件条数：产品的自报序号从 1 起。算子那一条上报入口与"提交那
// 一处"跑在同一个线程上（CLI 是主线程，窗口那一台是那条导出工作线程）⇒ 同一趟导出数得对。
inline long long &export_report_events() {
    thread_local long long count = 0;
    return count;
}

// 这条缝报一次自己（只报一次）：注入要让读的人看得出这一跑是**被注入过的**，不是产品平时的样子。
inline void export_report_announce_once() {
    static const bool announced = []() {
        std::fprintf(stderr,
                     "[WARN] $%s=%s is injected: this export also writes its own progress events and its commit"
                     " (the path / the digest / the one rename) to stdout, one line each. It is a TEST INJECTION,"
                     " not a normal path: it opens a window and changes no answer, no product byte and no exit"
                     " code.\n",
                     export_report_env(), export_report_value());
        std::fflush(stderr);
        return true;
    }();
    (void)announced;
}

inline void export_report_emit(const std::string &line) {
    export_report_announce_once();
    std::fputs(line.c_str(), stdout);
    std::fflush(stdout);   // 判据是**一边跑一边读**这一行的：不缓冲，行到即见
}

inline void report_export_frame_event(long long done, long long total) {
    if (!export_report_to_stdout()) return;
    const long long index = ++export_report_events();
    export_report_emit(std::string("[PROGRESS] export event=") + std::to_string(index) + " frame=" +
                       std::to_string(done) + "/" + std::to_string(total) + "\n");
}

inline void report_export_stage_event(const std::string &stage, long long step, long long steps) {
    if (!export_report_to_stdout()) return;
    const long long index = ++export_report_events();
    export_report_emit(std::string("[PROGRESS] export event=") + std::to_string(index) + " stage=" +
                       (stage.empty() ? std::string("-") : stage) + " step=" + std::to_string(step) + "/" +
                       std::to_string(steps) + "\n");
}

// 提交那一刻：**做那次 rename 的那一处**调它（装盘成功之后）。events 是这一趟报出的进度事件条数
// （谁的报数由谁给：算子的那一条上报入口数在同一个线程上，会话那一侧数的是它自己交出去的那几条）。
inline void report_export_commit(const std::string &path, long long bytes, const std::string &sha256,
                                long long events) {
    if (!export_report_to_stdout()) return;
    std::error_code error;
    const std::filesystem::path absolute = std::filesystem::absolute(std::filesystem::u8path(path), error);
    const std::string reported = error ? path : absolute.u8string();
    export_report_emit(std::string("[COMMIT] export event=rename path=") + reported + " bytes=" +
                       std::to_string(bytes) + " sha256=" + sha256 + " events=" +
                       std::to_string(events) + "\n");
    export_report_events() = 0;   // 这一趟导出到此为止：同一个线程上再跑一趟，序号重新从 1 起
}

}  // namespace mmdm
