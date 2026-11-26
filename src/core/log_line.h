#pragma once

#include "core/text_builder.h"

#include <string>
#include <string_view>

namespace mmdm {

enum class LogLevel { Info, Ok, Warn, Fail };

TextBuilder &log_line(TextBuilder &line, LogLevel level);

std::string log_line(LogLevel level, std::string_view text);

}
