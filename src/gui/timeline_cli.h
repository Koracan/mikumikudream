#pragma once

#include "gui/entries.h"
#include "session/timeline.h"

#include <QtCore/QString>

#include <string>

namespace mmdm {
namespace gui {

enum class TimelineMode { Window, Probe, Script };

struct TimelineArgs {
    TimelineMode mode = TimelineMode::Window;
    QString shot_path;
    QString script_path;
    int frame_hint = 0;
    bool frame_given = false;
    TimelineRequest request;
};

bool timeline_args_from_entry(const std::string &entry, const EntryArgs &parsed,
                              TimelineArgs *args, std::string *message);

int run_timeline_mode(const TimelineArgs &args, int argc, char **argv);

}
}
