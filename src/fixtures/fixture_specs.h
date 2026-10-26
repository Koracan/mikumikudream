#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {

// 41 份配方退场后只剩 DSL 的写侧借用的这几件纯函数：它的 include 行不在这次改动的边界内，所以文件
// 与名字留着，内容只剩这些。
std::string sha256_hex(const std::vector<std::uint8_t> &data);

struct Counts {
    std::size_t vertices = 0, indices = 0, materials = 0, bones = 0, morphs = 0, frames = 0, rigid_bodies = 0,
                joints = 0, soft_bodies = 0;
};

Counts counts_of(const io::PmxFile &model);

io::VmdFile expected_vmd(const io::VmdFile &spec);

}
}
