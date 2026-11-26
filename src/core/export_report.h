#pragma once

#include "core/env.h"
#include "core/path_text.h"
#include "core/text_builder.h"
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <string_view>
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

inline void export_report_emit(const TextBuilder &line) {
    export_report_announce_once();
    std::fwrite(line.value().data(), 1, line.value().size(), stdout);
    std::fflush(stdout);
}

inline void report_export_frame_event(long long done, long long total) {
    if (!export_report_to_stdout())
        return;
    const long long index = ++export_report_events();
    export_report_emit(TextBuilder()
                           .literal("[PROGRESS] export event=")
                           .integer(index)
                           .literal(" frame=")
                           .integer(done)
                           .literal("/")
                           .integer(total)
                           .literal("\n"));
}

inline void report_export_stage_event(const std::string &stage, long long step, long long steps) {
    if (!export_report_to_stdout())
        return;
    const long long index = ++export_report_events();
    const std::string_view stage_text = stage.empty() ? std::string_view("-") : std::string_view(stage);
    export_report_emit(TextBuilder()
                           .literal("[PROGRESS] export event=")
                           .integer(index)
                           .literal(" stage=")
                           .literal(stage_text)
                           .literal(" step=")
                           .integer(step)
                           .literal("/")
                           .integer(steps)
                           .literal("\n"));
}

inline void report_export_commit(const std::string &path, long long bytes, const std::string &sha256,
                                 long long events) {
    if (!export_report_to_stdout())
        return;
    std::error_code error;
    const std::filesystem::path absolute = std::filesystem::absolute(from_utf8(path), error);
    const std::string reported = error ? path : to_utf8(absolute);
    export_report_emit(TextBuilder()
                           .literal("[COMMIT] export event=rename path=")
                           .literal(reported)
                           .literal(" bytes=")
                           .integer(bytes)
                           .literal(" sha256=")
                           .literal(sha256)
                           .literal(" events=")
                           .integer(events)
                           .literal("\n"));
    export_report_events() = 0;
}

}
