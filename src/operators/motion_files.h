#pragma once

#include "core/model_asset.h"

#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The two halves a VMD carries, read apart: the bone, morph and controller keys one model takes, and the camera track
//   the scene takes. A file this call cannot read is a problem and no halves at all.
struct MotionFileRead {
    Motion motion;
    Motion camera;
    std::vector<LoadWarning> warnings;
    std::string problem;
};

//   The one road from a .vmd to those halves, so that both loaders read a file the same way: the asset is the one the
//   store parsed for the model the keys land on, and a call that loads the camera half has none to name.
MotionFileRead halves_a_motion_file_holds(const std::string &path, const ModelAsset *asset);

}
}
