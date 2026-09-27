#include "io/text_encoding.h"

#include "io/byte_sink.h"

#include <cstring>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

namespace mmdm {
namespace io {

std::wstring utf8_to_wide(const std::string& utf8) {
    if (utf8.empty()) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8.data(),
                                        static_cast<int>(utf8.size()), nullptr, 0);
    if (need <= 0) {
        // 不是合法 UTF-8：退回逐字节 Latin-1，保证不丢字节、结果仍然确定。
        std::wstring fallback;
        fallback.reserve(utf8.size());
        for (unsigned char c : utf8) fallback.push_back(static_cast<wchar_t>(c));
        return fallback;
    }
    std::wstring wide(static_cast<std::size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), &wide[0], need);
    return wide;
}

std::string utf8_to_utf16le(const std::string& utf8) {
    const std::wstring wide = utf8_to_wide(utf8);
    std::string out(wide.size() * sizeof(wchar_t), '\0');
    if (!wide.empty()) std::memcpy(&out[0], wide.data(), wide.size() * sizeof(wchar_t));
    return out;
}

std::string utf8_to_ansi(const std::string& utf8, unsigned int code_page) {
    const std::wstring wide = utf8_to_wide(utf8);
    if (wide.empty()) return std::string();
    const int need = WideCharToMultiByte(code_page, 0, wide.data(), static_cast<int>(wide.size()),
                                        nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string out(static_cast<std::size_t>(need), '\0');
    BOOL used_default = FALSE;
    const int written = WideCharToMultiByte(code_page, 0, wide.data(), static_cast<int>(wide.size()),
                                            &out[0], need, "?", &used_default);
    if (written <= 0) return std::string();
    out.resize(static_cast<std::size_t>(written));
    return out;
}

void put_fixed_text(ByteSink& out, const std::string& utf8, std::size_t limit, std::size_t field_size) {
    std::string code = utf8_to_ansi(utf8);
    if (code.size() > limit) code.resize(limit);  // 按字节截断
    out.bytes(code);
    if (code.size() < field_size) out.zeros(field_size - code.size());
}

}  // namespace io
}  // namespace mmdm
