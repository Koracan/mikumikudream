#pragma once

#include "io/text_builder.h"

#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The text a set of names is spelled as, and the two values a declaration that takes a switch spells beside it.
inline constexpr const char *kSwitchValues = "true,false";

inline void write_joined(io::TextBuilder &out, const std::vector<std::string> &names, std::string_view separator) {
    for (std::size_t at = 0; at < names.size(); at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

inline void write_joined(io::TextBuilder &out, const char *const *names, std::size_t count,
                         std::string_view separator) {
    for (std::size_t at = 0; at < count; at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

}
}
