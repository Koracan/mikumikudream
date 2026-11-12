#include "operators_next/motion_files.h"

#include "io/vmd_reader.h"

namespace mmdm {
namespace operators {

MotionFileRead the_halves_a_motion_file_holds(const std::string &path, const ModelAsset *asset) {
    MotionFileRead read;
    const ModelAsset no_model;
    //   The file is read aside: one that cannot be read names its problem and hands back no half, so a caller never
    //   reads a partial file as a file that loaded.
    if (!load_motion_file(path, asset == nullptr ? no_model : *asset, read.motion, read.camera, nullptr,
                          read.problem)) {
        read.motion = Motion();
        read.camera = Motion();
    }
    return read;
}

}
}
