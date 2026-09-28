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

// VMD 的段，**按它们在写出的文件里的先后顺序**声明（序号即文件里的位置）。
//
// 为什么需要这个枚举（plan §21.4 第 8 条，真实 MMD v9.32 实测）：**一个非空的相机段会让 MMD
// 读不到它后面的段**（骨键在相机段**之前**，所以照常生效）—— 于是「没被读到」伪装成了「语义不同」。
// 因此样机必须按「待测通道」拆分，且**测某一段时它前面不许有别的非必需段**。
//
// 「段非空」= 段里的**键数 > 0**：那 4 字节的段计数两种写法都写着（实验里 cams=0 与 cams=3 都有
// 这个计数），唯一的差别是段里有没有键。自阴影段本工具不写出（恒为 0 键），故不列入。
enum class VmdSegment : int {
    kNone = -1,
    kBone = 0,
    kMorph = 1,
    kCamera = 2,
    kLight = 3,
    kIk = 4,
};

// 段的稳定名字（"bone" / "morph" / "camera" / "light" / "ik" / "none"）：manifest、README 与用例
// 都用这个名字，别用枚举的序号（序号只是文件里的位置）。
const char* segment_name(VmdSegment segment);

// 「非必需段」= 相机 / 光照：它们只要非空，就可能让 MMD 读不到其后的段。
bool is_optional_segment(VmdSegment segment);

// 文件里**排在** `segment` 之前的非必需段（测 `segment` 时它们必须为空）。
std::vector<VmdSegment> optional_segments_before(VmdSegment segment);

// 本份 VMD 里**实际含**哪些段（按文件顺序）。**从内容推出来，不手写** —— 手写清单会随内容漂移。
std::vector<VmdSegment> tracks_of(const io::VmdFile& vmd);

// plan §21.4 第 8 条的**可判定形式**：声明要测某段时，它前面不许有非空非必需段。
// 返回不满足的原因（空串 = 满足）。生成器据此拒绝产出被污染的样机，用例再独立断言一遍。
std::string channel_discipline_problem(VmdSegment measures, const std::vector<VmdSegment>& tracks);

// 一份 VMD 属于哪一类（**必须由 Fixture 显式声明**，用例据此断言，绝不靠文件名约定）。
//
// ★ 这是本次更正的要点（票 24 的后续）★：在 MMD 里，**相机动作与模型动作本来就是两个文件**
// —— 模型动作文件里**根本不该有相机帧**（「模型动作加相机帧无论如何都不合理」）。
// 所以昨天那条单变量对照（去掉相机段 MMD 才读到 IK 段）的正确解读不是「MMD 有个怪癖」，
// 而是**我们的样机生成器违反了 MMD 的用法约定**：MMD 在相机段处不再往后读是**符合约定**的行为。
// 两类各自的硬约束（vmd_class_problem 逐条判）：
//   * kModelMotion  ：有骨键/形态键；**不许**有相机段或光照段（那属于相机动作）；
//   * kCameraMotion ：有相机键；**不许**有骨键/形态键/IK 段（那属于模型动作）。
enum class VmdKind : int {
    kModelMotion = 0,
    kCameraMotion = 1,
};

const char* vmd_kind_name(VmdKind kind);

// 类的硬约束（内容侧）：返回违反的原因（空串 = 满足）。生成器据此类逐份检查、用例再独立断言。
std::string vmd_class_problem(VmdKind kind, const io::VmdFile& vmd);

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

    // ---- 段的声明（plan §21.4 第 8 条：一个文件里只放一个**待测通道**）----------------------------
    // 本份 VMD 是为了在**真实 MMD** 里测哪一段而存在的（kNone = 不专门测某段）。
    // 用例据此断言「被测段前面没有别的非必需段」—— **不靠文件名约定**；生成器也拿它对账内容。
    VmdSegment measures = VmdSegment::kNone;
    // 本份 VMD 属于哪一类（**显式声明**，用例据此断言类的硬约束，不靠文件名约定）：
    // 详见上面的 VmdKind。默认是「模型动作」= 绝大多数样机。
    VmdKind vmd_kind = VmdKind::kModelMotion;
    // 已知、**故意保留**的违规记账（负面教材，字节冻结）：写清违反了哪一条、为什么保留。
    // 只有历史样机能写它 —— tests/test_fixture_channel_discipline.py 把允许写它的文件钉死在清单上，
    // 新样机写了会当场红；生成器对它只在日志里告警（**没记账的**违规才当场失败）。
    std::string known_pollution;
};

std::vector<Fixture> make_fixtures();

}  // namespace fixtures
}  // namespace mmdm
