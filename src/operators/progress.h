#pragma once

#include "operators/export_report.h"

#include <functional>
#include <string>
#include <utility>

namespace mmdm {

struct OperatorProgress {
    enum class Kind { Frames, Stage };
    Kind kind = Kind::Frames;
    long long done = 0;
    long long total = 0;
    std::string stage;
    long long step = 0;
    long long steps = 0;
};

using OperatorProgressSink = std::function<void(const OperatorProgress &)>;

inline OperatorProgressSink &operator_progress_sink() {
    thread_local OperatorProgressSink sink;
    return sink;
}

inline void set_operator_progress_sink(OperatorProgressSink sink) { operator_progress_sink() = std::move(sink); }
inline void clear_operator_progress_sink() { operator_progress_sink() = nullptr; }
inline bool operator_progress_listened() { return static_cast<bool>(operator_progress_sink()); }

inline void report_operator_progress(long long done, long long total) {
    report_export_frame_event(done, total);
    const OperatorProgressSink &sink = operator_progress_sink();
    if (!sink)
        return;
    OperatorProgress event;
    event.kind = OperatorProgress::Kind::Frames;
    event.done = done;
    event.total = total;
    try {
        sink(event);
    } catch (...) {
    }
}

inline void report_operator_stage(const std::string &stage, long long step = 0, long long steps = 0) {
    report_export_stage_event(stage, step, steps);
    const OperatorProgressSink &sink = operator_progress_sink();
    if (!sink)
        return;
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

}
