#pragma once

#include <filesystem>
#include <string>
#include <string_view>
#include <system_error>

namespace mmdm {

// A path's narrow form is the ANSI code page, while the field it travels in is UTF-8. Both directions are
// spelled out here so no call site has to reach for u8path (deprecated in C++20) or u8string's char8_t.
// Neither direction throws: the standard library refuses bytes it cannot convert, and a model file is free to carry
// any bytes at all in a texture path. Bytes it cannot convert are carried one to one instead, which lands on a path
// no file answers to - the lookup then says the file is not there, which is a reading, where an exception out of a
// drawing callback is the end of the process.
inline std::filesystem::path from_utf8(std::string_view text) {
    try {
        return std::filesystem::path(std::u8string_view(reinterpret_cast<const char8_t *>(text.data()), text.size()));
    } catch (const std::system_error &) {
        std::wstring wide;
        wide.reserve(text.size());
        for (const unsigned char one : text)
            wide.push_back(static_cast<wchar_t>(one));
        return std::filesystem::path(wide);
    }
}

inline std::string to_utf8(const std::filesystem::path &path) {
    try {
        const std::u8string text = path.u8string();
        return std::string(reinterpret_cast<const char *>(text.data()), text.size());
    } catch (const std::system_error &) {
        std::string out;
        for (const wchar_t one : path.native())
            out.push_back(static_cast<char>(one & 0xFF));
        return out;
    }
}

}
