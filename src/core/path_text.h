#pragma once

#include <filesystem>
#include <string>
#include <string_view>

namespace mmdm {

// A path's narrow form is the ANSI code page, while the field it travels in is UTF-8. Both directions are
// spelled out here so no call site has to reach for u8path (deprecated in C++20) or u8string's char8_t.
inline std::filesystem::path from_utf8(std::string_view text) {
    return std::filesystem::path(std::u8string_view(reinterpret_cast<const char8_t *>(text.data()), text.size()));
}

inline std::string to_utf8(const std::filesystem::path &path) {
    const std::u8string text = path.u8string();
    return std::string(reinterpret_cast<const char *>(text.data()), text.size());
}

}
