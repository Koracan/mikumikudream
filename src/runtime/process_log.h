#pragma once

#include <cstdio>
#include <mutex>
#include <string_view>

namespace mmdm {

enum class LogSeverity { Debug, Info, Warn, Error };

const char *log_severity_name(LogSeverity severity);

enum class LogTerminal { None, Stdout, Stderr };

enum class OperatorRefusal { UnknownOperator, InvalidParameters, ContextRefused };

class ProcessLog {
  public:
    static ProcessLog &instance();

    void begin();
    void end();
    void set_terminal(LogTerminal terminal);
    void set_minimum_level(LogSeverity level);
    LogSeverity minimum_level() const;

    void note_process_started(std::string_view front);
    void note_process_started(std::string_view front, std::string_view version);
    void note_process_ended(std::string_view front);
    void note_process_ended(std::string_view front, int exit_code);
    void note_front_problem(std::string_view problem);
    void note_front_warning(std::string_view note);
    void note_qt_info(std::string_view line);
    void note_qt_warning(std::string_view line);
    void note_qt_problem(std::string_view line);
    void note_milestone(std::string_view operator_name);
    void note_operator_failed(std::string_view operator_name, std::string_view problem);
    void note_operator_refused(std::string_view operator_name, OperatorRefusal refusal);
    void note_scope_failed(std::string_view problem);
    void note_scope_rolled_back();
    void note_script_failed(std::string_view name, std::string_view problem);
    void note_script_refused(std::string_view name, std::string_view problem);
    void note_script_exited(std::string_view name, int exit_code, std::string_view problem);
    void note_script_command_failed(std::string_view line);
    void note_python_started(std::string_view version, std::string_view home);
    void note_python_fallback(std::string_view note);
    void note_python_problem(std::string_view problem);
    void note_python_finalize_warning();
    void note_control_port_write_failed(long long sent, long long total, std::string_view error_name, int error_code);
    void note_control_port_zero_send(long long sent, long long total);
    void note_control_port_timeout(long long waited_ms, std::string_view limits);
    void note_toast(std::string_view text, bool failure);
    void note_export_terminal(bool ok, bool cancelled, long long frame_last, long long frame_total,
                              long long products_wanted, long long products, long long bytes, std::string_view problem);

  private:
    ProcessLog() = default;
    ~ProcessLog();
    ProcessLog(const ProcessLog &) = delete;
    ProcessLog &operator=(const ProcessLog &) = delete;

    void record(LogSeverity level, std::string_view source, std::string_view summary);
    void open_locked();
    void write_locked(LogSeverity level, std::string_view source, std::string_view summary);

    mutable std::mutex mutex_;
    std::FILE *file_ = nullptr;
    bool opened_ = false;
    bool finished_ = false;
    LogSeverity minimum_ = LogSeverity::Info;
    LogTerminal terminal_ = LogTerminal::Stderr;
};

}
