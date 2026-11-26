#pragma once

#include "core/text_builder.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <string>
#include <system_error>

#if defined(_WIN32)
#include <process.h>
#else
#include <unistd.h>
#endif

namespace mmdm {

inline unsigned long long process_id() {
#if defined(_WIN32)
    return static_cast<unsigned long long>(::_getpid());
#else
    return static_cast<unsigned long long>(::getpid());
#endif
}

inline std::string unique_suffix(const char *tag) {
    static std::atomic<unsigned long long> counter{0};
    return TextBuilder()
        .literal(tag)
        .literal("-")
        .integer(static_cast<long long>(process_id()))
        .literal("-")
        .integer(static_cast<long long>(counter.fetch_add(1, std::memory_order_relaxed)))
        .take();
}

// The text of an errno value (Windows: strerror_s, so the CRT's deprecation notice never fires).
inline std::string errno_text(int code) {
#if defined(_WIN32)
    char buffer[128] = {0};
    ::strerror_s(buffer, sizeof(buffer), code);
    return std::string(buffer);
#else
    return std::string(std::strerror(code));
#endif
}

inline std::string system_error_text(const std::error_code &code) {
    if (!code)
        return "the system reported no error code";
    return TextBuilder()
        .literal(code.message())
        .literal(" (system error code ")
        .integer(code.value())
        .literal(")")
        .take();
}

}
