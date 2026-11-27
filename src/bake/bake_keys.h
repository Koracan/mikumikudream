#pragma once

#include "core/key_types.h"
#include "core/math.h"
#include "io/vmd_file.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   One key a bake writes, in the space the product carries it in: the frame, the key-space pair, and the four curve
//   bytes a per-frame run of keys derives for itself.
struct BakedKey {
    FrameIndex frame = 0;
    Vec3 pos;
    Quat rot;
    io::VmdBezier curve[4];
};

//   The curve bytes a run of per-frame keys derives: the tangents of the three position channels and the one angle
//   channel, quantized to the bytes a VMD holds. The read side (motion_sampler, mmd_tools) quantizes them the same way.
void derive_dense_curves(std::vector<BakedKey> &keys);

void fill_bone_key(io::VmdBoneKey &key, const std::string &name, const BakedKey &source);

}
