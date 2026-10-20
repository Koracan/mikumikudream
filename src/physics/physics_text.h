#pragma once

#include <sal.h>

#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {

inline std::string format_text(_Printf_format_string_ const char *format, ...) {
    std::vector<char> buffer(256);
    for (;;) {
        va_list args;
        va_start(args, format);
        const int written = std::vsnprintf(buffer.data(), buffer.size(), format, args);
        va_end(args);
        if (written < 0)
            return std::string();
        if (static_cast<std::size_t>(written) < buffer.size()) {
            return std::string(buffer.data(), static_cast<std::size_t>(written));
        }
        buffer.resize(static_cast<std::size_t>(written) + 1);
    }
}

}
