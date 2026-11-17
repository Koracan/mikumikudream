#pragma once

#include "core/env.h"
#include "core/path_text.h"
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>

namespace mmdm {

inline const char *export_report_env() { return "MMDM_EXPORT_PROGRESS"; }
inline const char *export_report_value() { return "stdout"; }

inline bool export_report_to_stdout() {
    static const bool on = []() {
        const char *const mode = mmdm::environment(export_report_env());
        return mode != nullptr && std::string(mode) == std::string(export_report_value());
    }();
    return on;
}

inline long long &export_report_events() {
    thread_local long long count = 0;
    return count;
}

inline void export_report_announce_once() {
    static const bool announced = []() {
        std::fprintf(stderr,
                     "[WARN] $%s=%s is set: this export also writes its own progress events and its commit"
                     " (the path / the digest / the one rename) to stdout, one line each (a simulation of an"
                     " outside world watching an export, not a normal path: it changes no answer, no product"
                     " byte and no exit code).\n",
                     export_report_env(), export_report_value());
        std::fflush(stderr);
        return true;
    }();
    (void)announced;
}

inline void export_report_emit(const std::string &line) {
    export_report_announce_once();
    std::fputs(line.c_str(), stdout);
    std::fflush(stdout);
}

inline void report_export_frame_event(long long done, long long total) {
    if (!export_report_to_stdout())
        return;
    const long long index = ++export_report_events();
    export_report_emit(std::string("[PROGRESS] export event=") + std::to_string(index) +
                       " frame=" + std::to_string(done) + "/" + std::to_string(total) + "\n");
}

inline void report_export_stage_event(const std::string &stage, long long step, long long steps) {
    if (!export_report_to_stdout())
        return;
    const long long index = ++export_report_events();
    export_report_emit(std::string("[PROGRESS] export event=") + std::to_string(index) +
                       " stage=" + (stage.empty() ? std::string("-") : stage) + " step=" + std::to_string(step) + "/" +
                       std::to_string(steps) + "\n");
}

inline void report_export_commit(const std::string &path, long long bytes, const std::string &sha256,
                                 long long events) {
    if (!export_report_to_stdout())
        return;
    std::error_code error;
    const std::filesystem::path absolute = std::filesystem::absolute(from_utf8(path), error);
    const std::string reported = error ? path : to_utf8(absolute);
    export_report_emit(std::string("[COMMIT] export event=rename path=") + reported + " bytes=" +
                       std::to_string(bytes) + " sha256=" + sha256 + " events=" + std::to_string(events) + "\n");
    export_report_events() = 0;
}

}
