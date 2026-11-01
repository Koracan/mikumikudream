#pragma once

#include "gui/entries.h"
#include "session/timeline.h"

#include <QtCore/QString>

#include <string>

namespace mmdm {
namespace gui {

enum class TimelineMode { Window, Probe };

struct TimelineArgs {
    TimelineMode mode = TimelineMode::Window;
    QString shot_path;
    int frame_hint = 0;
    bool frame_given = false;
    //   这一条命令点名要装进来的那两份文件：会话的请求上没有它们的格子，来源写在实例上。
    session::SessionFiles files;
    session::TimelineRequest request;
};

bool timeline_args_from_entry(const std::string &entry, const EntryArgs &parsed, TimelineArgs *args,
                              std::string *message);

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv);

}
}
