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

}
