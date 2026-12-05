#pragma once

#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>

// SAL is MSVC only; elsewhere the same printf check comes from the compiler's own format attribute.
#if defined(_MSC_VER)
#include <sal.h>
#define MMDM_PRINTF_FORMAT _Printf_format_string_
#define MMDM_PRINTF_FORMAT_CHECK
#elif defined(__GNUC__)
#define MMDM_PRINTF_FORMAT
#define MMDM_PRINTF_FORMAT_CHECK __attribute__((format(printf, 1, 2)))
#else
#define MMDM_PRINTF_FORMAT
#define MMDM_PRINTF_FORMAT_CHECK
#endif

namespace mmdm {

MMDM_PRINTF_FORMAT_CHECK inline std::string format_text(MMDM_PRINTF_FORMAT const char *format, ...) {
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
