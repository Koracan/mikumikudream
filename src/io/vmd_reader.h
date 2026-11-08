#pragma once

#include "core/model_asset.h"
#include "io/vmd_file.h"

#include <string>
#include <vector>

namespace mmdm {

struct MotionLoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;
    double convert_ms = 0.0;
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

//   The reader hands back the file's own shape: the motion it carried, the camera half of it, and the warnings the
//   file raised. What the model makes of it (which tracks match a bone or a morph) is read off the parsed asset.
bool load_motion_file(const std::string &path, const ModelAsset &asset, Motion &motion_out, Motion &camera_out,
                      std::vector<LoadWarning> *warnings, std::string &error, MotionLoadStats *stats = nullptr,
                      io::VmdFile *file_out = nullptr);

}
