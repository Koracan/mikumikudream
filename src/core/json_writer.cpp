#include "core/json_writer.h"

#include <cstddef>
#include <string>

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
}
