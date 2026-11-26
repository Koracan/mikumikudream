#include "io/text_spelling.h"

#include "core/json_writer.h"
#include "core/text_builder.h"

namespace mmdm {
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
