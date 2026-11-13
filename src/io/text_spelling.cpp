#include "io/text_spelling.h"

#include <cstdio>

namespace mmdm {
namespace io {

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

}
}
