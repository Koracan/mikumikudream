#include "gui/parameter_text.h"

#include <charconv>

namespace mmdm {
namespace gui {

std::string parameter_number_text(double value) {
    char buffer[64];
    const std::to_chars_result written = std::to_chars(buffer, buffer + sizeof(buffer), value);
    return std::string(buffer, written.ptr);
}

}
}
