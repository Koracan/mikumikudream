#pragma once

#include "core/scene.h"
#include "io/vmd_file.h"

#include <string>

namespace mmdm {

struct MotionLoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;
    double convert_ms = 0.0;
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

bool load_motion_file(const std::string &path, ModelInstance &model, Motion &camera_out, std::string &error,
                      MotionLoadStats *stats = nullptr, io::VmdFile *file_out = nullptr);

}
