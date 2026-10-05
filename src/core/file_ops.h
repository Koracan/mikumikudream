// 同一份输出目录 / 同一个目标路径可能被两个进程同时用：中间文件名必须由进程身份决定，
// 文件操作的失败必须带上系统那一层的原因（只说"打不开"就查不回去）。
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

// 同一个进程里每次调用都不重样（同一个目标被同一个进程跑第二次也算）。
inline std::string unique_suffix(const char* tag) {
    static std::atomic<unsigned long long> counter{0};
    return std::string(tag) + "-" + std::to_string(process_id()) + "-" +
           std::to_string(counter.fetch_add(1, std::memory_order_relaxed));
}

// std::filesystem 给的是 system_category，值就是系统那一层的码（Windows 上即 Win32 错误码）。
inline std::string system_error_text(const std::error_code& code) {
    if (!code) return "the system reported no error code";
    return code.message() + " (system error code " + std::to_string(code.value()) + ")";
}

}  // namespace mmdm
