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

std::string utf16le_to_utf8(const std::string& raw) {
    if (raw.empty()) return std::string();
    const std::size_t units = raw.size() / sizeof(wchar_t);
    std::wstring wide(units, L'\0');
    if (units > 0) std::memcpy(&wide[0], raw.data(), units * sizeof(wchar_t));
    const int need = WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()),
                                        nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string out(static_cast<std::size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), &out[0], need, nullptr, nullptr);
    return out;
}

std::string ansi_to_utf8(const std::string& raw, unsigned int code_page) {
    if (raw.empty()) return std::string();
    std::wstring wide(raw.size(), L'\0');
    const int need = MultiByteToWideChar(code_page, 0, raw.data(), static_cast<int>(raw.size()), &wide[0],
                                        static_cast<int>(wide.size()));
    if (need <= 0) return std::string();
    wide.resize(static_cast<std::size_t>(need));
    const int out_need = WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), nullptr, 0,
                                            nullptr, nullptr);
    if (out_need <= 0) return std::string();
    std::string out(static_cast<std::size_t>(out_need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), &out[0], out_need, nullptr, nullptr);
    return out;
}

std::size_t cp932_prefix_bytes(const std::string& cp932, std::size_t limit) {
    std::size_t length = 0;
    while (length < cp932.size()) {
        const unsigned char byte = static_cast<unsigned char>(cp932[length]);
        const bool lead = (byte >= 0x81 && byte <= 0x9F) || (byte >= 0xE0 && byte <= 0xFC);
        const std::size_t char_bytes = lead ? 2 : 1;
        if (length + char_bytes > limit || length + char_bytes > cp932.size()) break;
        length += char_bytes;
    }
    return length;
}

void put_fixed_text(ByteSink& out, const std::string& utf8, std::size_t limit, std::size_t field_size) {
    std::string code = utf8_to_ansi(utf8);
    if (code.size() > limit) code.resize(cp932_prefix_bytes(code, limit));  // 字符边界截断
    out.bytes(code);
    if (code.size() < field_size) out.zeros(field_size - code.size());
}

}  // namespace io
}  // namespace mmdm
