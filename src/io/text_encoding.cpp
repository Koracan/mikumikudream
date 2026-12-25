module;

#include <cstddef>
#include <cstring>
#include <string>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <cerrno>
#include <cstddef>
#include <iconv.h>
#endif

module mmdm.text_encoding;

import mmdm.byte_sink;
import mmdm.text;

namespace mmdm {
namespace io {

#ifdef _WIN32

namespace {

std::wstring widen(const std::string &utf8) {
    if (utf8.empty())
        return std::wstring();
    const int need =
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8.data(), static_cast<int>(utf8.size()), nullptr, 0);
    if (need <= 0) {
        std::wstring fallback;
        fallback.reserve(utf8.size());
        for (unsigned char c : utf8)
            fallback.push_back(static_cast<wchar_t>(c));
        return fallback;
    }
    std::wstring wide;
    wide.resize_and_overwrite(static_cast<std::size_t>(need), [&utf8](wchar_t *data, std::size_t size) -> std::size_t {
        const int written =
            MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), data, static_cast<int>(size));
        return written > 0 ? static_cast<std::size_t>(written) : 0;
    });
    return wide;
}

}

std::string utf8_to_utf16le(const std::string &utf8) {
    const std::wstring wide = widen(utf8);
    std::string out;
    out.resize_and_overwrite(wide.size() * sizeof(wchar_t), [&wide](char *data, std::size_t size) -> std::size_t {
        if (size > 0)
            std::memcpy(data, wide.data(), size);
        return size;
    });
    return out;
}

std::string utf8_to_ansi(const std::string &utf8, unsigned int code_page) {
    const std::wstring wide = widen(utf8);
    if (wide.empty())
        return std::string();
    const int need =
        WideCharToMultiByte(code_page, 0, wide.data(), static_cast<int>(wide.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0)
        return std::string();
    std::string out;
    out.resize_and_overwrite(
        static_cast<std::size_t>(need), [&wide, code_page](char *data, std::size_t size) -> std::size_t {
            BOOL used_default = FALSE;
            const int written = WideCharToMultiByte(code_page, 0, wide.data(), static_cast<int>(wide.size()), data,
                                                    static_cast<int>(size), "?", &used_default);
            return written > 0 ? static_cast<std::size_t>(written) : 0;
        });
    return out;
}

std::string utf16le_to_utf8(const std::string &raw) {
    if (raw.empty())
        return std::string();
    const std::size_t units = raw.size() / sizeof(wchar_t);
    std::wstring wide;
    wide.resize_and_overwrite(units, [&raw](wchar_t *data, std::size_t size) -> std::size_t {
        if (size > 0)
            std::memcpy(data, raw.data(), size * sizeof(wchar_t));
        return size;
    });
    const int need =
        WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0)
        return std::string();
    std::string out;
    out.resize_and_overwrite(static_cast<std::size_t>(need), [&wide](char *data, std::size_t size) -> std::size_t {
        const int written = WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), data,
                                                static_cast<int>(size), nullptr, nullptr);
        return written > 0 ? static_cast<std::size_t>(written) : 0;
    });
    return out;
}

std::string ansi_to_utf8(const std::string &raw, unsigned int code_page) {
    if (raw.empty())
        return std::string();
    std::wstring wide;
    wide.resize_and_overwrite(raw.size(), [&raw, code_page](wchar_t *data, std::size_t size) -> std::size_t {
        const int written =
            MultiByteToWideChar(code_page, 0, raw.data(), static_cast<int>(raw.size()), data, static_cast<int>(size));
        return written > 0 ? static_cast<std::size_t>(written) : 0;
    });
    if (wide.empty())
        return std::string();
    const int out_need =
        WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), nullptr, 0, nullptr, nullptr);
    if (out_need <= 0)
        return std::string();
    std::string out;
    out.resize_and_overwrite(static_cast<std::size_t>(out_need), [&wide](char *data, std::size_t size) -> std::size_t {
        const int written = WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), data,
                                                static_cast<int>(size), nullptr, nullptr);
        return written > 0 ? static_cast<std::size_t>(written) : 0;
    });
    return out;
}

#else

namespace {

std::string code_page_name(unsigned int code_page) {
    return TextBuilder().literal("CP").integer(static_cast<long long>(code_page)).take();
}

// iconv refuses bytes it cannot map; each one becomes '?', the way WideCharToMultiByte above substitutes its
// replacement string instead of dropping the rest of the text. step is one whole input character.
std::string convert(const char *from, const char *to, const std::string &raw, std::size_t step) {
    iconv_t handle = iconv_open(to, from);
    if (handle == reinterpret_cast<iconv_t>(-1))
        return std::string();
    std::string out;
    out.reserve(raw.size());
    char *cursor = const_cast<char *>(raw.data());
    std::size_t left = raw.size();
    char chunk[1024];
    while (left > 0) {
        char *written = chunk;
        std::size_t room = sizeof(chunk);
        if (iconv(handle, &cursor, &left, &written, &room) != static_cast<std::size_t>(-1)) {
            out.append(chunk, static_cast<std::size_t>(written - chunk));
            continue;
        }
        out.append(chunk, static_cast<std::size_t>(written - chunk));
        if (errno == E2BIG)
            continue;
        if (errno != EILSEQ && errno != EINVAL)
            break;
        if (left < step)
            break;
        cursor += step;
        left -= step;
        out.push_back('?');
    }
    iconv_close(handle);
    return out;
}

}

std::string utf8_to_utf16le(const std::string &utf8) { return convert("UTF-8", "UTF-16LE", utf8, 1); }

std::string utf8_to_ansi(const std::string &utf8, unsigned int code_page) {
    const std::string target = code_page_name(code_page);
    return convert("UTF-8", target.c_str(), utf8, 1);
}

std::string utf16le_to_utf8(const std::string &raw) { return convert("UTF-16LE", "UTF-8", raw, 2); }

std::string ansi_to_utf8(const std::string &raw, unsigned int code_page) {
    const std::string source = code_page_name(code_page);
    return convert(source.c_str(), "UTF-8", raw, 1);
}

#endif

std::size_t cp932_prefix_bytes(const std::string &cp932, std::size_t limit) {
    std::size_t length = 0;
    while (length < cp932.size()) {
        const unsigned char byte = static_cast<unsigned char>(cp932[length]);
        const bool lead = (byte >= 0x81 && byte <= 0x9F) || (byte >= 0xE0 && byte <= 0xFC);
        const std::size_t char_bytes = lead ? 2 : 1;
        if (length + char_bytes > limit || length + char_bytes > cp932.size())
            break;
        length += char_bytes;
    }
    return length;
}

void put_fixed_text(ByteSink &out, const std::string &utf8, std::size_t limit, std::size_t field_size) {
    std::string code = utf8_to_ansi(utf8);
    if (code.size() > limit)
        code.resize(cp932_prefix_bytes(code, limit));
    out.bytes(code);
    if (code.size() < field_size)
        out.zeros(field_size - code.size());
}

}
}
