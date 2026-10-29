#pragma once

#include "core/scene.h"

#include <string>

namespace mmdm {

struct LoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;
    double convert_ms = 0.0;
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

bool load_model_file(const std::string &path, ModelInstance &out, std::string &error, LoadStats *stats = nullptr);

//   How many model files this process has parsed through the door above (a file parsed twice is two). It is
//   the count of the parse itself, so a cache that answers without parsing does not move it.
long long model_parses();

}
