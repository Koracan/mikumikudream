module;

#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>
#include <cstdint>
#include <cstddef>
#include <iterator>

module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;
import mmdm.vmd;

namespace mmdm {
namespace operators {

MotionFileRead halves_a_motion_file_holds(const std::string &path, const ModelAsset *asset) {
    MotionFileRead read;
    const ModelAsset no_model;
    //   The file is read aside: one that cannot be read names its problem and hands back no half, so a caller never
    //   reads a partial file as a file that loaded.
    if (!load_motion_file(path, asset == nullptr ? no_model : *asset, read.motion, read.camera, &read.warnings,
                          read.problem)) {
        read.motion = Motion();
        read.camera = Motion();
    }
    return read;
}

}
}
