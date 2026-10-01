#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {

extern const char* kLogicalPrefix;

std::string sha256_hex(const std::vector<std::uint8_t>& data);

struct Counts {
    std::size_t vertices = 0, indices = 0, materials = 0, bones = 0, morphs = 0, frames = 0,
                rigid_bodies = 0, joints = 0, soft_bodies = 0;
};

Counts counts_of(const io::PmxFile& model);

std::string truncate_name(const std::string& utf8, std::size_t limit);
io::VmdFile expected_vmd(const io::VmdFile& spec);

// 读不到它后面的段**（骨键在相机段**之前**，所以照常生效）—— 于是「没被读到」伪装成了「语义不同」。
// 因此样机必须按「待测通道」拆分，且**测某一段时它前面不许有别的非必需段**。
// 这个计数），唯一的差别是段里有没有键。自阴影段本工具不写出（恒为 0 键），故不列入。
enum class VmdSegment : int {
    kNone = -1,
    kBone = 0,
    kMorph = 1,
    kCamera = 2,
    kLight = 3,
    kIk = 4,
};

const char* segment_name(VmdSegment segment);

bool is_optional_segment(VmdSegment segment);

std::vector<VmdSegment> optional_segments_before(VmdSegment segment);

// 本份 VMD 里**实际含**哪些段（按文件顺序）。**从内容推出来，不手写** —— 手写清单会随内容漂移。
std::vector<VmdSegment> tracks_of(const io::VmdFile& vmd);

// 返回不满足的原因（空串 = 满足）。生成器据此拒绝产出被污染的样机，用例再独立断言一遍。
std::string channel_discipline_problem(VmdSegment measures, const std::vector<VmdSegment>& tracks);

// 一份 VMD 属于哪一类（**必须由 Fixture 显式声明**，用例据此断言，绝不靠文件名约定）。
// 而是**我们的样机生成器违反了 MMD 的用法约定**：MMD 在相机段处不再往后读是**符合约定**的行为。
//   * kModelMotion  ：有骨键/形态键；**不许**有相机段或光照段（那属于相机动作）；
//   * kCameraMotion ：有相机键；**不许**有骨键/形态键/IK 段（那属于模型动作）。
enum class VmdKind : int {
    kModelMotion = 0,
    kCameraMotion = 1,
};

const char* vmd_kind_name(VmdKind kind);

std::string vmd_class_problem(VmdKind kind, const io::VmdFile& vmd);

struct Fixture {
    std::string id;        // 文件名主干：<id>.pmx / <id>.vmd / <id>.b.pmx
    std::string purpose;   // 用途（一句话），同时写进 PMX comment 与清单/README
    std::string serves;    // 服务哪几条用例
    std::vector<std::string> notes;  // 需要让读侧知道的坑（如：骨名超 15 字节 → VMD 引用不到）
    io::PmxFile pmx;
    io::VmdFile vmd;
    bool has_pmx = true;
    bool has_vmd = true;
    bool has_second_pmx = false;
    io::PmxFile pmx_second;

    VmdSegment measures = VmdSegment::kNone;
    VmdKind vmd_kind = VmdKind::kModelMotion;
    // 新样机写了会当场红；生成器对它只在日志里告警（**没记账的**违规才当场失败）。
    std::string known_pollution;
};

std::vector<Fixture> make_fixtures();

}  // namespace fixtures
}  // namespace mmdm
