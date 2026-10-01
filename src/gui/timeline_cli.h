#pragma once

#include "gui/timeline.h"

#include <QtCore/QString>

#include <string>

namespace mmdm {
namespace gui {

enum class TimelineMode { None, Dump, Window, Probe };

struct TimelineArgs {
    bool requested = false;         // 命令行里真的出现了它的模式开关之一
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

TimelineArgs parse_timeline_args(int argc, char **argv);

std::string timeline_usage_text();

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv);

} // namespace gui
} // namespace mmdm
