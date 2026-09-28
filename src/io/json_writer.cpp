#include "io/json_writer.h"

#include <cmath>
#include <cstdio>
#include <cstdint>

namespace mmdm {
namespace json {
namespace {

void append_utf8(std::string& out, std::uint32_t code) {
    if (code <= 0x7F) {
        out.push_back(static_cast<char>(code));
    } else if (code <= 0x7FF) {
        out.push_back(static_cast<char>(0xC0 | (code >> 6)));
        out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
    } else if (code <= 0xFFFF) {
        out.push_back(static_cast<char>(0xE0 | (code >> 12)));
        out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
    } else {
        out.push_back(static_cast<char>(0xF0 | (code >> 18)));
        out.push_back(static_cast<char>(0x80 | ((code >> 12) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
    }
}

// 严格 UTF-8 解码：遇到非法序列时整个序列替换成一个 U+FFFD（与 Unicode 的「最大子部分」策略一致）。
void append_sanitized(std::string& out, const std::string& value) {
    const auto* bytes = reinterpret_cast<const unsigned char*>(value.data());
    const std::size_t size = value.size();
    std::size_t i = 0;
    while (i < size) {
        const unsigned char lead = bytes[i];
        if (lead < 0x80) {
            out.push_back(static_cast<char>(lead));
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
            append_utf8(out, 0xFFFD);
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
        // 拒绝过长编码、代理区与越界码位。
        if (ok && ((extra == 1 && code < 0x80) || (extra == 2 && code < 0x800) || (extra == 3 && code < 0x10000) ||
                   code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF))) {
            ok = false;
        }
        if (!ok) {
            append_utf8(out, 0xFFFD);
            i += 1;
            continue;
        }
        append_utf8(out, code);
        i += extra + 1;
    }
}

}  // namespace

std::string quote(const std::string& value) {
    std::string sanitized;
    sanitized.reserve(value.size());
    append_sanitized(sanitized, value);
    std::string out;
    out.reserve(sanitized.size() + 2);
    out.push_back('"');
    for (char raw : sanitized) {
        const unsigned char c = static_cast<unsigned char>(raw);
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (c < 0x20) {
                char buffer[8];
                std::snprintf(buffer, sizeof(buffer), "\\u%04x", c);
                out += buffer;
            } else {
                out.push_back(raw);
            }
            break;
        }
    }
    out.push_back('"');
    return out;
}

std::string number(double value) {
    if (!std::isfinite(value)) {
        return "0";   // JSON 没有 nan/inf
    }
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

std::string number(float value) {
    return number(static_cast<double>(value));
}

std::string integer(long long value) {
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%lld", value);
    return buffer;
}

}  // namespace json
}  // namespace mmdm
