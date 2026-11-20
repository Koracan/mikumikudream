#include "io/text_spelling.h"

#include "io/json_writer.h"

namespace mmdm {
namespace io {

std::string number_text(double value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

}
}
