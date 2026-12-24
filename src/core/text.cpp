module;

#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>
#include <string>
#include <string_view>

module mmdm.text;

import mmdm.types;

namespace mmdm {
namespace json {
namespace {

struct StringSink {
    std::string &out;

    void push(char one) { out.push_back(one); }
    void append(const char *bytes, std::size_t count) { out.append(bytes, count); }
};

}

std::string quote(const std::string &value) {
    std::string out;
    out.reserve(value.size() + 2);
    StringSink sink{out};
    append_quoted(sink, value);
    return out;
}

std::string number(double value) {
    std::string out;
    StringSink sink{out};
    append_number(sink, value);
    return out;
}

std::string number(float value) { return number(static_cast<double>(value)); }

std::string integer(long long value) {
    std::string out;
    StringSink sink{out};
    append_integer(sink, value);
    return out;
}

}

namespace io {

std::string number_text(double value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    TextBuilder out;
    out.number(value.x);
    out.literal(", ");
    out.number(value.y);
    out.literal(", ");
    out.number(value.z);
    return out.take();
}

std::string quote(const std::string &text) { return TextBuilder().literal("'").literal(text).literal("'").take(); }

}
}
