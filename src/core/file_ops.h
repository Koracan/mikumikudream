#pragma once

#include <atomic>
#include <cstdint>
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
    return std::string(tag) + "-" + std::to_string(process_id()) + "-" +
           std::to_string(counter.fetch_add(1, std::memory_order_relaxed));
}

inline std::string system_error_text(const std::error_code &code) {
    if (!code)
        return "the system reported no error code";
    return code.message() + " (system error code " + std::to_string(code.value()) + ")";
}

}
