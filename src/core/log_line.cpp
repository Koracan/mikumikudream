#include "core/log_line.h"

namespace mmdm {
namespace {

const char *log_tag(LogLevel level) {
    switch (level) {
    case LogLevel::Ok:
        return "OK";
    case LogLevel::Warn:
        return "WARN";
    case LogLevel::Fail:
        return "FAIL";
    case LogLevel::Info:
        break;
    }
    return "INFO";
}

}

io::TextBuilder &log_line(io::TextBuilder &line, LogLevel level) {
    return line.literal("[").literal(log_tag(level)).literal("] ");
}

std::string log_line(LogLevel level, std::string_view text) {
    io::TextBuilder line;
    log_line(line, level).literal(text);
    return line.take();
}

}
