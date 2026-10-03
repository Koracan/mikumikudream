#pragma once

#include "gui/entries.h"
#include "gui/timeline.h"

#include <QtCore/QString>

#include <string>

namespace mmdm {
namespace gui {

// 时间轴的三个入口（数据路径 / 真窗口 / 探针）共用会话来源与输出那两份参数组；入口名字本身
// 就是形态，于是「三选一」不再是一份手抄的模式清单 —— 敲了哪个入口就跑哪个形态。
enum class TimelineMode { Dump, Window, Probe };

struct TimelineArgs {
    TimelineMode mode = TimelineMode::Dump;
    QString dump_path;         // --output <file.json>
    QString shot_path;         // --shot <file.png>（只在真窗口那个入口下）
    int frame_hint = 0;        // --frame <n>：真窗口打开时停在那一帧
    bool frame_given = false;
    TimelineRequest request;   // 数据参数 + 请求序列（求值与缓存那一层读的就是它）
};

// 入口名 + 按**声明**收下来的参数 -> 会话请求。返回 false = 拒绝：message 是那一句点名，
// 退出码问注册表那唯一一份映射要（2），什么都没做。
bool timeline_args_from_entry(const std::string &entry, const EntryArgs &parsed,
                              TimelineArgs *args, std::string *message);

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv);

} // namespace gui
} // namespace mmdm
