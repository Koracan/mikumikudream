#pragma once

#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace mmdm {
namespace json {

//   A sink is anything a byte lands in: the string-returning writers below own a std::string, a text builder owns its
//   own buffer, and both go through one set of rules. An escape table or a number spelling copied into two places would
//   be two answers to "what does this value look like".
template <class Sink> void append_quoted(Sink &sink, std::string_view value);
template <class Sink> void append_integer(Sink &sink, long long value);
template <class Sink> void append_number(Sink &sink, double value);

std::string quote(const std::string &value);

// JSON has no nan or inf: a non-finite value is written as 0.

std::string number(double value);
std::string number(float value);
std::string integer(long long value);

namespace detail {

inline void append_a_code_point(auto &sink, std::uint32_t code) {
    if (code <= 0x7F) {
        sink.push(static_cast<char>(code));
    } else if (code <= 0x7FF) {
        sink.push(static_cast<char>(0xC0 | (code >> 6)));
        sink.push(static_cast<char>(0x80 | (code & 0x3F)));
    } else if (code <= 0xFFFF) {
        sink.push(static_cast<char>(0xE0 | (code >> 12)));
        sink.push(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
        sink.push(static_cast<char>(0x80 | (code & 0x3F)));
    } else {
        sink.push(static_cast<char>(0xF0 | (code >> 18)));
        sink.push(static_cast<char>(0x80 | ((code >> 12) & 0x3F)));
        sink.push(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
        sink.push(static_cast<char>(0x80 | (code & 0x3F)));
    }
}

inline void append_an_escape(auto &sink, unsigned char c) {
    switch (c) {
    case '"':
        sink.push('\\');
        sink.push('"');
        break;
    case '\\':
        sink.push('\\');
        sink.push('\\');
        break;
    case '\b':
        sink.push('\\');
        sink.push('b');
        break;
    case '\f':
        sink.push('\\');
        sink.push('f');
        break;
    case '\n':
        sink.push('\\');
        sink.push('n');
        break;
    case '\r':
        sink.push('\\');
        sink.push('r');
        break;
    case '\t':
        sink.push('\\');
        sink.push('t');
        break;
    default:
        if (c < 0x20) {
            static const char *const hex = "0123456789abcdef";
            sink.push('\\');
            sink.push('u');
            sink.push('0');
            sink.push('0');
            sink.push(hex[(c >> 4) & 0xF]);
            sink.push(hex[c & 0xF]);
        } else {
            sink.push(static_cast<char>(c));
        }
        break;
    }
}

}

//   One byte string as one JSON string: every byte that is not UTF-8 becomes U+FFFD and every byte the grammar reserves
//   is escaped, so a string read back is the byte string this layer was handed.
template <class Sink> void append_quoted(Sink &sink, std::string_view value) {
    sink.push('"');
    const auto *bytes = reinterpret_cast<const unsigned char *>(value.data());
    const std::size_t size = value.size();
    std::size_t i = 0;
    while (i < size) {
        const unsigned char lead = bytes[i];
        if (lead < 0x80) {
            //  A run of plain bytes goes in as one write: an identity, a path and a bone name are ASCII with nothing the
            //  grammar reserves, and a byte at a time would be the whole cost of writing them.
            if (lead >= 0x20 && lead != '"' && lead != '\\') {
                std::size_t run = i + 1;
                while (run < size) {
                    const unsigned char next = bytes[run];
                    if (next < 0x20 || next >= 0x80 || next == '"' || next == '\\')
                        break;
                    run += 1;
                }
                sink.append(reinterpret_cast<const char *>(bytes + i), run - i);
                i = run;
                continue;
            }
            detail::append_an_escape(sink, lead);
            i += 1;
            continue;
        }
        std::size_t extra = 0;
        std::uint32_t code = 0;
        if ((lead & 0xE0) == 0xC0) {
            extra = 1;
            code = lead & 0x1F;
        } else if ((lead & 0xF0) == 0xE0) {
            extra = 2;
            code = lead & 0x0F;
        } else if ((lead & 0xF8) == 0xF0) {
            extra = 3;
            code = lead & 0x07;
        } else {
            detail::append_a_code_point(sink, 0xFFFD);
            i += 1;
            continue;
        }
        bool ok = i + extra < size;
        for (std::size_t k = 1; ok && k <= extra; k++) {
            if ((bytes[i + k] & 0xC0) != 0x80) {
                ok = false;
            } else {
                code = (code << 6) | (bytes[i + k] & 0x3F);
            }
        }
        if (ok && ((extra == 1 && code < 0x80) || (extra == 2 && code < 0x800) || (extra == 3 && code < 0x10000) ||
                   code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF))) {
            ok = false;
        }
        if (!ok) {
            detail::append_a_code_point(sink, 0xFFFD);
            i += 1;
            continue;
        }
        detail::append_a_code_point(sink, code);
        i += extra + 1;
    }
    sink.push('"');
}

//   A whole number out of its own digits: the same bytes printf's %lld writes, without the temporary string every
//   caller of it used to make.
template <class Sink> void append_integer(Sink &sink, long long value) {
    static constexpr char kDecimalDigits[] = "0123456789";
    char digits[24];
    std::size_t at = sizeof(digits);
    const bool negative = value < 0;
    const unsigned long long magnitude =
        negative ? (~static_cast<unsigned long long>(value) + 1ULL) : static_cast<unsigned long long>(value);
    unsigned long long rest = magnitude;
    do {
        digits[--at] = kDecimalDigits[rest % 10ULL];
        rest /= 10ULL;
    } while (rest != 0);
    if (negative) {
        digits[--at] = '-';
    }
    sink.append(digits + at, sizeof(digits) - at);
}

template <class Sink> void append_number(Sink &sink, double value) {
    if (!std::isfinite(value)) {
        sink.push('0');
        return;
    }
    char buffer[64];
    const std::to_chars_result written =
        std::to_chars(buffer, buffer + sizeof(buffer), value, std::chars_format::general, 9);
    if (written.ec != std::errc()) {
        sink.push('0');
        return;
    }
    sink.append(buffer, static_cast<std::size_t>(written.ptr - buffer));
}

}
}
