#pragma once

#include "io/text_builder.h"

#include <string>
#include <string_view>

namespace mmdm {

enum class LogLevel { Info, Ok, Warn, Fail };

io::TextBuilder &log_line(io::TextBuilder &line, LogLevel level);

std::string log_line(LogLevel level, std::string_view text);

}
