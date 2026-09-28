// 样机规格（票 02）：由代码写死的极小模型 + 动作。
//
// 生成器（fixtures_operator.cpp）拿这些规格去写文件，再用独立字节校验器读回来比对。
#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {

// 清单里记的逻辑路径前缀（不随 --output-dir 变化），保证幂等与可入库。
extern const char* kLogicalPrefix;

std::string sha256_hex(const std::vector<std::uint8_t>& data);

struct Counts {
    std::size_t vertices = 0, indices = 0, materials = 0, bones = 0, morphs = 0, frames = 0,
                rigid_bodies = 0, joints = 0, soft_bodies = 0;
};

Counts counts_of(const io::PmxFile& model);

// VMD 的定长 15 字节 CP932 骨名：比对时的期望值要按同一规则截断。
std::string truncate_name(const std::string& utf8, std::size_t limit);
io::VmdFile expected_vmd(const io::VmdFile& spec);

struct Fixture {
    std::string id;        // 文件名主干：<id>.pmx / <id>.vmd / <id>.b.pmx
    std::string purpose;   // 用途（一句话），同时写进 PMX comment 与清单/README
    std::string serves;    // 服务哪几张票
    std::vector<std::string> notes;  // 需要让读侧知道的坑（如：骨名超 15 字节 → VMD 引用不到）
    io::PmxFile pmx;
    io::VmdFile vmd;
    // 只写动作、复用**已有样机的 PMX** 的条目（例如「同一 PMX 的 all-on / all-off 两份 VMD」）：
    // has_pmx=false 时不写 <id>.pmx，manifest 里也就只有那一份 VMD。
    bool has_pmx = true;
    bool has_vmd = true;
    bool has_second_pmx = false;
    io::PmxFile pmx_second;
};

std::vector<Fixture> make_fixtures();

}  // namespace fixtures
}  // namespace mmdm
