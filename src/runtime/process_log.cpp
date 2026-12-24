#include "runtime/process_log.h"

#include "core/path_text.h"
#include "core/text_builder.h"
#include "mmdm_version.h"
#include "runtime/data_dirs.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace mmdm {
namespace {

constexpr auto kLogRetention = std::chrono::hours(24 * 7);

long long process_id() {
#ifdef _WIN32
    return static_cast<long long>(GetCurrentProcessId());
#else
    return static_cast<long long>(::getpid());
#endif
}

std::string join_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C))
        return dir + name;
    return TextBuilder().literal(dir).push('/').literal(name).take();
}

std::tm utc_time(std::time_t seconds) {
    std::tm value{};
#ifdef _WIN32
    gmtime_s(&value, &seconds);
#else
    gmtime_r(&seconds, &value);
#endif
    return value;
}

std::string timestamp_text(std::chrono::system_clock::time_point now) {
    const std::time_t seconds = std::chrono::system_clock::to_time_t(now);
    const std::tm value = utc_time(seconds);
    char date[32];
    std::strftime(date, sizeof date, "%Y-%m-%dT%H:%M:%S", &value);
    const long long millis =
        std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count() % 1000;
    char fraction[8];
    std::snprintf(fraction, sizeof fraction, "%03lld", millis < 0 ? 0 : millis);
    return TextBuilder().literal(date).push('.').literal(fraction).push('Z').take();
}

std::string filename_stem() {
    const std::time_t seconds = std::chrono::system_clock::to_time_t(std::chrono::system_clock::now());
    const std::tm value = utc_time(seconds);
    char stamp[32];
    std::strftime(stamp, sizeof stamp, "%Y%m%dT%H%M%SZ", &value);
    return TextBuilder().literal(stamp).push('-').integer(process_id()).take();
}

std::FILE *open_append(const std::string &path) {
    std::FILE *file = nullptr;
#ifdef _WIN32
    const std::wstring wide = from_utf8(path).wstring();
    if (_wfopen_s(&file, wide.c_str(), L"ab") != 0)
        return nullptr;
    return file;
#else
    file = std::fopen(path.c_str(), "ab");
    return file;
#endif
}

void append_single_line(TextBuilder &out, std::string_view text) {
    for (const char one : text) {
        if (one == '\r' || one == '\n')
            out.push(' ');
        else
            out.push(one);
    }
}

bool is_own_log_name(std::string_view name) {
    constexpr std::string_view kSuffix = ".log";
    if (name.size() < 16 + 1 + 1 + kSuffix.size() ||
        name.compare(name.size() - kSuffix.size(), kSuffix.size(), kSuffix) != 0)
        return false;
    for (std::size_t i = 0; i < 8; ++i) {
        if (name[i] < '0' || name[i] > '9')
            return false;
    }
    if (name[8] != 'T')
        return false;
    for (std::size_t i = 9; i < 15; ++i) {
        if (name[i] < '0' || name[i] > '9')
            return false;
    }
    if (name[15] != 'Z' || name[16] != '-')
        return false;
    const std::size_t digits_end = name.size() - kSuffix.size();
    if (digits_end <= 17)
        return false;
    for (std::size_t i = 17; i < digits_end; ++i) {
        if (name[i] < '0' || name[i] > '9')
            return false;
    }
    return true;
}

void remove_old_logs(const std::filesystem::path &dir, const std::string &current_name) {
    std::error_code ec;
    for (std::filesystem::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
        const std::filesystem::directory_entry &entry = *it;
        std::error_code type_error;
        if (!entry.is_regular_file(type_error) || type_error)
            continue;
        const std::string name = to_utf8(entry.path().filename());
        if (name == current_name || !is_own_log_name(name))
            continue;
        std::error_code time_error;
        const std::filesystem::file_time_type written = entry.last_write_time(time_error);
        if (time_error)
            continue;
        if (std::filesystem::file_time_type::clock::now() - written <= kLogRetention)
            continue;
        std::error_code remove_error;
        std::filesystem::remove(entry.path(), remove_error);
    }
}

void write_bytes(std::FILE *stream, const TextBuilder &line) {
    if (stream == nullptr)
        return;
    const std::string_view text = line.value();
    if (!text.empty())
        (void)std::fwrite(text.data(), 1, text.size(), stream);
    (void)std::fflush(stream);
}

const char *refusal_word(OperatorRefusal refusal) {
    switch (refusal) {
    case OperatorRefusal::UnknownOperator:
        return "unknown operator";
    case OperatorRefusal::InvalidParameters:
        return "invalid parameters";
    case OperatorRefusal::ContextRefused:
        break;
    }
    return "context refused";
}

void append_problem(TextBuilder &line, std::string_view problem) {
    if (!problem.empty())
        line.literal(": ").literal(problem);
}

}

const char *log_severity_name(LogSeverity severity) {
    switch (severity) {
    case LogSeverity::Debug:
        return "DEBUG";
    case LogSeverity::Info:
        return "INFO";
    case LogSeverity::Warn:
        return "WARN";
    case LogSeverity::Error:
        break;
    }
    return "ERROR";
}

ProcessLog &ProcessLog::instance() {
    static ProcessLog log;
    return log;
}

ProcessLog::~ProcessLog() {
    if (file_ != nullptr) {
        (void)std::fflush(file_);
        (void)std::fclose(file_);
        file_ = nullptr;
    }
}

void ProcessLog::set_terminal(LogTerminal terminal) {
    std::lock_guard<std::mutex> lock(mutex_);
    terminal_ = terminal;
}

void ProcessLog::set_minimum_level(LogSeverity level) {
    std::lock_guard<std::mutex> lock(mutex_);
    minimum_ = level;
}

LogSeverity ProcessLog::minimum_level() const {
    std::lock_guard<std::mutex> lock(mutex_);
    return minimum_;
}

void ProcessLog::begin() {
    try {
        std::lock_guard<std::mutex> lock(mutex_);
        if (opened_ || finished_)
            return;
        open_locked();
    } catch (...) {
    }
}

void ProcessLog::end() {
    try {
        std::lock_guard<std::mutex> lock(mutex_);
        if (file_ != nullptr) {
            (void)std::fflush(file_);
            (void)std::fclose(file_);
            file_ = nullptr;
        }
        opened_ = true;
        finished_ = true;
    } catch (...) {
        finished_ = true;
    }
}

void ProcessLog::open_locked() {
    opened_ = true;
    const DataDirs dirs = resolve_data_dirs();
    const std::string directory = logs_dir(dirs);
    if (directory.empty())
        return;
    const std::filesystem::path native_directory = from_utf8(directory);
    std::error_code ec;
    std::filesystem::create_directories(native_directory, ec);
    if (!std::filesystem::is_directory(native_directory, ec) || ec)
        return;
    const std::string filename = TextBuilder().literal(filename_stem()).literal(".log").take();
    const std::string path = join_path(directory, filename);
    file_ = open_append(path);
    if (file_ == nullptr)
        return;
    remove_old_logs(native_directory, filename);
}

void ProcessLog::write_locked(LogSeverity level, std::string_view source, std::string_view summary) {
    const char *level_name = log_severity_name(level);
    if (file_ != nullptr) {
        TextBuilder line;
        line.literal(timestamp_text(std::chrono::system_clock::now()))
            .literal(" [")
            .literal(level_name)
            .literal("] ")
            .literal(source)
            .literal(": ");
        append_single_line(line, summary);
        line.push('\n');
        write_bytes(file_, line);
    }
    std::FILE *terminal = nullptr;
    if (terminal_ == LogTerminal::Stdout)
        terminal = stdout;
    else if (terminal_ == LogTerminal::Stderr)
        terminal = stderr;
    if (terminal != nullptr) {
        TextBuilder line;
        line.push('[');
        line.literal(level_name);
        line.literal("] ");
        line.literal(source);
        line.literal(": ");
        append_single_line(line, summary);
        line.push('\n');
        write_bytes(terminal, line);
    }
}

void ProcessLog::record(LogSeverity level, std::string_view source, std::string_view summary) {
    try {
        std::lock_guard<std::mutex> lock(mutex_);
        if (finished_ || static_cast<int>(level) < static_cast<int>(minimum_))
            return;
        if (!opened_)
            open_locked();
        write_locked(level, source, summary);
    } catch (...) {
    }
}

void ProcessLog::note_process_started(std::string_view front) { note_process_started(front, MMDM_VERSION); }

void ProcessLog::note_process_started(std::string_view front, std::string_view version) {
    TextBuilder line;
    line.literal("process started");
    if (!front.empty())
        line.literal(" (").literal(front).literal(")");
    if (!version.empty())
        line.literal(" version ").literal(version);
    record(LogSeverity::Info, "process", line.value());
}

void ProcessLog::note_process_ended(std::string_view front) { note_process_ended(front, 0); }

void ProcessLog::note_process_ended(std::string_view front, int exit_code) {
    TextBuilder line;
    line.literal("process ended");
    if (!front.empty())
        line.literal(" (").literal(front).literal(")");
    line.literal(" exit code ").integer(exit_code);
    record(LogSeverity::Info, "process", line.value());
}

void ProcessLog::note_front_problem(std::string_view problem) { record(LogSeverity::Error, "front", problem); }

void ProcessLog::note_front_warning(std::string_view note) { record(LogSeverity::Warn, "front", note); }

void ProcessLog::note_qt_info(std::string_view line) { record(LogSeverity::Info, "qt", line); }

void ProcessLog::note_qt_warning(std::string_view line) { record(LogSeverity::Warn, "qt", line); }

void ProcessLog::note_qt_problem(std::string_view line) { record(LogSeverity::Error, "qt", line); }

void ProcessLog::note_milestone(std::string_view operator_name) {
    TextBuilder line;
    line.literal("operator '").literal(operator_name).literal("' succeeded");
    record(LogSeverity::Info, "operator", line.value());
}

void ProcessLog::note_operator_failed(std::string_view operator_name, std::string_view problem) {
    TextBuilder line;
    line.literal("operator '").literal(operator_name).literal("' ");
    if (!problem.empty())
        line.literal("failed: ").literal(problem);
    else
        line.literal("failed");
    record(LogSeverity::Error, "operator", line.value());
}

void ProcessLog::note_operator_refused(std::string_view operator_name, OperatorRefusal refusal) {
    TextBuilder line;
    line.literal("operator '").literal(operator_name).literal("' was refused: ").literal(refusal_word(refusal));
    record(LogSeverity::Error, "operator", line.value());
}

void ProcessLog::note_scope_failed(std::string_view problem) {
    TextBuilder line;
    line.literal("scope failed");
    append_problem(line, problem);
    record(LogSeverity::Error, "scope", line.value());
}

void ProcessLog::note_scope_rolled_back() {
    record(LogSeverity::Warn, "scope", "scope rolled back the session to its starting value");
}

void ProcessLog::note_script_failed(std::string_view name, std::string_view problem) {
    TextBuilder line;
    if (!name.empty())
        line.literal("script '").literal(name).literal("' failed");
    else
        line.literal("script failed");
    append_problem(line, problem);
    record(LogSeverity::Error, "script", line.value());
}

void ProcessLog::note_script_refused(std::string_view name, std::string_view problem) {
    TextBuilder line;
    if (!name.empty())
        line.literal("script '").literal(name).literal("' refused");
    else
        line.literal("script refused");
    append_problem(line, problem);
    record(LogSeverity::Error, "script", line.value());
}

void ProcessLog::note_script_exited(std::string_view name, int exit_code, std::string_view problem) {
    TextBuilder line;
    if (!name.empty())
        line.literal("script '").literal(name).literal("' failed (exit ");
    else
        line.literal("script failed (exit ");
    line.integer(exit_code).push(')');
    append_problem(line, problem);
    record(LogSeverity::Error, "script", line.value());
}

void ProcessLog::note_script_command_failed(std::string_view line) { record(LogSeverity::Error, "script", line); }

void ProcessLog::note_python_started(std::string_view version, std::string_view home) {
    TextBuilder line;
    line.literal("embedded CPython ").literal(version).literal(" (home=").literal(home).literal(")");
    record(LogSeverity::Info, "python", line.value());
}

void ProcessLog::note_python_fallback(std::string_view note) { record(LogSeverity::Warn, "python", note); }

void ProcessLog::note_python_problem(std::string_view problem) { record(LogSeverity::Error, "python", problem); }

void ProcessLog::note_python_finalize_warning() {
    record(LogSeverity::Warn, "python", "the embedded interpreter did not finalize cleanly");
}

void ProcessLog::note_control_port_write_failed(long long sent, long long total, std::string_view error_name,
                                                int error_code) {
    TextBuilder line;
    line.literal("a response could not be written (")
        .integer(sent)
        .literal(" of ")
        .integer(total)
        .literal(" bytes were on the wire, ")
        .literal(error_name)
        .push(' ')
        .integer(error_code)
        .literal("); the connection was dropped");
    record(LogSeverity::Warn, "control_port", line.value());
}

void ProcessLog::note_control_port_zero_send(long long sent, long long total) {
    TextBuilder line;
    line.literal("a response stopped at a zero-byte send (")
        .integer(sent)
        .literal(" of ")
        .integer(total)
        .literal(" bytes were on the wire); the connection was dropped");
    record(LogSeverity::Warn, "control_port", line.value());
}

void ProcessLog::note_control_port_timeout(long long waited_ms, std::string_view limits) {
    TextBuilder line;
    line.literal("a response was still unsent ")
        .integer(waited_ms)
        .literal(" ms after it was queued (")
        .literal(limits)
        .literal("); the connection was dropped");
    record(LogSeverity::Warn, "control_port", line.value());
}

void ProcessLog::note_toast(std::string_view text, bool failure) {
    TextBuilder line;
    line.literal("toast shown (").literal(failure ? "failure" : "info").literal("): ").literal(text);
    record(failure ? LogSeverity::Warn : LogSeverity::Info, "toast", line.value());
}

void ProcessLog::note_export_terminal(bool ok, bool cancelled, long long frame_last, long long frame_total,
                                      long long products_wanted, long long products, long long bytes,
                                      std::string_view problem) {
    TextBuilder line;
    if (ok) {
        line.literal("export finished: ok, products ")
            .integer(products)
            .push('/')
            .integer(products_wanted)
            .literal(", frames ")
            .integer(frame_last)
            .push('/')
            .integer(frame_total)
            .literal(", bytes ")
            .integer(bytes);
        record(LogSeverity::Info, "export", line.value());
        return;
    }
    if (cancelled) {
        line.literal("export cancelled");
        append_problem(line, problem);
        record(LogSeverity::Warn, "export", line.value());
        return;
    }
    line.literal("export failed");
    append_problem(line, problem);
    record(LogSeverity::Error, "export", line.value());
}

}
