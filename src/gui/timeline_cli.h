// 票 15：时间轴的命令行外壳（--timeline-dump / --timeline-play / --timeline-scrub / --timeline-window
// / --timeline-probe / --no-frame-cache）。
//
// 为什么是这三个模式（与票 14 的视口**同一个形状**）：时间轴也有两半，两半的验证方式不同：
//   * --timeline-dump <file.json> —— **数据路径**的无头出口。不建窗口、不建控件，把「它实际会拿去显示的
//     那份数据」写成 JSON：每个请求的帧号、骨/顶点/法线/姿态指纹、是否缓存命中、物理世界停在哪一帧、
//     有没有回溯重建、有没有写编辑数据、编辑数据的只读摘要、帧号 -> 时刻的**精确有理数**。
//   * --timeline-probe —— **控件那半的无头探针**：offscreen 下建起整棵控件树，按 objectName 找
//     mmdm_timeline，然后真的调 set_frame / play / tick / pause，把它每一步的 report 原样打出来。
//     （期望值由**外面的**测试判 —— 探针只报事实，见 docs/agents/test-disciplines.md §1 的「自证不算证据」。）
//   * --timeline-window —— **真窗口**（手工）：把会话挂到控件上，人拖滑块/点播放；可加 --timeline-shot
//     存一张 PNG（★给眼睛用的，不是验收★，与票 28 同一条纪律）。
//
// 三个模式都接受同一批数据参数（--model/--motion/--start/--end/--frame/--profile/--substeps）与开关
// --no-frame-cache。三个**注入**（测试/反证用）只有环境变量：$MMDM_TIMELINE_CACHE_CORRUPT /
// $MMDM_TIMELINE_TIME_BASE / $MMDM_TIMELINE_WRITE_EDIT —— 它们故意不放进命令行，免得有人以为它们是功能。
#pragma once

#include "gui/timeline.h"

#include <QtCore/QString>

#include <string>

namespace mmdm {
namespace gui {

enum class TimelineMode { None, Dump, Window, Probe };

struct TimelineArgs {
    bool requested = false;         // 命令行里真的有本票的模式开关之一
    bool help = false;              // --help 优先
    bool error = false;             // 解析失败（message + exit_code）
    int exit_code = 2;
    std::string message;
    TimelineMode mode = TimelineMode::None;
    QString dump_path;              // --timeline-dump <file.json>
    QString shot_path;              // --timeline-window --timeline-shot <png>
    int frame_hint = 0;             // --frame <n>：只擦这一帧 / 窗口打开时停在那一帧
    bool frame_given = false;       // 命令行里真的给了 --frame
    TimelineRequest request;        // 数据参数 + 请求序列 + 注入
};

// 认「时间轴模式」这一组参数。三条纪律与票 14/28 的解析**同一条**：
//   * 本票的模式开关**一个都不在**命令行里时它**完全不管**命令行（既有形状一个字都不变）；
//   * 接管之后与别的模式（--version/--self-test/--smoke-test/--python/--screenshot/--viewport-*）互斥 ⇒ rc=1 点名；
//   * 未知参数 ⇒ rc=2（与主循环同码）。
TimelineArgs parse_timeline_args(int argc, char **argv);

// --help 里那一段（与 main.cpp 的用法文本拼在一起）。
std::string timeline_usage_text();

// 执行（按 mode 分派；需要 Qt 的模式自己建 QApplication）。返回值就是进程退出码。
int run_timeline_mode(const TimelineArgs &args, int argc, char **argv);

} // namespace gui
} // namespace mmdm
