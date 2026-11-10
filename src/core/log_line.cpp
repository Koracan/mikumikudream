#include "core/log_line.h"

namespace mmdm {

std::string log_line(LogLevel level, const std::string &text) {
    const char *tag = "INFO";
    switch (level) {
    case LogLevel::Ok:
        tag = "OK";
        break;
    case LogLevel::Warn:
        tag = "WARN";
        break;
    case LogLevel::Fail:
        tag = "FAIL";
        break;
    case LogLevel::Info:
        break;
    }
    return std::string("[") + tag + "] " + text;
}

}
