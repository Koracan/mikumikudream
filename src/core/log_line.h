#pragma once

#include <string>

namespace mmdm {

enum class LogLevel { Info, Ok, Warn, Fail };

std::string log_line(LogLevel level, const std::string &text);

}
