#pragma once

#include "core/json_writer.h"

#include <cmath>
#include <string>

namespace mmdm {
namespace fixtures {

//   The one second spelling of a number in this tree, and the only one: a mockup names the value that arrived, so a value
//   the shared spelling writes as 0 (JSON has no nan and no inf) is named here instead, because a diagnosis that says "it
//   is 0" about a file that held a nan names a value the file does not carry. The byte parser and the spec parser both read
//   files written elsewhere, so they are the two readers that need it.
inline std::string spelled_number(double value) {
    if (std::isfinite(value))
        return json::number(value);
    return std::isnan(value) ? "nan" : (value < 0.0 ? "-inf" : "inf");
}

}
}
