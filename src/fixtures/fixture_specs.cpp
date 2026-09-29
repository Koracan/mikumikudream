// 测试样机生成器（票 02，t02c）。
//
// 一条命令生成整套极小样机（PMX + VMD）、三份字段级畸变样本、manifest.json 与 README 表格。
// 生成后立刻用 src/fixtures/probe.cpp 的**独立字节校验器**读回逐字段比对 —— 票 03 之前没有生产
// 读取路径，这就是「能被读回」的替代证据。
//
// 样机都由代码写死（CONTEXT.md：测试样机），因此可以进仓库、可以随代码演进。
// 幂等 + 确定性：同一输入 → 逐位相同的输出（无时间戳、无随机数、无未初始化字节）。
#include "operators/registry.h"

#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"

namespace mmdm {
namespace fixtures {

// ---------------------------------------------------------------- 小工具

struct Sha256 {
    std::uint32_t h[8];
    std::uint64_t length = 0;
    std::uint8_t buffer[64];
    std::size_t buffer_size = 0;

    Sha256() {
        static const std::uint32_t init[8] = {0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
                                             0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u};
        for (int i = 0; i < 8; ++i) h[i] = init[i];
    }

    static std::uint32_t rotr(std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

    void block(const std::uint8_t* p) {
        static const std::uint32_t k[64] = {
            0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u,
            0xab1c5ed5u, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu,
            0x9bdc06a7u, 0xc19bf174u, 0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu,
            0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau, 0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
            0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu,
            0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u, 0xa2bfe8a1u, 0xa81a664bu,
            0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u, 0x19a4c116u,
            0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
            0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u,
            0xc67178f2u};
        std::uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = (std::uint32_t(p[4 * i]) << 24) | (std::uint32_t(p[4 * i + 1]) << 16) |
                   (std::uint32_t(p[4 * i + 2]) << 8) | std::uint32_t(p[4 * i + 3]);
        for (int i = 16; i < 64; ++i) {
            const std::uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const std::uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        std::uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; ++i) {
            const std::uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const std::uint32_t ch = (e & f) ^ ((~e) & g);
            const std::uint32_t t1 = hh + s1 + ch + k[i] + w[i];
            const std::uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const std::uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const std::uint32_t t2 = s0 + maj;
            hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }

    void update(const std::uint8_t* data, std::size_t n) {
        length += n;
        for (std::size_t i = 0; i < n; ++i) {
            buffer[buffer_size++] = data[i];
            if (buffer_size == 64) {
                block(buffer);
                buffer_size = 0;
            }
        }
    }

    std::string hex(const std::vector<std::uint8_t>& data) {
        update(data.data(), data.size());
        const std::uint64_t bits = length * 8;
        std::uint8_t pad[72] = {0x80};
        std::size_t pad_size = 1;
        while ((buffer_size + pad_size) % 64 != 56) ++pad_size;
        for (int i = 0; i < 8; ++i) pad[pad_size + std::size_t(i)] = std::uint8_t((bits >> (56 - 8 * i)) & 0xff);
        update(pad, pad_size + 8);
        std::string out;
        char buf[3];
        for (int i = 0; i < 8; ++i)
            for (int j = 0; j < 4; ++j) {
                std::snprintf(buf, sizeof(buf), "%02x", (h[i] >> (24 - 8 * j)) & 0xff);
                out += buf;
            }
        return out;
    }
};

std::string sha256_hex(const std::vector<std::uint8_t>& data) {
    Sha256 s;
    return s.hex(data);
}

// 清单里记的路径是**逻辑路径**（不随 --output-dir 变化），才能保证幂等 + 可入库。
const char* kLogicalPrefix = "assets/fixtures/";

// 形态/骨骼索引等计数：写进 manifest，票 03 拿它对账。（Counts 在 fixture_specs.h）
Counts counts_of(const io::PmxFile& m) {
    Counts c;
    c.vertices = m.vertices.size();
    c.indices = m.indices.size();
    c.materials = m.materials.size();
    c.bones = m.bones.size();
    c.morphs = m.morphs.size();
    c.frames = m.frames.size();
    c.rigid_bodies = m.rigid_bodies.size();
    c.joints = m.joints.size();
    c.soft_bodies = m.soft_bodies.size();
    return c;
}

// VMD 是定长 15 字节 CP932 骨名：比对时的期望值要按同一规则截断（写侧会截断并 warning）。
std::string truncate_name(const std::string& utf8, std::size_t limit) {
    const std::string code = io::utf8_to_ansi(utf8);
    if (code.size() <= limit) return utf8;
    return io::ansi_to_utf8(code.substr(0, io::cp932_prefix_bytes(code, limit)));
}

io::VmdFile expected_vmd(const io::VmdFile& spec) {
    io::VmdFile out = spec;
    out.model_name = truncate_name(out.model_name, 20);  // 模型名字段也是定长 20 字节
    for (io::VmdBoneKey& key : out.bone_keys) key.bone_name = truncate_name(key.bone_name, 15);
    for (io::VmdMorphKey& key : out.morph_keys) key.morph_name = truncate_name(key.morph_name, 15);
    for (io::VmdIkKey& key : out.ik_keys)
        for (io::VmdIkEnable& entry : key.ik_enables) entry.bone_name = truncate_name(entry.bone_name, 15);
    return out;
}

// ---------------------------------------------------------------- VMD 的段（plan §21.4 第 8 条）

const char* segment_name(VmdSegment segment) {
    switch (segment) {
        case VmdSegment::kBone: return "bone";
        case VmdSegment::kMorph: return "morph";
        case VmdSegment::kCamera: return "camera";
        case VmdSegment::kLight: return "light";
        case VmdSegment::kIk: return "ik";
        case VmdSegment::kNone: break;
    }
    return "none";
}

bool is_optional_segment(VmdSegment segment) {
    return segment == VmdSegment::kCamera || segment == VmdSegment::kLight;
}

// 段的先后顺序就是枚举的序号（见 fixture_specs.h）：文件里 bone → morph → camera → light → ik。
std::vector<VmdSegment> optional_segments_before(VmdSegment segment) {
    std::vector<VmdSegment> out;
    const std::vector<VmdSegment> order = {VmdSegment::kBone, VmdSegment::kMorph, VmdSegment::kCamera,
                                           VmdSegment::kLight, VmdSegment::kIk};
    for (VmdSegment candidate : order) {
        if (static_cast<int>(candidate) >= static_cast<int>(segment)) break;
        if (is_optional_segment(candidate)) out.push_back(candidate);
    }
    return out;
}

// 「段」= **非空**段（键数 > 0）：cams=0 与 cams=3 的文件都有那个 4 字节段计数，唯一的差别是段里
// 有没有键 —— 实验里翻转结论的正是这个差别。
std::vector<VmdSegment> tracks_of(const io::VmdFile& vmd) {
    std::vector<VmdSegment> out;
    if (!vmd.bone_keys.empty()) out.push_back(VmdSegment::kBone);
    if (!vmd.morph_keys.empty()) out.push_back(VmdSegment::kMorph);
    if (!vmd.camera_keys.empty()) out.push_back(VmdSegment::kCamera);
    if (!vmd.light_keys.empty()) out.push_back(VmdSegment::kLight);
    if (!vmd.ik_keys.empty()) out.push_back(VmdSegment::kIk);
    return out;
}

std::string channel_discipline_problem(VmdSegment measures, const std::vector<VmdSegment>& tracks) {
    if (measures == VmdSegment::kNone) return {};
    const std::string name = segment_name(measures);
    if (std::find(tracks.begin(), tracks.end(), measures) == tracks.end())
        return "声明测 " + name + " 段，但这份 VMD 里**没有**这个段（声明与内容不符）";
    std::string blocking;
    for (VmdSegment candidate : optional_segments_before(measures)) {
        if (std::find(tracks.begin(), tracks.end(), candidate) == tracks.end()) continue;
        if (!blocking.empty()) blocking += " / ";
        blocking += segment_name(candidate);
    }
    if (blocking.empty()) return {};
    return "声明测 " + name + " 段，但它前面有**非空的 " + blocking +
           " 段** —— plan §21.4 的实测因果：非空相机段会让真实 MMD 读不到它后面的段，"
           "于是「" + name + " 段没被读到」会伪装成「语义不同」";
}

const char* vmd_kind_name(VmdKind kind) {
    switch (kind) {
        case VmdKind::kModelMotion: return "model_motion";
        case VmdKind::kCameraMotion: return "camera_motion";
    }
    return "none";
}

// 类的硬约束（内容侧）。这是本次更正的**主判据**：模型动作里不许有相机/光照帧（那属于相机动作），
// 相机动作里不许有骨/形态/IK 段（那属于模型动作）。违反 = 生成器当场失败（除非登记在 known_pollution 里）。
std::string vmd_class_problem(VmdKind kind, const io::VmdFile& vmd) {
    const std::vector<VmdSegment> tracks = tracks_of(vmd);
    const auto has = [&tracks](VmdSegment segment) {
        return std::find(tracks.begin(), tracks.end(), segment) != tracks.end();
    };
    if (kind == VmdKind::kCameraMotion) {
        std::string model_channels;
        for (VmdSegment segment : {VmdSegment::kBone, VmdSegment::kMorph, VmdSegment::kIk}) {
            if (!has(segment)) continue;
            if (!model_channels.empty()) model_channels += " / ";
            model_channels += segment_name(segment);
        }
        if (!model_channels.empty())
            return "声明是**相机动作**，却带了模型通道 " + model_channels +
                   " 段 —— 相机动作与模型动作在 MMD 里是两个文件（模型动作里不该有相机帧，"
                   "相机动作里也不该有骨/形态/IK 段）";
        if (!has(VmdSegment::kCamera)) return "声明是**相机动作**，但一条相机键都没有（声明与内容不符）";
        return {};
    }
    std::string optional;
    for (VmdSegment segment : {VmdSegment::kCamera, VmdSegment::kLight}) {
        if (!has(segment)) continue;
        if (!optional.empty()) optional += " / ";
        optional += segment_name(segment);
    }
    if (!optional.empty())
        return "声明是**模型动作**，却带了 " + optional +
               " 段 —— MMD 的用法约定是相机动作**单独成文件**（模型动作加相机帧无论如何都不合理），"
               "而且 plan §21.4 实测：非空相机段会让 MMD 读不到它后面的段";
    if (!has(VmdSegment::kBone) && !has(VmdSegment::kMorph))
        return "声明是**模型动作**，但骨键与形态键都是空的（声明与内容不符）";
    return {};
}

namespace {

// 24 顶点的两环管子：够小（几十），又能覆盖 BDEF1/BDEF2/BDEF4。
void make_tube(io::PmxFile& model, int first_bone, int bone_count, float height) {
    const int segments = 12;
    for (int ring = 0; ring < 2; ++ring) {
        for (int i = 0; i < segments; ++i) {
            const double angle = 6.283185307179586 * double(i) / double(segments);
            const float x = float(0.2 * std::cos(angle));
            const float z = float(0.2 * std::sin(angle));
            io::PmxVertex v;
            v.position[0] = x;
            v.position[1] = ring == 0 ? height : 0.0f;
            v.position[2] = z;
            v.normal[0] = x * 5.0f;
            v.normal[2] = z * 5.0f;
            v.uv[0] = float(i) / float(segments);
            v.uv[1] = float(ring);
            for (int k = 0; k < model.setting.additional_uv; ++k)
                v.additional_uv.insert(v.additional_uv.end(), {0.1f * float(k + 1), 0.2f, 0.3f, 0.4f});
            const std::size_t n = model.vertices.size();
            const int bones = bone_count > 0 ? bone_count : 1;
            const int b0 = first_bone + int(n % std::size_t(bones));
            if (n % 3 == 0) {
                v.skinning.type = io::PmxSkinningType::BDef1;
                v.skinning.bone_index[0] = b0;
                v.skinning.bone_weight[0] = 1.0f;
            } else if (n % 3 == 1) {
                v.skinning.type = io::PmxSkinningType::BDef2;
                v.skinning.bone_index[0] = b0;
                v.skinning.bone_index[1] = first_bone + (b0 - first_bone + 1) % bones;
                v.skinning.bone_weight[0] = 0.75f;
                v.skinning.bone_weight[1] = 0.25f;
            } else {
                v.skinning.type = io::PmxSkinningType::BDef4;
                // 0.4 / 0.3 / 0.2 / 0.1 —— **权重和恰好 1**（票 02 返工：修前这里又给最后一个权重
                // 加了 0.1，和变成 1.1，于是静置姿态下 BDEF4 顶点被放大 1.1 倍，票 07b/11 的
                // 「静置蒙皮 == PMX 原始顶点」锚点断言在四个样机上一律差 0.1·|p|）。
                for (int k = 0; k < 4; ++k) {
                    v.skinning.bone_index[k] = first_bone + (b0 - first_bone + k) % bones;
                    v.skinning.bone_weight[k] = 0.4f - 0.1f * float(k);
                }
            }
            v.edge = 1.0f;
            model.vertices.push_back(v);
        }
    }
    for (int i = 0; i < segments; ++i) {
        const std::int32_t a = i;
        const std::int32_t b = (i + 1) % segments;
        model.indices.insert(model.indices.end(), {a, b, a + segments});
        model.indices.insert(model.indices.end(), {b, b + segments, a + segments});
    }
}

io::PmxBone make_bone(const std::string& name, const std::string& name_en, std::int32_t parent,
                      float x, float y, float z) {
    io::PmxBone bone;
    bone.name = name;
    bone.name_en = name_en;
    bone.parent_index = parent;
    bone.position[0] = x; bone.position[1] = y; bone.position[2] = z;
    bone.tail_offset[1] = 0.2f;
    bone.flags = io::pmx_bone_flag::kRotatable | io::pmx_bone_flag::kMovable | io::pmx_bone_flag::kVisible |
                 io::pmx_bone_flag::kControllable;
    return bone;
}

void add_material(io::PmxFile& model, const std::string& name, std::int32_t index_count) {
    io::PmxMaterial m;
    m.name = name;
    m.index_count = index_count;
    m.edge_size = 0.5f;
    model.materials.push_back(m);
}

// 表示枠：Root（骨 0）+ 可选的 表情 枠。**表情枠的元素数必须等于形态数** ——
// 真实模型（hutao 59/59、初音ミク 19/19、巡音ルカ 39/39）都是这样，MMD 也从这里建表情面板。
// 调用前必须已经把该模型的形态全部 push 进 model.morphs（本函数按 model.morphs 逐个登记）。
void add_root_frame(io::PmxFile& model, bool with_exp) {
    io::PmxFrame root;
    root.name = "Root";
    root.special_flag = 1;
    io::PmxFrameElement e;
    e.target = 0;
    e.index = 0;
    root.elements.push_back(e);
    model.frames.push_back(root);
    if (with_exp) {
        io::PmxFrame exp;
        exp.name = "表情";
        exp.special_flag = 1;
        for (std::size_t i = 0; i < model.morphs.size(); ++i) {
            io::PmxFrameElement me;
            me.target = 1;
            me.index = static_cast<std::int32_t>(i);
            exp.elements.push_back(me);
        }
        model.frames.push_back(exp);
    }
}

io::PmxMorphVertexOffset vtx_offset(std::int32_t index, float x, float y, float z) {
    io::PmxMorphVertexOffset o;
    o.vertex_index = index;
    o.offset[0] = x; o.offset[1] = y; o.offset[2] = z;
    return o;
}

// 每一份样机都必须带 >= 1 个形态 + 一个 表情 表示枠（票 02c）。
//
// 为什么：真实 MMD 9.32 对「一个形态都没有、也没有 表情 枠」的模型，会在「读完模型信息、
// 点确定」之后挂住几秒然后退出（在真实 MMD 上实测；mmd_tools 4.5.14 独立导出的同形状文件
// 一样崩）。三份真实模型无一例外都有形态，且第 2 个表示枠一定是 表情、元素数等于形态数。
// 这是**模型内容完整性**问题，不是编码问题：我们的字节在同一个位置上完全合法。
//
// 形态本身要有意义（不是为过 MMD 塞空壳）：把顶点 0 沿 +Y 抬 0.05、顶点 5 沿 -Y 压 0.05，
// 于是它同时是「顶点形态在真实 MMD 里怎么表现」的锚点。名字 10 字节 CP932，能被 VMD 引用。
constexpr float kFixtureMorphOffset = 0.05f;
const char* const kFixtureMorphName = "テスト押上";

void add_test_vertex_morph(io::PmxFile& model) {
    io::PmxMorph morph;
    morph.name = kFixtureMorphName;
    morph.name_en = "test-push";
    morph.category = io::PmxMorphCategory::Other;
    morph.type = io::PmxMorphType::Vertex;
    morph.vertex_offsets.push_back(vtx_offset(0, 0.0f, kFixtureMorphOffset, 0.0f));
    morph.vertex_offsets.push_back(vtx_offset(5, 0.0f, -kFixtureMorphOffset, 0.0f));
    model.morphs.push_back(morph);
}

// 形态 + 表情枠 的记账：所有样机共用一条 note，省得漏写。
const char* const kMorphNote =
    "票 02c：补了 1 个顶点形态 \"テスト押上\"（顶点 0 沿 +Y 抬 0.05、顶点 5 沿 -Y 压 0.05）"
    "与一个 表情 表示枠（元素数 == 形态数）。原因：真实 MMD 9.32 对「0 形态 + 只有 Root 一个"
    "表示枠」的模型会在模型信息对话框之后挂住几秒然后退出（真实 MMD 实测；mmd_tools 4.5.14 "
    "独立导出的同形状文件一样崩）。这是模型内容完整性问题，不是编码问题。";

// 真实贝塞尔：默认线性是 (20,20,107,107)，样机里要有非默认曲线（票 02 的验收项）。
io::VmdBezier curve(std::uint8_t x1, std::uint8_t y1, std::uint8_t x2, std::uint8_t y2) {
    io::VmdBezier c;
    c.x1 = x1; c.y1 = y1; c.x2 = x2; c.y2 = y2;
    return c;
}

io::VmdBoneKey bone_key(const std::string& name, std::uint32_t frame, float x, float y, float z) {
    io::VmdBoneKey key;
    key.bone_name = name;
    key.frame = frame;
    key.position[0] = x; key.position[1] = y; key.position[2] = z;
    return key;
}

// VMD 的骨名/IK 骨名字段匹配的是模型的**原名**（MMD / mmd_tools / 我们自己的求值都按原名对），
// 不是英语名。样机里必须用原名，否则动作看起来「没有动」而不是报错 —— 最糟的失败模式。
std::string original_bone_name(const io::PmxFile& model, const std::string& name_en) {
    for (const io::PmxBone& bone : model.bones) {
        if (bone.name_en == name_en) return bone.name;
    }
    return name_en;  // 兜底：找不到就把英语名原样用（测试会抓出来）
}

// 7 份历史样机（+ 票 16 那对 = 共 9 份）的相机轨是**已知违规**：模型动作文件里不该有相机帧
// （MMD 的用法约定；本次更正的要点）。它们的字节被 manifest 与**已入库的真值 provenance** 钉着，
// 重造会同时动 manifest 与 provenance ⇒ 本轮**登记而不重造**（取舍与清单见 assets/fixtures/README.md）。
const char* const kLegacyCameraViolation =
    "模型动作 VMD 里带了 3 键相机段：违反 MMD 的用法约定（相机动作该单独成文件），"
    "且 plan §21.4 实测证据显示：非空相机段会让 MMD 读不到它后面的段。"
    "字节被 manifest 与已入库的真值 provenance 钉着 ⇒ 登记为已知违规、本轮不重造"
    "（清单见 assets/fixtures/README.md）";

// 同上，但本份的 IK 段**就在相机段之后** ⇒ 真实 MMD 读不到它（票 19 的第一次 IK 对账就栽在这份上）。
std::string legacy_camera_violation_with_ik() {
    return std::string(kLegacyCameraViolation) + "；本份的 IK 段在相机段之后 ⇒ 真实 MMD 读不到它";
}

// 相机轨：帧号稀疏（0 / 中段 / 末帧）、位置与旋转都有变化、距离与视野角用非默认值
// （-40.0 / 45），6 条插值曲线不全是默认值 —— 这样读侧可以对相机段做**逐字段**断言，
// 而不是只数个数（票 03 的实测缺口：手上四份 VMD 的相机键数都是 0）。
void add_camera_track(io::VmdFile& vmd, std::uint32_t last_frame) {
    io::VmdCameraKey first;
    first.frame = 0;
    first.distance = -25.0f;
    first.position[0] = 0.0f;
    first.position[1] = 8.0f;
    first.position[2] = 0.0f;
    first.rotation[0] = 0.1f;
    first.rotation[1] = 0.0f;
    first.rotation[2] = 0.0f;
    first.fov_degrees = 30;
    for (int c = 0; c < 6; ++c) first.curve[c] = curve(20, 20, 107, 107);
    first.curve[io::kVmdCameraDistance] = curve(12, 44, 88, 100);
    vmd.camera_keys.push_back(first);

    const std::uint32_t mid = last_frame >= 2 ? last_frame / 2 : last_frame;
    io::VmdCameraKey middle;
    middle.frame = mid;
    middle.distance = -40.0f;  // 非默认距离
    middle.position[0] = 5.5f;
    middle.position[1] = 3.0f;
    middle.position[2] = -12.0f;
    middle.rotation[0] = 0.25f;
    middle.rotation[1] = 0.75f;
    middle.rotation[2] = -0.05f;
    middle.fov_degrees = 45;  // 非默认视野角
    // 相机插值块是 6 条曲线 x 4 字节（与骨骼的 64 字节滑动块结构不同）：这里让 5 条非默认。
    middle.curve[0] = curve(8, 12, 96, 100);
    middle.curve[1] = curve(30, 5, 118, 90);
    middle.curve[2] = curve(20, 20, 107, 107);
    middle.curve[3] = curve(64, 8, 95, 96);
    middle.curve[4] = curve(12, 44, 88, 100);
    middle.curve[5] = curve(100, 2, 8, 120);
    vmd.camera_keys.push_back(middle);

    io::VmdCameraKey last;
    last.frame = last_frame;
    last.distance = -18.5f;
    last.position[0] = -4.0f;
    last.position[1] = 1.5f;
    last.position[2] = 6.0f;
    last.rotation[0] = -0.15f;
    last.rotation[1] = -0.35f;
    last.rotation[2] = 0.05f;
    last.fov_degrees = 22;
    last.curve[0] = curve(20, 20, 107, 107);
    last.curve[1] = curve(20, 20, 107, 107);
    last.curve[2] = curve(40, 60, 60, 40);
    last.curve[3] = curve(20, 20, 107, 107);
    last.curve[4] = curve(126, 1, 1, 126);
    last.curve[5] = curve(20, 20, 107, 107);
    vmd.camera_keys.push_back(last);
}

// 每个样机都带一份动作：骨骼键 + IK 开关键（相机轨**默认不写**），覆盖 VMD 的几类字段。
//
// ★ 相机轨默认不写（票 24 的更正）★：在 MMD 里**相机动作与模型动作本来就是两个文件**，
// 模型动作文件里根本不该有相机帧。所以这个参数是**只为 7 份历史样机**（它们的字节被 manifest 与
// 已入库的真值 provenance 钉着，不能重造）留的；调用方传 true 时，那份样机必须在 Fixture 里
// 用 known_pollution 记账，否则生成器当场失败（见 vmd_class_problem）。**新样机不许传 true。**
io::VmdFile make_basic_motion(const std::string& model_name, const std::string& bone, std::uint32_t last_frame,
                              bool legacy_camera_violation = false) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    k0.curve[io::kVmdChannelX] = curve(20, 20, 107, 107);
    k0.curve[io::kVmdChannelY] = curve(64, 8, 95, 96);  // 自定义缓入缓出
    k0.curve[io::kVmdChannelZ] = curve(20, 20, 107, 107);
    k0.curve[io::kVmdChannelRotation] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    io::VmdBoneKey k1 = bone_key(bone, last_frame, 0.0f, -1.0f, 0.5f);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(std::uint8_t(30 + 5 * c), std::uint8_t(12 + 3 * c), 100, 100);
    k1.rotation[0] = 0.25881905f;
    k1.rotation[3] = 0.96592583f;
    vmd.bone_keys.push_back(k1);
    if (legacy_camera_violation) add_camera_track(vmd, last_frame);
    io::VmdIkKey ik;
    ik.frame = 0;
    ik.visible = true;
    io::VmdIkEnable enable;
    enable.bone_name = bone;
    enable.enabled = true;
    ik.ik_enables.push_back(enable);
    vmd.ik_keys.push_back(ik);
    io::VmdIkKey ik2 = ik;
    ik2.frame = last_frame;
    ik2.ik_enables[0].enabled = false;
    vmd.ik_keys.push_back(ik2);
    return vmd;
}

// 只有**平移**、没有旋转的动作（票 02 返工新增）。
//
// 为什么需要它：H1（票 08b）的「会停」判据算的是**相对根骨**的速度
// （report/h1.cpp：relative = |(p[f-1] - p[f]) + (root[f] - root[f-1])| * fps）。
// 由这条定义可以直接推出：末段里
//   相对速度 < 0.5  且  绝对速度峰值 > 0.5
// 只有在**整机（含地面）一起做刚体平移**时才可能同时成立 —— 任何"在世界里静止"的刚体，
// 它的相对速度恰好等于根骨速度，于是它自己就把相对速度顶到根骨速度上。
// 所以样机的"地面静止"只能是「相对骨架静止」，而这一点由构造保证：
//   地面骨的局部原点就是 (0,0,0) 且是 全ての親 的直接子骨 ⇒
//   ground_bone_world ≡ root_world（恒等式，不是物理的巧合）；
//   再加上动作**没有旋转分量**，地面刚体的世界变换 = root_world * 常量 ⇒ 平台永不倾斜。
// 修前的动作给 全ての親 既平移（0,-1,0.5）又旋转 30 度：平台一边下移一边侧倾，
// 落体滚下平台并一路自由落体（实测末段相对速度 18.8965、最大位移 7.6382），
// 「会停」判据正确地红了 —— 判据没错，样机错了。
io::VmdFile make_translation_motion(const std::string& model_name, const std::string& bone,
                                    std::uint32_t last_frame, float x, float y, float z,
                                    bool legacy_camera_violation = false) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);  // 旋转保持单位四元数
    // 插值曲线放在**段首那个键**上：0..last_frame 这一段用的是 k0 的插值（实测确认：把曲线写在
    // k1 上完全不起作用，轨迹是纯线性的）。
    // 三条平移通道都用默认（线性）曲线：整机从帧 0 起就是常量速度，末段才真的静下来。
    // （实测：把 Y 换成缓入 (64,8,95,96) 会让落体像砸在静止地面上一样弹起来，末段相对速度
    // 1.6~2.3，判据重新变红；缓入的落地穿透深度反而更大（0.195），但收敛没了。见 Comments。）
    for (int c = 0; c < 4; ++c) k0.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    io::VmdBoneKey k1 = bone_key(bone, last_frame, x, y, z);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(20, 20, 107, 107);
    // k1.rotation 保持单位四元数：整机平移，不旋转。
    vmd.bone_keys.push_back(k1);
    if (legacy_camera_violation) add_camera_track(vmd, last_frame);
    io::VmdIkKey ik;
    ik.frame = 0;
    ik.visible = true;
    io::VmdIkEnable enable;
    enable.bone_name = bone;
    enable.enabled = true;
    ik.ik_enables.push_back(enable);
    vmd.ik_keys.push_back(ik);
    io::VmdIkKey ik2 = ik;
    ik2.frame = last_frame;
    ik2.ik_enables[0].enabled = false;
    vmd.ik_keys.push_back(ik2);
    return vmd;
}

}  // namespace

// ---------------------------------------------------------------- 样机

// Fixture 定义在 fixture_specs.h（生成器与校验器共用同一个类型）。
Fixture make_single_body_drop() {
    Fixture f;
    f.id = "single-body-drop";
    // 措辞是刻意的（tech lead 裁定 + 票面 Comments ①）：地面**不是**"在世界系里静止"，而是
    // "与根骨刚性绑定、在**骨架参照系**内静止"。这两句话在物理上不是一回事，而这条区别恰好就是
    // 这个样机与 H1 的「会停」判据要表达的东西（判据是**相对根骨**的）。
    f.purpose = "单刚体下落：地面刚体（模式 0，随根骨刚性平移、在**骨架参照系**内静止）+ 1 动态刚体（模式 1）"
                "+ 物理骨骼，检验重力/落地/阻尼与固定步长推进；动作是整机竖直纯平移（向上 0.7 单位/秒，无旋转）";
    f.serves = "05,06";
    f.notes.push_back("口径先说清：地面**不是**“在世界系里静止”，而是“与根骨刚性绑定、在**骨架参照系**内静止” —— "
                      "H1 的「会停」判据本身就是相对根骨的，两者不是一回事；"
                      "这也是“世界里绝对静止的地面”与 H1 的那对断言不可能共存的原因。"
                      "这条静止是**构造**上的：地面骨是 全ての親 的直接子骨且局部原点为 (0,0,0)，"
                      "所以 ground_bone_world ≡ root_world 是恒等式（不是物理的巧合）；动作只有平移分量"
                      "（旋转是单位四元数），所以地面刚体的世界变换 = root_world * 常量，平台永不倾斜。"
                      "H1 的判据是**相对根骨**的：任何在世界里静止的刚体，其相对速度恰好等于根骨速度，"
                      "所以「地面在世界上绝对静止」与 H1 的"
                      "「相对末段速度 < 0.5 且绝对末段峰值 > 0.5」不可能同时成立 —— 整机必须一起平移。"
                      "实测（bake 0..30 + report）：末段相对速度 0.000723、绝对末段峰值 0.701074、最大位移 0.7、"
                      "最大穿透 0.0252、最长连续穿透 0 帧。");
    io::PmxFile& m = f.pmx;
    m.model_name = "単体落下";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("地面", "ground", 0, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("落下物", "faller", 0, 0.0f, 1.0f, 0.0f));
    make_tube(m, 2, 1, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠：表情枠的元素是按 model.morphs 逐个登记的。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    io::PmxRigidBody ground;
    ground.name = "地面";
    ground.name_en = "ground";
    ground.bone_index = 1;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = io::PmxShape::Box;
    ground.size[0] = 10.0f; ground.size[1] = 0.1f; ground.size[2] = 10.0f;
    ground.position[1] = -0.1f;
    ground.mass = 0.0f;
    ground.friction = 0.9f;
    ground.restitution = 0.0f;
    ground.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(ground);
    io::PmxRigidBody faller;
    faller.name = "落下物";
    faller.name_en = "faller";
    faller.bone_index = 2;  // 物理骨骼
    faller.group = 1;
    faller.mask = 0x0001;
    faller.shape = io::PmxShape::Sphere;
    faller.size[0] = 0.2f;
    faller.position[1] = 1.0f;
    faller.mass = 1.0f;
    faller.move_damping = 0.02f;
    faller.rotation_damping = 0.05f;
    faller.restitution = 0.3f;
    faller.friction = 0.5f;
    faller.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(faller);
    // 动作 = 整机**纯平移**，方向竖直**向上** 0.7 单位/30 帧（0.7 单位/秒，常量速度）。
    //
    // 修前是 make_basic_motion(...)：除了平移还带 30 度旋转，平台侧倾 + 持续下移，
    // 落体滚下平台后一路自由落体（实测末段相对速度 18.8965、最大位移 7.6382，H1 正确判红）。
    // 返工时试过的方向（同一 bake 0..30 + report，见票面 Comments 的实测表）：
    //   * 平移到 (0,-1,0.5) 带旋转：18.8965（原缺陷）；
    //   * 只去掉旋转、整机下移：末段相对速度 1.56，5 帧极限环 —— 平台一边下移一边"跑掉"，
    //     落体每帧丢接触再追上来；
    //   * 纯水平滑动：球先滑后滚，达到无滑动后摩擦力消失，永远停在 v_center = (2/7)·V_平台
    //     （实测比值 0.286），相对速度收敛不到阈值；
    //   * 竖直**向上**平移：地面朝落体走，接触始终受压，落体落上去就被托住，
    //     末段相对速度 0.0018（阈值 0.5）、绝对末段峰值 0.8016（阈值 0.5）—— 两个口径同时成立。
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_translation_motion(m.model_name, original_bone_name(m, "root"), 30, 0.0f, 0.7f, 0.0f,
                                   true);  // 历史相机轨（字节冻结）
    return f;
}

Fixture make_single_joint_pendulum() {
    Fixture f;
    f.id = "single-joint-pendulum";
    f.purpose = "单关节摆动：1 静态支点刚体（模式 0）+ 1 动态刚体（模式 1）+ 1 个 P2P 关节，"
                "检验关节约束与摆动周期（末端骨 先端 没有刚体，随宿主骨 棒 刚性跟随）";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前这份样机**没有静态支点**，两个动态刚体只用 P2P 互相钉住，"
                      "于是整条“摆”自由落体（150 帧后整体落到 y = -1207.9），摆不起来。"
                      "现在 支点 是一颗模式 0 的静态球刚体（质量 0，跟骨骼），"
                      "P2P 把 棒 的支点钉在它上面：单摆从 45 度静止释放，摆长 0.424264、"
                      "解析周期 2*pi*sqrt(I/(m*g*d)) ≈ 12.7 帧。");
    io::PmxFile& m = f.pmx;
    m.model_name = "単関節振り子";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.vertex_index_size = 2;  // 故意用 2 字节：覆盖索引宽度
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("支点", "pivot", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("棒", "rod", 1, 0.3f, 0.7f, 0.0f));
    m.bones.push_back(make_bone("先端", "tip", 2, 0.6f, 0.4f, 0.0f));
    make_tube(m, 2, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠：表情枠的元素是按 model.morphs 逐个登记的。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    // 静态支点：模式 0（跟随骨骼）+ 质量 0 ⇒ 一个不动的运动学球。没有它，"摆"只是被 P2P
    // 互相钉住的两个自由刚体（修前的形状），重力一来整条一起掉下去。
    io::PmxRigidBody pivot;
    pivot.name = "支点";
    pivot.name_en = "pivot";
    pivot.bone_index = 1;
    pivot.group = 0;
    pivot.mask = 0xffff;
    pivot.shape = io::PmxShape::Sphere;
    pivot.size[0] = 0.05f;
    pivot.position[1] = 1.0f;
    pivot.mass = 0.0f;
    pivot.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(pivot);
    io::PmxRigidBody rod;
    rod.name = "棒";
    rod.name_en = "rod";
    rod.bone_index = 2;
    rod.group = 1;
    rod.mask = 0x0003;
    rod.shape = io::PmxShape::Capsule;
    rod.size[0] = 0.05f;
    rod.size[1] = 0.2f;
    rod.position[0] = 0.3f;
    rod.position[1] = 0.7f;
    rod.rotation[2] = -0.7853981f;   // 摆线从支点指向 -45 度：从 45 度静止释放
    rod.mass = 1.0f;
    rod.move_damping = 0.01f;
    rod.rotation_damping = 0.02f;
    rod.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(rod);
    // 一个 P2P：把 棒 钉在静态支点上 —— 单摆。摆长 = |棒中心 - 支点| = 0.424264。
    io::PmxJoint joint;
    joint.name = "P2Pジョイント";
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;   // 关节在支点骨上（修前写在 (0.3, 1.0, 0)，离支点 0.3）
    m.joints.push_back(joint);
    // 历史相机轨：字节冻结（见 kLegacyCameraViolation），已在 Fixture 里登记为 known_pollution。
    f.known_pollution = kLegacyCameraViolation;
    // true = 保留历史样机的 3 键相机轨。
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "pivot"), 40, true);
    return f;
}

Fixture make_chain_hang() {
    Fixture f;
    f.id = "chain-hang";
    f.purpose = "链式下垂：1 静态锚 + 5 刚体用关节串起来（Hinge + 4 个 6DOF 弹簧），"
                "4 个弹簧的刚度给在竖直（受载）方向上，检验多关节链的下垂与收敛";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前 4 个 6DOF 弹簧的刚度 100 给在 **X 轴**上、旋转刚度 10 给在 X 上，"
                      "而载荷在竖直方向 ⇒ 竖直方向只剩 ±0.01 的平移限位硬撑，是物理上不可静态支撑的参数组合："
                      "实测粘滑极限环（末 60 帧平均速度 0.11、峰值 2.15 单位/帧，240 帧也不静止）。"
                      "现在刚度给在 Y 轴（20000，与合成的 chain-clean 同量级），平移限位放宽到 ±0.1，"
                      "角度方向刚度 100 让摆动衰减。");
    io::PmxFile& m = f.pmx;
    m.model_name = "鎖";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 2;  // 故意用 2 字节
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 2.0f, 0.0f));
    for (int i = 0; i < 5; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone("リンク" + index, "link" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    1.8f - 0.3f * float(i), 0.0f));
    }
    make_tube(m, 2, 5, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠：表情枠的元素是按 model.morphs 逐个登记的。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.name_en = "anchor";
    anchor.bone_index = 1;
    anchor.group = 0;
    anchor.mask = 0xffff;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 2.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 5; ++i) {
        io::PmxRigidBody link;
        link.name = "リンク" + std::to_string(i);
        link.name_en = "link" + std::to_string(i);
        link.bone_index = 2 + i;
        link.group = 1;
        link.mask = 0x0003;
        link.shape = io::PmxShape::Capsule;
        link.size[0] = 0.03f;
        link.size[1] = 0.15f;
        link.position[1] = 1.85f - 0.3f * float(i);
        link.mass = 0.1f;   // 与合成的 chain-clean 同量级：弹簧要能静态撑住这个载荷
        link.move_damping = 0.05f;
        link.rotation_damping = 0.05f;
        link.friction = 0.2f;
        link.restitution = 0.1f;
        link.mode = io::PmxPhysicsMode::Dynamic;
        m.rigid_bodies.push_back(link);
    }
    io::PmxJoint hinge;
    hinge.name = "ヒンジ";
    hinge.type = io::PmxJointType::Hinge;
    hinge.rigidbody_a = 0;
    hinge.rigidbody_b = 1;
    hinge.position[1] = 2.0f;
    m.joints.push_back(hinge);
    for (int i = 0; i < 4; ++i) {
        io::PmxJoint spring;
        spring.name = "スプリング" + std::to_string(i);
        spring.type = io::PmxJointType::Generic6DofSpring;
        spring.rigidbody_a = 1 + i;
        spring.rigidbody_b = 2 + i;
        spring.position[1] = 1.7f - 0.3f * float(i);
        // 载荷在**竖直方向**（轴 1 = Y）。票 02 返工：修前 spring_translation[0] = 100 给在 X 轴上，
        // 竖直方向只剩 ±0.01 的平移限位硬撑 —— 那是「物理上不可静态支撑」的参数组合：
        // 实测粘滑极限环（末 60 帧平均速度 0.11、峰值 2.15 单位/帧，永不静止）。
        // 现在刚度给在受载的 Y 轴上，限位放宽到 ±0.1 让链条能看出下垂；
        // 角度方向也给上刚度，让摆动会衰减。
        for (int axis = 0; axis < 3; ++axis) {
            spring.translation_limit_min[axis] = -0.05f;
            spring.translation_limit_max[axis] = 0.05f;
            spring.rotation_limit_min[axis] = -0.3f;
            spring.rotation_limit_max[axis] = 0.3f;
        }
        spring.spring_translation[0] = 0.0f;
        spring.spring_translation[1] = 20000.0f;   // 与合成的 chain-clean 同量级（静态可支撑）
        spring.spring_translation[2] = 0.0f;
        spring.spring_rotation[0] = 100.0f;
        spring.spring_rotation[1] = 100.0f;
        spring.spring_rotation[2] = 100.0f;
        m.joints.push_back(spring);
    }
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "anchor"), 60, true);  // 历史相机轨
    return f;
}

Fixture make_single_leg_ik() {
    Fixture f;
    f.id = "single-leg-ik";
    f.purpose = "单条腿 IK：髋/膝/足链 + IK 目标骨（左足ＩＫ）+ 膝的角度限制，IK 必须真的能收敛";
    f.serves = "04,06";
    io::PmxFile& m = f.pmx;
    m.model_name = "左脚ＩＫ";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("左足", "hip", 0, 0.5f, 0.75f, 0.0f));
    m.bones.push_back(make_bone("左ひざ", "knee", 1, 0.5f, 0.42f, 0.0f));
    m.bones.push_back(make_bone("左足首", "ankle", 2, 0.5f, 0.08f, 0.0f));
    m.bones.push_back(make_bone("左つま先", "toe", 3, 0.5f, 0.02f, 0.15f));
    io::PmxBone ik = make_bone("左足ＩＫ", "leg_ik", 0, 0.5f, 0.75f, 0.0f);  // IK 骨与髋同位置
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 3;  // 目标 = 左足首
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;  // 弧度
    io::PmxIkLink knee_link;
    knee_link.bone_index = 2;
    knee_link.angle_limit = true;
    knee_link.limit_min[0] = -3.1415927f;  // 规范：先最小
    knee_link.limit_min[1] = 0.0f;
    knee_link.limit_min[2] = 0.0f;
    knee_link.limit_max[0] = -0.0087f;
    knee_link.limit_max[1] = 0.0f;
    knee_link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(knee_link);
    io::PmxIkLink hip_link;
    hip_link.bone_index = 1;
    hip_link.angle_limit = false;
    ik.ik_links.push_back(hip_link);
    m.bones.push_back(ik);
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠：表情枠的元素是按 model.morphs 逐个登记的。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    // ---- 段的声明与污染记账（plan §21.4 第 8 条）--------------------------------------------------
    // 本份的存在理由是「IK 必须真的能收敛」（票 04/06 在我们自己的求值里），但它同时被拿去采过真实
    // MMD 的真值（票 19 的第一次 IK 对账）。它的 VMD 带 3 键相机段，而 IK 段在相机段**之后** ⇒
    // 真实 MMD **读不到**这份的 IK 段（plan §21.4 实测：只去掉相机段就翻成「遵守 IK-off」）。
    // 污染**显式记账**（不悄悄改掉：这份文件同时是「相机段存在」这一情形本身，是宝贵的负例）。
    f.measures = VmdSegment::kIk;
    f.known_pollution = legacy_camera_violation_with_ik() +
                        "（票 19 的第一次 IK 对账就栽在这份上）";
    f.notes.push_back("★ 污染记账（plan §21.4 实测）：本份的相机段（3 键）非空，而 IK 段在它**之后** ⇒ "
                      "真实 MMD 读不到本份的 IK 段（只去掉相机段就翻成「遵守 IK-off」）。"
                      "要判 IK 轨是否有效请用 ik-toggle-*-nocam.vmd（与它除相机段外逐字节相同）。");
    // 让 IK 真的动起来：把 IK 骨往下、往前拖（踝要跟着走）。
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "leg_ik"), 30, true);  // 历史相机轨
    vmd.bone_keys[1].position[0] = 0.1f;
    vmd.bone_keys[1].position[1] = -0.3f;
    vmd.bone_keys[1].position[2] = 0.25f;
    // 票 06 要写「帧 0 的 IK 关闭键」：这份样机就提供「帧 0 关 → 帧 15 开 → 帧 30 关」。
    std::vector<io::VmdIkKey> ik_keys;
    io::VmdIkKey off_at_zero = vmd.ik_keys[0];
    off_at_zero.frame = 0;
    off_at_zero.ik_enables[0].enabled = false;  // 帧 0：IK 关
    ik_keys.push_back(off_at_zero);
    io::VmdIkKey on_mid = off_at_zero;
    on_mid.frame = 15;
    on_mid.ik_enables[0].enabled = true;        // 帧 15：IK 开
    ik_keys.push_back(on_mid);
    io::VmdIkKey off_at_end = vmd.ik_keys[1];
    off_at_end.frame = 30;
    off_at_end.ik_enables[0].enabled = false;   // 帧 30：IK 关
    ik_keys.push_back(off_at_end);
    vmd.ik_keys = ik_keys;
    f.vmd = vmd;
    return f;
}

Fixture make_append_chain() {
    Fixture f;
    f.id = "append-chain";
    f.purpose = "付与/付与親链：4 根骨骼、旋转付与 + 位置付与、付与率不为 1（0.6 / 0.35），检验传播语义";
    f.serves = "04,06";
    io::PmxFile& m = f.pmx;
    m.model_name = "付与チェーン";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("親", "parent", 0, 0.0f, 0.5f, 0.0f));
    io::PmxBone rotate_child = make_bone("回転付与子", "rotate_child", 1, 0.0f, 1.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 1;  // 付与親
    rotate_child.append_weight = 0.6f;     // 付与率 != 1
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "move_child", 2, 0.0f, 1.5f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove | io::pmx_bone_flag::kAppendRotate;
    move_child.append_parent_index = 2;
    move_child.append_weight = 0.35f;
    m.bones.push_back(move_child);
    // 长名字骨：CP932 20 字节 > VMD 骨名上限 15 字节，而且第 15 字节正好落在「テスト」的「テ」
    // 中间 —— 这正是必须做**字符边界**截断的原因：按字节 resize(15) 会写出非法的半个汉字。
    const std::string long_name = "abcd日本語ですテスト";  // 4 + 6 + 4 + 6 = 20 字节
    m.bones.push_back(make_bone(long_name, "long_name", 3, 0.0f, 2.0f, 0.0f));
    {
        const std::size_t long_bytes = io::utf8_to_ansi(long_name).size();
        const std::size_t kept = io::cp932_prefix_bytes(io::utf8_to_ansi(long_name), 15);
        f.notes.push_back("骨骼原名 \"" + long_name + "\" 是 " + std::to_string(long_bytes) +
                          " 字节 CP932，超过 VMD 骨名字段的 15 字节上限：VMD 里只可能出现它的前 " +
                          std::to_string(kept) +
                          " 字节（字符边界截断，放不下的双字节字符整个丢掉），因此这根骨**无法被任何 VMD 引用**"
                          "（VMD 表达能力的真实限制，不是缺陷）。付与链的动作由原名 \"" +
                          original_bone_name(m, "parent") + "\" 承载。");
    }
    make_tube(m, 1, 4, 0.2f);  // 第 1..4 根骨骼可用（0 是 root）
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠：表情枠的元素是按 model.morphs 逐个登记的。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.known_pollution = kLegacyCameraViolation;
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "parent"), 20, true);  // 历史相机轨
    io::VmdBoneKey long_key = bone_key(long_name, 10, 0.0f, 0.2f, 0.0f);
    long_key.curve[io::kVmdChannelY] = curve(50, 30, 90, 70);
    vmd.bone_keys.push_back(long_key);
    f.vmd = vmd;
    return f;
}

Fixture make_collision_pair() {
    Fixture f;
    f.id = "collision-pair";
    f.purpose = "多模型碰撞对：两份 PMX + 一份动作；两个实例的方块在**出厂位置**就重叠（中心距 0.20、半宽 0.15），"
                "所以装进同一个物理世界就会立刻撞上";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前 B 的方块在 x = 1.0（与 A 相距 1.0）而两块都被关节锁住，"
                      "出厂位置碰不到；票 05 必须把 B 整体平移 -0.85 才撞得上。现在 B 的方块在 x = 0.20，"
                      "与 A 的方块重叠 0.10；B 的锥形关节帧也落在自己的方块中心上（修前缺 position，"
                      "关节世界位置是 (0,0,0)，方块会绕着模型原点摆下去）。");
    for (int which = 0; which < 2; ++which) {
        io::PmxFile& m = which == 0 ? f.pmx : f.pmx_second;
        const std::string suffix = which == 0 ? "a" : "b";
        m.model_name = which == 0 ? "衝突対A" : "衝突対B";
        m.model_name_en = f.id + "." + suffix;
        m.model_comment = "用途：" + f.purpose + "（这是 " + suffix + " 份）";
        m.setting.vertex_index_size = which == 0 ? 4 : 1;  // a 故意用 4 字节索引
        m.setting.rigidbody_index_size = which == 0 ? 2 : 1;
        m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
        m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 1.0f, 0.0f));
        m.bones.push_back(make_bone("ブロック", "block", 0, 0.0f, 0.3f, 0.0f));
        make_tube(m, 1, 2, 0.2f);
        m.textures.push_back("tex/fixture.png");
        add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
        // 形态必须先于表示枠：表情枠的元素是按 model.morphs 逐个登记的（票 02c 泛化）。
        m.morphs.push_back(io::PmxMorph{});
        m.morphs.back().name = "にっこり";
        m.morphs.back().category = io::PmxMorphCategory::Mouth;
        m.morphs.back().type = io::PmxMorphType::Vertex;
        m.morphs.back().vertex_offsets.push_back(vtx_offset(0, 0.0f, 0.05f, 0.0f));
        m.morphs.back().vertex_offsets.push_back(vtx_offset(5, 0.0f, -0.05f, 0.0f));
        add_root_frame(m, true);
        io::PmxRigidBody anchor;
        anchor.name = "アンカー";
        anchor.bone_index = 1;
        anchor.group = 0;
        anchor.mask = 0xffff;
        anchor.shape = io::PmxShape::Sphere;
        anchor.size[0] = 0.05f;
        anchor.position[1] = 1.0f;
        anchor.mass = 0.0f;
        anchor.mode = io::PmxPhysicsMode::Static;
        m.rigid_bodies.push_back(anchor);
        io::PmxRigidBody block;
        block.name = "ブロック";
        block.bone_index = 2;
        block.group = 1;
        block.mask = 0xffff;  // 两份模型都取 0xffff：能互相撞
        block.shape = io::PmxShape::Box;
        block.size[0] = 0.15f;
        block.size[1] = 0.15f;
        block.size[2] = 0.15f;
        // 票 02 返工：修前 B 的方块在 x = 1.0，与 A 的方块（x = 0）相距 1.0，而两块都被关节锁住
        // ⇒ 出厂位置永远碰不到（票 05 得把 B 整体平移 -0.85 才撞上）。现在两块在出厂位置就重叠
        // （半宽 0.15、中心距 0.20 ⇒ 重叠 0.10），跨实例碰撞在帧 0 就发生。
        block.position[0] = which == 0 ? 0.0f : 0.20f;
        block.position[1] = 0.3f;
        block.mass = 1.0f;
        block.move_damping = 0.02f;
        block.rotation_damping = 0.02f;
        block.restitution = 0.2f;
        block.friction = 0.4f;
        block.mode = which == 0 ? io::PmxPhysicsMode::DynamicWithBonePosition : io::PmxPhysicsMode::Dynamic;
        m.rigid_bodies.push_back(block);
        if (which == 0) {
            io::PmxJoint slider;
            slider.name = "スライダー";
            slider.type = io::PmxJointType::Slider;
            slider.rigidbody_a = 0;
            slider.rigidbody_b = 1;
            slider.translation_limit_min[0] = -0.5f;
            slider.translation_limit_max[0] = 0.5f;
            m.joints.push_back(slider);
            io::PmxJoint generic;
            generic.name = "6DOF";
            generic.type = io::PmxJointType::Generic6Dof;
            generic.rigidbody_a = 0;
            generic.rigidbody_b = 1;
            generic.rotation_limit_min[0] = -0.2f;
            generic.rotation_limit_max[0] = 0.2f;
            m.joints.push_back(generic);
        } else {
            io::PmxJoint cone;
            cone.name = "コーンツイスト";
            cone.type = io::PmxJointType::ConeTwist;
            cone.rigidbody_a = 0;
            cone.rigidbody_b = 1;
            // 关节帧落在方块自己的中心上：锥形关节只锁位置、放角度，所以 B 的方块挂得住
            // （修前这里没写 position ⇒ 关节世界位置是 (0,0,0)，方块绕模型原点摆下去，实测落到 y = -1.02）。
            cone.position[0] = 0.20f;
            cone.position[1] = 0.3f;
            cone.rotation_limit_max[0] = 0.3f;
            m.joints.push_back(cone);
        }
    }
    f.has_second_pmx = true;
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_basic_motion(f.pmx.model_name, original_bone_name(f.pmx, "root"), 30, true);  // 历史相机轨
    io::VmdMorphKey morph_key;
    morph_key.morph_name = "にっこり";
    morph_key.frame = 15;
    morph_key.weight = 0.5f;
    f.vmd.morph_keys.push_back(morph_key);
    return f;
}

Fixture make_pmx21_soft_body() {
    Fixture f;
    f.id = "pmx21-soft-body";
    f.purpose = "合法的 PMX 2.1：软体段 + Flip/Impulse 形态 + 2 个追加 UV；票 03 读到软体必须发明确警告";
    f.serves = "03,06";
    io::PmxFile& m = f.pmx;
    m.version = 2.1f;
    m.model_name = "軟体21";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.encoding = io::PmxEncoding::Utf8;  // 覆盖 UTF-8 编码分支
    m.setting.additional_uv = 2;
    m.setting.vertex_index_size = 2;
    m.setting.bone_index_size = 2;
    m.setting.morph_index_size = 2;
    m.setting.rigidbody_index_size = 2;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("布", "cloth", 0, 0.0f, 0.6f, 0.0f));
    make_tube(m, 1, 2, 0.3f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 表示枠放到两个形态都建好之后：表情枠的元素是按 model.morphs 逐个登记的（票 02c 泛化）。
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.bone_index = 1;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 1.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    io::PmxMorph flip;
    flip.name = "フリップ";
    flip.category = io::PmxMorphCategory::Other;
    flip.type = io::PmxMorphType::Flip;
    flip.flip_offsets.push_back(io::PmxMorphFlipOffset{0, 0.5f});  // 2.1 的 Flip
    m.morphs.push_back(flip);
    io::PmxMorph impulse;
    impulse.name = "インパルス";
    impulse.category = io::PmxMorphCategory::Other;
    impulse.type = io::PmxMorphType::Impulse;
    io::PmxMorphImpulseOffset offset;
    offset.rigidbody_index = 0;
    offset.local = false;
    offset.velocity[0] = 1.0f;
    offset.velocity[1] = 2.0f;
    offset.torque[1] = 0.5f;
    impulse.impulse_offsets.push_back(offset);  // 2.1 的 Impulse
    m.morphs.push_back(impulse);
    add_root_frame(m, true);  // Root + 表情（2 个元素 == 2 个形态）
    f.notes.push_back("票 02c：表情 表示枠的元素数补成 == 形态数（フリップ / インパルス 2 个）。"
                      "真实 MMD 9.32 对「0 形态 + 只有 Root 一个表示枠」的模型会在模型信息对话框"
                      "之后挂住几秒然后退出；2.1 本身仍然被 MMD 按版本拒绝（这份样机就是那个负例）。");
    io::PmxSoftBody soft;
    soft.name = "軟体";
    soft.name_en = "soft";
    soft.shape = 0;
    soft.material_index = 0;
    soft.group = 1;
    soft.mask = 0xffff;
    soft.flags = io::pmx_soft_body_flag::kBLnk | io::pmx_soft_body_flag::kCluster |
                 io::pmx_soft_body_flag::kLink;
    soft.blink_distance = 1;
    soft.cluster_count = 3;
    soft.total_mass = 1.0f;
    soft.collision_margin = 0.01f;
    soft.aero_model = 0;
    soft.vcf = 1.0f;
    soft.dp = 0.5f;
    soft.dg = 0.5f;
    soft.lf = 0.0f;
    soft.pr = 0.0f;
    soft.vc = 1.0f;
    soft.df = 0.2f;
    soft.mt = 0.0f;
    soft.chr = 1.0f;
    soft.khr = 0.5f;
    soft.shr = 0.3f;
    soft.ahr = 0.5f;
    soft.srhr_cl = 0.5f;
    soft.skhr_cl = 1.0f;
    soft.sshr_cl = 0.5f;
    soft.sr_splt_cl = 0.5f;
    soft.sk_splt_cl = 0.5f;
    soft.ss_splt_cl = 0.5f;
    soft.v_it = 0;
    soft.p_it = 1;
    soft.d_it = 0;
    soft.c_it = 0;
    soft.lst = 1.0f;
    soft.ast = 1.0f;
    soft.vst = 1.0f;
    soft.anchors.push_back(io::PmxSoftBodyAnchor{0, 0, true});
    soft.anchors.push_back(io::PmxSoftBodyAnchor{0, 5, false});
    soft.pinned_vertices.push_back(0);
    soft.pinned_vertices.push_back(1);
    m.soft_bodies.push_back(soft);
    f.known_pollution = kLegacyCameraViolation;
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "cloth"), 30, true);  // 历史相机轨
    io::VmdMorphKey morph_key;
    morph_key.morph_name = "フリップ";
    morph_key.frame = 10;
    morph_key.weight = 1.0f;
    vmd.morph_keys.push_back(morph_key);
    f.vmd = vmd;
    return f;
}

// ============================================================================================
// 下一轮真值采集用的样机（票 C3 / C5 / 14 / 16 的资源准备）
//
// 这些条目**追加在末尾**：make_malformed() 用 fixtures[3] / fixtures[6] 定位 single-leg-ik 与
// pmx21-soft-body 的字节，所以新条目绝不能插到它们前面（否则畸变样本的 observed 字符串会变，
// 而那是被 manifest 钉住的）。
//
// 共同纪律：
//   * 每一份都带 >= 1 个形态 + 一个 表情 表示枠（plan §20：真实 MMD 9.32 的硬要求）；
//   * 新样机的 VMD **不带**相机轨、也**不带** IK 轨 —— 真实 MMD 产出的 tok.vmd 的 IK 段是 0 帧，
//     而旧样机给「被动画的骨」顺手写的 IK 轨是惰性的（票 19 已记账，属于将来要清理的）；
//     新样机不重复那个形状；唯一需要 IK 轨的是票 16 的两份 ik-toggle-*；
//   * 动作**逐帧稠密**（见 make_dense_* 的注释）：让插值不参与求值，判别力落在语义上。
// ============================================================================================

namespace {

// 逐帧稠密平移动作：第 f 帧的平移 = step * f（f = 0..last_frame），旋转保持单位四元数。
// 为什么**逐帧**都要有键：MMD 与我们的插值只在「两个键之间」分歧（plan §17 里 saba 的有效条件
// 就是「插值不参与求值」）。每一帧都落在键上时插值根本不参与 ⇒ 几种实现之间的差别只剩
// 「付与 / 物理 / 蒙皮语义」本身，采到的真值才有判决力。
io::VmdFile make_dense_translation_motion(const std::string& model_name, const std::string& bone,
                                          std::uint32_t last_frame, float sx, float sy, float sz) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        io::VmdBoneKey key = bone_key(bone, frame, sx * float(frame), sy * float(frame), sz * float(frame));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

// 逐帧稠密旋转动作：绕 Z 轴，第 f 帧的角度 = degrees_per_frame * f（角度制）。
io::VmdFile make_dense_z_rotation_motion(const std::string& model_name, const std::string& bone,
                                         std::uint32_t last_frame, float degrees_per_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const float half = 3.14159265358979323846f / 180.0f * degrees_per_frame * float(frame) * 0.5f;
        io::VmdBoneKey key = bone_key(bone, frame, 0.0f, 0.0f, 0.0f);
        key.rotation[2] = std::sin(half);
        key.rotation[3] = std::cos(half);
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

// 单摆两个变体共用的 PMX：同一组骨 / 刚体 / 顶点 / 形态 / 表示枠，
// 唯一差别是**有没有那个 P2P 关节**（由调用方决定）。
//
// 与既有的 single-joint-pendulum 相比刻意改了两件事 —— 那正是缺口 5 要分离的变量：
//   1. **静置支点**：既有样机的动作在动 支点（帧 40 平移 (0,-1,0.5) 且旋转 30°），
//      于是「锚点在动」与「摆有没有摆起来」混在一起；本样机的 支点 只有帧 0 一个单位键。
//   2. **初始角已知且极端**：棒 的静置原点在 (0.5, 1.0, 0)、支点在 (0, 1.0, 0) ⇒
//      摆臂**正好水平**（离重力方向 90°），刚体胶囊也绕 Z 转 -90° 与摆臂同向。
//      重力矩因此取到最大：若 MMD 在这条链上推进物理，它**必然**要在前几帧甩起来；
//      若真值仍只有几度，那就是「这条链在 MMD 里没有被推进」的直接证据。
io::PmxFile make_pendulum_model(const std::string& purpose) {
    io::PmxFile m;
    m.model_name = "振子90";
    m.model_comment = "用途：" + purpose;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("支点", "pivot", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("棒", "rod", 1, 0.5f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("先端", "tip", 2, 1.0f, 1.0f, 0.0f));
    make_tube(m, 2, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);   // 先建形态，再建表示枠（表情枠的元素按 model.morphs 逐个登记）
    add_root_frame(m, true);
    io::PmxRigidBody pivot;
    pivot.name = "支点";
    pivot.name_en = "pivot";
    pivot.bone_index = 1;
    pivot.group = 0;
    pivot.mask = 0xffff;
    pivot.shape = io::PmxShape::Sphere;
    pivot.size[0] = 0.05f;
    pivot.position[1] = 1.0f;
    pivot.mass = 0.0f;
    pivot.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(pivot);
    io::PmxRigidBody rod;
    rod.name = "棒";
    rod.name_en = "rod";
    rod.bone_index = 2;
    rod.group = 1;
    rod.mask = 0x0003;
    rod.shape = io::PmxShape::Capsule;
    rod.size[0] = 0.05f;
    rod.size[1] = 0.25f;
    rod.position[0] = 0.5f;          // 与棒骨同点：摆臂水平（离重力方向正好 90°）
    rod.position[1] = 1.0f;
    rod.rotation[2] = -1.5707963f;   // 胶囊轴转到 +X，与摆臂同向
    rod.mass = 1.0f;
    rod.move_damping = 0.01f;
    rod.rotation_damping = 0.02f;
    rod.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(rod);
    return m;
}

// 单摆的动件：支点在帧 0 有一个单位键（= 静置），棒在帧 0 有一个单位键（把初始姿态写下来）。
// 每根骨只有帧 0 一个键 ⇒ 全程常量，插值不参与。
io::VmdFile make_pendulum_motion(const std::string& model_name, const std::string& pivot,
                                 const std::string& rod) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey hold = bone_key(rod, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) hold.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(hold);
    io::VmdBoneKey still = bone_key(pivot, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) still.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(still);
    return vmd;
}

}  // namespace

// ---- 缺口 1 / 票 C3：移動付与（平移付与）的语义 ---------------------------------------------
//
// 判什么：付与子1（率 1.0）与 付与子2（率 0.5）的**世界位置**随帧怎么走。
//   * 若 MMD 把付与親的**动画平移**传下去 ⇒ 子1 与付与親同步平移（子2 走一半）；
//   * 若只传「骨骼形态带来的变化」（= 我们现在的实现：付与平移的源取
//     base_translate - initial_translate，见 src/eval/skeleton_evaluator.cpp 的 apply_append）
//     ⇒ 三根无键的骨全程不动。
// 变量隔离：子1 / 子2 **只开** kAppendMove（0x0200），**不开** kAppendRotate（0x0100），
// 而付与親的旋转全程是单位四元数 —— 所以任何位移都只能来自平移付与。
// 対照 骨与子1 位置左右对称、但**没有**付与标记：它必须全程不动（样机内部的负控）。
Fixture make_append_translate() {
    Fixture f;
    f.id = "append-translate";
    f.purpose = "移動付与（平移付与）语义：付与親 有**逐帧 VMD 平移**（每帧 +0.3 X）、付与子 完全没有键；"
                "付与率 1.0 / 0.5 各一根，另加一根无付与标记的对照骨；判定「父骨的动画平移是否被传给付与子」";
    f.serves = "C3";
    f.notes.push_back("★ 判什么：付与子1（率 1.0）与 付与子2（率 0.5）的**世界平移**。"
                      "MMD 若把付与親的动画平移传下去，子1 会与付与親同步位移、子2 走一半；"
                      "若只传「骨骼形态带来的变化」（= 我们现在 apply_append 的实现），"
                      "三根无键的骨全程不动 ⇒ 两种口径零位移、可直接分辨。");
    f.notes.push_back("变量隔离：子1/子2 只开 移動付与（0x0200）、**不开** 回転付与（0x0100），"
                      "付与親的旋转全程为单位四元数；因此观测到的位移只能来自平移付与。"
                      "対照 骨与子1 左右对称但没有付与标记，是**样机内部负控**（必须全程不动）。");
    f.notes.push_back("动作是逐帧稠密键（0..30，每帧 +0.3 X）⇒ 插值不参与求值，"
                      "saba 在这份动作上仍是有效 oracle（plan §17 的有效条件）。本样机**不含**刚体/关节。");
    io::PmxFile& m = f.pmx;
    m.model_name = "移動付与";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("付与親", "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone child_full = make_bone("移動付与子1", "append_child_1", 0, 1.0f, 1.0f, 0.0f);
    child_full.flags |= io::pmx_bone_flag::kAppendMove;   // 只开 移動付与
    child_full.append_parent_index = 1;
    child_full.append_weight = 1.0f;
    m.bones.push_back(child_full);
    io::PmxBone child_half = make_bone("移動付与子2", "append_child_05", 0, 2.0f, 1.0f, 0.0f);
    child_half.flags |= io::pmx_bone_flag::kAppendMove;
    child_half.append_parent_index = 1;
    child_half.append_weight = 0.5f;
    m.bones.push_back(child_half);
    m.bones.push_back(make_bone("対照", "control", 0, 1.0f, 0.5f, 0.0f));  // 无付与标记
    make_tube(m, 1, 4, 0.2f);   // 顶点蒙在 1..4 上：付与子上的顶点也会跟着走
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.vmd = make_dense_translation_motion(m.model_name, original_bone_name(m, "append_parent"), 30, 0.3f,
                                          0.0f, 0.0f);
    return f;
}

// ---- 票 39：付与子**自己带非单位动画键**（旋转支 + 平移支）---------------------------------------
//
// 为什么需要（票 19 的 §R3 与它后来的穷尽扫描）：13 份旧样机里只有 2 份有付与子，而**那两处的付与子
// 都是 0 条键**（append-chain 的 回転付与子/移動付与子、append-translate 的 移動付与子1/2 在配套动作里
// 一条键都没有）⇒「付与子的**期望值非单位**」这条用例在 tracked 样机里**一直没有载体**，今天只能由
// 测试**临时自造 VMD**（临时文件：评审看不见、没有 sha 记账）。票 38（付与**平移**的键空间缺口）
// 同样需要这个形状，而 append-translate.pmx 的付与子也都没有键。
//
// 本份的形状（人打开就懂）：
//   * 付与親 在帧 20 转了 **30°x**、并平移到 **+0.5x**；
//   * 回転付与子（**只开** 回転付与 0x0100，率 **0.6**）**自己也转了**：帧 20 = **45°y**
//     —— 与父骨的键**不同**（同一帧、不同的值）；
//   * 移動付与子（**只开** 移動付与 0x0200，率 **0.5**）**自己也走了**：帧 20 的平移 = (0, 0, 0.25)；
//   * 対照（**没有**付与标记）与 回転付与子 **逐键相同** ⇒ 样机内部的负控：两者只差那一个付与标记。
// 两支**各自只开一个付与位**（沿用 append-translate.pmx 的隔离纪律）⇒ 观测到的变化只能来自那一支。
//
// IK 骨 **0 根**（本份**不**牵票 37 的 IK 拒绝路径）；动作里 **0 个相机键**（通道纪律，plan §21.4）。
// 键是**稀疏**的（帧 0 / 20）⇒ 插值本身不在这份样机的主张里；本份**不**用于任何「跨软件所见即所得」
// 的验收（适用域见 assets/fixtures/README.md 与 docs/gui-motion-editing-fixtures.md）。
Fixture make_append_keys() {
    Fixture f;
    f.id = "append-keys";
    f.purpose = "付与子自带**非单位动画键**：付与親 帧 20 转 30°x 且平移到 +0.5x；回転付与子（率 0.6）"
                "自己的键 = 45°y、移動付与子（率 0.5）自己的键 = 平移 (0,0,0.25) —— 父骨与子骨的键不同；"
                "另加一根与回転付与子逐键相同、但**没有**付与标记的 対照 骨（样机内部负控）";
    f.serves = "19,38,39";
    f.notes.push_back("★ 判什么：**付与子自己的键非单位**，而且它与付与親的键**不同**。旧样机的付与子"
                      "（append-chain / append-translate）都是 0 条键 ⇒「付与子的期望值非单位」这条用例"
                      "在 tracked 样机里一直没有载体，只能靠测试临时自造 VMD（评审看不见、没有 sha 记账）。"
                      "判据见 tests/test_39_append_fixture_shape.py（键值非单位 / 付与率非 0 / 父骨与子骨的"
                      "键不同 / IK 骨数 = 0），反证是「把子骨的键改成单位」与「把付与率改成 0」。");
    f.notes.push_back("变量隔离：回転付与子 **只开** 回転付与（0x0100）、移動付与子 **只开** 移動付与（0x0200）"
                      "—— 两支各自只有一个付与位 ⇒ 观测到的变化只能来自那一支。"
                      "対照 与 回転付与子 **逐键相同**、只有模型里那份付与标记不同，是**样机内部负控**。");
    f.notes.push_back("IK 骨 0 根（本份不牵票 37 的 IK 拒绝路径）；模型动作里 0 个相机键（通道纪律）。"
                      "键在帧 0 / 20 上，**稀疏** —— 本份不是为真实 MMD 采集造的。");
    f.notes.push_back("★ 适用域：本份是为**编辑/求值管线**的结构用例造的，**不**用于任何「跨软件所见即"
                      "所得」的验收（不拿它去和真实 MMD / 外部工具的渲染或姿态做逐帧一致性的判定）。");
    io::PmxFile& m = f.pmx;
    m.model_name = "付与鍵";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("付与親", "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone rotate_child = make_bone("回転付与子", "append_rotate_child", 1, 0.0f, 2.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;   // 只开 回転付与
    rotate_child.append_parent_index = 1;                     // 付与親
    rotate_child.append_weight = 0.6f;                        // 付与率 != 0（也 != 1）
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "append_move_child", 1, 0.6f, 1.6f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove;       // 只开 移動付与
    move_child.append_parent_index = 1;
    move_child.append_weight = 0.5f;
    m.bones.push_back(move_child);
    // 内部负控：与 回転付与子 逐键相同，唯独**没有**付与标记。
    m.bones.push_back(make_bone("対照", "control", 1, -0.6f, 1.6f, 0.0f));
    make_tube(m, 1, 4, 0.2f);   // 顶点蒙在 1..4 上：付与子上的顶点也会跟着动
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);

    // 期望值从**规范**来：VMD 的旋转就是一个单位四元数，把 30° 绕 X / 45° 绕 Y 按
    // q = (sin(θ/2)·轴, cos(θ/2)) 写出来 —— 不抄任何实现里的数。
    const float rot30x = 0.25881905f;   // sin(15°)
    const float cos30x = 0.96592583f;   // cos(15°)
    const float rot45y = 0.38268343f;   // sin(22.5°)
    const float cos45y = 0.92387953f;   // cos(22.5°)
    const std::uint32_t last = 20;

    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    // 付与親：帧 20 转 30°x，并且平移到 +0.5x（父骨既转了也走了）。
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_parent"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey parent_end = bone_key(original_bone_name(m, "append_parent"), last, 0.5f, 0.0f, 0.0f);
    parent_end.rotation[0] = rot30x;
    parent_end.rotation[3] = cos30x;
    vmd.bone_keys.push_back(parent_end);
    // 回転付与子：**自己**在帧 20 转 45°y（与父骨在同一帧、值不同）。
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_rotate_child"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey rotate_end = bone_key(original_bone_name(m, "append_rotate_child"), last, 0.0f, 0.0f, 0.0f);
    rotate_end.rotation[1] = rot45y;
    rotate_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(rotate_end);
    // 移動付与子：**自己**在帧 20 平移到 (0, 0, 0.25)；旋转全程单位（平移支的隔离）。
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), 0, 0.0f, 0.0f, 0.0f));
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), last, 0.0f, 0.0f, 0.25f));
    // 対照：与 回転付与子 **逐键相同**（唯一差别在模型里 —— 它没有付与标记）。
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "control"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey control_end = bone_key(original_bone_name(m, "control"), last, 0.0f, 0.0f, 0.0f);
    control_end.rotation[1] = rot45y;
    control_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(control_end);
    f.vmd = vmd;
    return f;
}

// ---- 缺口 2 / 票 16 + 通道纪律（plan §21.4 第 8 条）：all-on / all-off 两份 VMD（唯一差别是 IK 轨） --
//
// 真值曾经显示「MMD 每帧都解 IK，不理会 VMD 的 IK 开关轨」（single-leg-ik 的真值：帧 0..14 与帧 30
// 我们写着 enabled=0，MMD 仍然在解）。要分清「MMD 忽略该轨」与「我们读/写侧有问题」，需要两份
// **除 IK 轨外逐字节相同**的 VMD。做法：复用 single-leg-ik.pmx，只把 IK 段的 enabled 全改 0/全改 1。
//
// **但** plan §21.4 的实测把上面那个观测的根因定死了：**非空的相机段让 MMD 读不到它后面的段**
// （`ikoff-nocam` 与 `ik-toggle-off` 只差那 3 键相机段，结果就从「照解 IK」翻成「遵守 IK-off」）。
// 所以这一族按两个档给，**一个文件里只放一个待测通道**：
//   * `ik-toggle-on/off.vmd`       —— **带**相机段（3 键）。保留不动（字节冻结）：它们是「相机段存在」
//     这一情形**本身**，是宝贵的负例，也是「混装通道会把『没被读到』伪装成『语义不同』」的物证；
//   * `ik-toggle-on/off-nocam.vmd` —— **不带**相机段（cams=0），与上面两份**除相机段外逐字节相同**。
//     它才是测 IK 开关轨（= 相机段**之后**的段）的干净对照。
//
// has_pmx=false ⇒ 不写 <id>.pmx（manifest 里只有 VMD，四份动作共用同一份 single-leg-ik.pmx）。
Fixture make_ik_toggle(bool enabled, bool with_camera, const std::string& id) {
    Fixture f = make_single_leg_ik();
    f.id = id;
    f.has_pmx = false;
    // 历史那两份的 serves 保持 "16" 不变（test_c3c5_collect_assets.py 钉着它，别改既有元数据）；
    // 新增的 -nocam 两份服务「票 16 的干净对照 + 本次通道纪律」。
    f.serves = with_camera ? "16" : "16,24";
    // 本份存在的理由就是测 IK 段（它在文件里排在相机段**之后**）：生成器与用例据此断言
    // 「它前面没有别的非空非必需段」（plan §21.4 第 8 条）—— 与文件名无关。
    f.measures = VmdSegment::kIk;
    f.purpose = std::string("IK 开关轨对照（全程 enabled=") + (enabled ? "1" : "0") +
                (with_camera ? "，带 3 键相机段（历史负例）" : "，**不带相机段**（cams=0）") +
                "）：与另一份的唯一差别是 IK 段，其余键逐字节相同；共用 single-leg-ik.pmx。"
                "本份的待测通道声明在 manifest 的 measures 字段（ik），段清单在 tracks 字段。";
    f.notes.clear();
    const std::string counterpart = std::string("ik-toggle-") + (enabled ? "off" : "on");
    f.notes.push_back("★ 判什么：与 " + counterpart +
                      ".vmd **唯一差别是 IK 段**（" + (with_camera ? "" : "除相机段外") +
                      "其余键逐字节相同，用例逐字节比过前缀与 light/shadow/ik 后缀）。"
                      "脚链的世界矩阵在帧 0..14 / 帧 30（我们写着关）里是否仍在变化，"
                      "就是「MMD 到底理不理这个轨」的直接判据。");
    if (with_camera) {
        // 历史负例：污染**显式记账**（不许悄悄改掉 —— 它就是「相机段存在」这一情形本身）。
        f.known_pollution = legacy_camera_violation_with_ik();
        f.notes.push_back("★ 本份**带相机段**（cams=3），字节冻结。plan §21.4 实测：非空相机段让真实 MMD "
                          "读不到它后面的段 ⇒ 本份的 IK 段在 MMD 里**没被读到**，「MMD 照解 IK」因此"
                          "**不能**当作「MMD 忽略 IK 轨」的证据。要判 IK 轨是否有效，必须用 "
                          "ik-toggle-on-nocam.vmd / ik-toggle-off-nocam.vmd（与它除相机段外逐字节相同）。");
    } else {
        // **唯一的差别**：把相机段清空（cams 3 -> 0）。骨键/形态键/IK 段一字不动 —— 这两份文件除了
        // 那 3 键相机段之外必须逐字节相同（用例逐字节比前缀与后缀）。
        f.vmd.camera_keys.clear();
        f.known_pollution.clear();
        f.notes.push_back("★ 本份**不带相机段**（cams=0）：IK 段之前没有任何非必需段 ⇒ MMD 读得到它。"
                          "这是「IK 开关轨在真实 MMD 里到底算不算数」的**干净单变量对照** —— "
                          "与 " + counterpart + ".vmd 的差别**只有**那 3 键相机段（用例逐字节验证）。");
    }
    f.notes.push_back("共用 single-leg-ik.pmx（has_pmx=false，所以本仓库里没有同名 PMX）。"
                      "IK 段 3 帧（0/15/30）全部写成 enabled=" + std::string(enabled ? "1" : "0") +
                      " ⇒ 「全程」而不是原来的 0/1/0。");
    f.notes.push_back(std::string("通道纪律（plan §21.4 第 8 条）：本份 measures=ik；") +
                      (with_camera ? "污染已在 manifest 的 pollution 字段里记账（只有历史负例能这么写，"
                                     "用例把允许写它的文件钉死在清单上）。"
                                   : "它前面没有别的非必需段 —— 生成器与 "
                                     "tests/test_fixture_channel_discipline.py 都会断言这一条。"));
    for (io::VmdIkKey& key : f.vmd.ik_keys)
        for (io::VmdIkEnable& entry : key.ik_enables) entry.enabled = enabled;
    return f;
}

// ---- 缺口 3 / 票 C5：物理後変形（deform_after_physics）---------------------------------------
//
// 判什么：两根**除标记位以外完全相同**的骨（物理親あり / 物理親なし）被刚体驱动着同一段动作，
// 各自带一根会形变的下游骨 + 蒙在这些骨上的顶点。
//   * 物理親あり 开了 PMX 的 0x1000（物理後変形），物理親なし 没开；
//   * 两根都是**模式 2**（物理演算 + ボーン位置合わせ）：模式 2 每帧要拿**骨骼姿态**去对齐刚体，
//     而「物理後変形」的骨在**第一遍**里不算自己的局部变换 ⇒ 两遍次序的差别正是作用在这里，
//     最终落在这两根骨与它们下游骨的世界矩阵上（骨头级的真值就能判）。
// 若 MMD 与我们一样把标记当成「第二遍才变形」，两份观测量应当**成对地**不同；若一样，则说明
// 标记在真实 MMD 里不改变这两遍的输出 —— 两种结果都是结论。
// 写侧**不需要**扩展：pmx_bone_flag::kDeformAfterPhysics = 0x1000 早就在 flags 里，
// 写侧只把它当 flags 的一个位原样写（src/io/pmx_file.cpp 的 put_bone 无条件写 u16 flags）。
Fixture make_deform_after_physics() {
    Fixture f;
    f.id = "deform-after-physics";
    f.purpose = "物理後変形（0x1000）的两遍次序：一根开标记、一根不开（否则完全相同）的骨各被一个"
                "模式 2 刚体驱动，各带一根会形变的下游骨与顶点；判「MMD 在第二遍怎么处理这两根骨」";
    f.serves = "C5";
    f.notes.push_back("★ 判什么：物理親あり / 下游あり 与 物理親なし / 下游なし 的**世界矩阵逐帧差**。"
                      "两根父骨除 0x1000 以外逐字段相同、刚体参数相同、动作相同，"
                      "所以差值只能归因于「物理後変形」这个标记。");
    f.notes.push_back("为什么是模式 2（不是模式 1）：模式 2 = 物理演算 + ボーン位置合わせ，"
                      "它每帧都要用**骨骼的姿态**去对齐刚体 —— 「物理後変形」正是在第一遍里"
                      "**不算**这根骨自己的局部变换，所以两遍次序的差别必然从模式 2 的这条对齐路径上漏出来。"
                      "动作给两根父骨逐帧 +0.04 X（0..1.2），对齐效果足够大。");
    f.notes.push_back("写侧不需要任何扩展：0x1000 是 flags 里的一个位，"
                      "src/io/pmx_file.cpp 的 put_bone 无条件写 u16 flags（见票 C5 的记账）。");
    io::PmxFile& m = f.pmx;
    m.model_name = "物理後変形";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    io::PmxBone flagged = make_bone("物理親あり", "physics_parent_flagged", 0, 0.0f, 1.0f, -0.4f);
    flagged.flags |= io::pmx_bone_flag::kDeformAfterPhysics;
    m.bones.push_back(flagged);
    m.bones.push_back(make_bone("下游あり", "downstream_flagged", 1, 0.0f, 0.7f, -0.4f));
    m.bones.push_back(make_bone("物理親なし", "physics_parent_plain", 0, 0.0f, 1.0f, 0.4f));
    m.bones.push_back(make_bone("下游なし", "downstream_plain", 3, 0.0f, 0.7f, 0.4f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    io::PmxRigidBody ground;
    ground.name = "地面";
    ground.name_en = "ground";
    ground.bone_index = 0;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = io::PmxShape::Box;
    ground.size[0] = 10.0f;
    ground.size[1] = 0.1f;
    ground.size[2] = 10.0f;
    ground.position[1] = -0.1f;
    ground.mass = 0.0f;
    ground.friction = 0.9f;
    ground.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(ground);
    for (int which = 0; which < 2; ++which) {
        io::PmxRigidBody body;
        body.name = which == 0 ? "剛体あり" : "剛体なし";
        body.name_en = which == 0 ? "body_flagged" : "body_plain";
        body.bone_index = which == 0 ? 1 : 3;
        body.group = which == 0 ? 1 : 2;
        // 掩码只留组 0（地面）：两个刚体互不影响，所以唯一变量就是标记位。
        body.mask = which == 0 ? 0x0001 : 0x0002;
        body.shape = io::PmxShape::Sphere;
        body.size[0] = 0.15f;
        body.position[1] = 1.0f;
        body.position[2] = which == 0 ? -0.4f : 0.4f;
        body.mass = 1.0f;
        body.move_damping = 0.02f;
        body.rotation_damping = 0.05f;
        body.restitution = 0.3f;
        body.friction = 0.5f;
        body.mode = io::PmxPhysicsMode::DynamicWithBonePosition;
        m.rigid_bodies.push_back(body);
    }
    // 两根父骨同号动作（逐帧 +0.04 X）；两根下游骨同样绕 Z 转（每帧 2°，0..60°）。
    io::VmdFile vmd = make_dense_translation_motion(m.model_name, "物理親あり", 30, 0.04f, 0.0f, 0.0f);
    io::VmdFile second = make_dense_translation_motion(m.model_name, "物理親なし", 30, 0.04f, 0.0f, 0.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), second.bone_keys.begin(), second.bone_keys.end());
    io::VmdFile down_a = make_dense_z_rotation_motion(m.model_name, "下游あり", 30, 2.0f);
    io::VmdFile down_b = make_dense_z_rotation_motion(m.model_name, "下游なし", 30, 2.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_a.bone_keys.begin(), down_a.bone_keys.end());
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_b.bone_keys.begin(), down_b.bone_keys.end());
    f.vmd = vmd;
    return f;
}

// ---- 缺口 4 / 票 14：含 SDEF 顶点的样机 -------------------------------------------------------
//
// 判什么：同一个**静置位置、同一组骨、同一个权重**的两个顶点，一个按 BDEF2、一个按 SDEF，
// 逐帧世界坐标的差 = 「SDEF 的 C/R0/R1 补正」在 MMD 里的实际大小。
// 这是把 SDEF 缺口从「不可验收」变成「一份顶点级真值就能量」的关键：hutao 有 0 个 SDEF，
// 8 份旧样机全是 BDEF1/2/4，所以仓库里此前**没有任何能触发这条缺口的资产**。
//
// C / R0 / R1 的取值理由（可直接复核，不是随手填的）：
//   参考实现 saba（= MMD 语义）的 PMXModel.cpp:396-410 与 PMXModel.cpp:1032-1060：
//       rw = R0*w0 + R1*w1;  R0' = C + R0 - rw;  R1' = C + R1 - rw;
//       cr0 = (C + R0')/2;   cr1 = (C + R1')/2;
//       p' = rot_blend(w0,w1) * (p - C) + (M0 * cr0)*w0 + (M1 * cr1)*w1
//   （mmd_tools 的 core/sdef.py 是同一个公式，且它**导出** SDEF 顶点时用的就是 C = 中心、
//     R0 = R1 = 顶点静置位置 ⇒ rw = p ⇒ R0' = R1' = C ⇒ cr0 = cr1 = C。）
//   所以这里取：
//       C  = 肘 的静置原点 (0.5, 1.0, 0)      —— 形变的中心就是关节本身；
//       R0 = R1 = 顶点静置位置 (0.35, 1.0, 0) —— 真实模型/ mmd_tools 的取法。
//   代入后 p' = rot_blend*(p - C) + (M0*C)*w0 + (M1*C)*w1，与 BDEF2 的 (M0*p)*w0 + (M1*p)*w1
//   在「两根骨的相对旋转很大」时差别最大 —— 本样机的动作正是把 肘 从 0° 转到 120°。
Fixture make_sdef_skin() {
    Fixture f;
    f.id = "sdef-skin";
    f.purpose = "含 SDEF 顶点的两骨手肘：顶点 21 = BDEF2(0.5/0.5)、顶点 22 = SDEF(0.5/0.5)，"
                "两者静置位置/骨/权重完全相同；动作把 肘 从 0° 逐帧转到 120°，"
                "判「MMD 的 SDEF 与 BDEF2 差多少」";
    f.serves = "14";
    f.notes.push_back("★ 判什么：顶点 21（BDEF2 0.5/0.5）与顶点 22（SDEF 0.5/0.5）的**逐帧世界坐标差**。"
                      "两个顶点除蒙皮类型与 C/R0/R1 外逐字段相同（同静置位置 (0.35,1,0)、同骨 (1,2)、"
                      "同权重 0.5/0.5），所以差值就是 SDEF 补正在 MMD 里的实际大小。");
    f.notes.push_back("C/R0/R1 取值：C = 肘 的静置原点 (0.5,1,0)；R0 = R1 = 顶点静置位置 (0.35,1,0)。"
                      "理由见 fixture_specs.cpp 的 make_sdef_skin() 注释（照 saba 的 SDEF 公式与 "
                      "mmd_tools 的导出取法）。");
    f.notes.push_back("为什么能触发差异：SDEF 与 BDEF2 只在「两根骨的相对旋转大」时分开，"
                      "而动作把 肘 逐帧转 0°→120°（每帧 3°，41 个键，插值不参与）。"
                      "顶点离关节只有 0.15~0.35，旋转 90° 时两条公式的差是同一个量级。");
    f.notes.push_back("★ 写侧扩展：为了造这份资产，src/io/pmx_file.cpp 的 put_vertex 新增了 SDEF 分支"
                      "（此前 SDEF/QDEF 一律 fail）。QDEF 仍然拒绝。SDEF 的字节 = 2 个骨索引 + 权重 + "
                      "C/R0/R1 各 f3，读回来由 probe.cpp 的 case 3 与 tools/pmx_strict_parser.py 双向核验。");
    io::PmxFile& m = f.pmx;
    m.model_name = "SDEF肘";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("腕元", "upper_arm", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("肘", "elbow", 1, 0.5f, 1.0f, 0.0f));
    make_tube(m, 1, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 顶点 21 = BDEF2(0.5/0.5)，顶点 22 = SDEF(0.5/0.5)：除类型外一切相同。
    const float shared_position[3] = {0.35f, 1.0f, 0.0f};
    for (int which = 0; which < 2; ++which) {
        io::PmxVertex& v = m.vertices[21 + std::size_t(which)];
        v.position[0] = shared_position[0];
        v.position[1] = shared_position[1];
        v.position[2] = shared_position[2];
        v.normal[0] = 1.0f;
        v.normal[1] = 0.0f;
        v.normal[2] = 0.0f;
        v.skinning.type = which == 0 ? io::PmxSkinningType::BDef2 : io::PmxSkinningType::SDef;
        v.skinning.bone_index[0] = 1;
        v.skinning.bone_index[1] = 2;
        v.skinning.bone_weight[0] = 0.5f;
        v.skinning.bone_weight[1] = 0.5f;
        if (which == 1) {
            v.skinning.sdef_c[0] = 0.5f;   v.skinning.sdef_c[1] = 1.0f;   v.skinning.sdef_c[2] = 0.0f;
            v.skinning.sdef_r0[0] = 0.35f; v.skinning.sdef_r0[1] = 1.0f;  v.skinning.sdef_r0[2] = 0.0f;
            v.skinning.sdef_r1[0] = 0.35f; v.skinning.sdef_r1[1] = 1.0f;  v.skinning.sdef_r1[2] = 0.0f;
        }
    }
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.vmd = make_dense_z_rotation_motion(m.model_name, "肘", 40, 3.0f);
    return f;
}

// ---- 缺口 5：单摆的定性分离（静置支点 + 已知极端初始角 / 去掉关节） ---------------------------
//
// 真值现状：棒 相对父骨 ≤ 2.925°，我们 ±38°、最大 84.19°；支点两边一致。
// 「全 0 限位＝锁死」已被 chain-hang 的 ヒンジ 否掉（全 0 限位在真值里能转 10.4°）。
// 要采的是**分离**用的两份：
//   * pendulum-tilt：同样的骨/刚体/P2P，但（a）支点**静置**（不再边动边摆）、
//     （b）摆臂初始**正好水平**（90°，重力矩最大）。若 MMD 推进物理，它必然甩起来；
//     若真值仍只有几度，那就是「这条 P2P 链在 MMD 里没有被推进（休眠/未激活）」的直接证据。
//   * pendulum-free：与 tilt 逐字节相同、**只去掉那个 P2P 关节**。没有任何支撑时那根动态胶囊
//     必然下落 ⇒ 它回答的是「MMD 在这个模型上到底有没有推进物理」。两份合起来才能把
//     「物理没跑」与「关节/锚点/阻尼语义不同」分开。
Fixture make_pendulum_tilt() {
    Fixture f;
    f.id = "pendulum-tilt";
    f.purpose = "单摆（静置支点 + 摆臂初始水平 90°）：1 静态支点刚体 + 1 动态胶囊 + 1 个 P2P 关节；"
                "判「MMD 是否在这条 P2P 链上推进物理」";
    f.serves = "C5";
    f.notes.push_back("★ 判什么：棒 与 先端 的**逐帧世界旋转/位置**。摆臂初始离重力方向正好 90°、"
                      "重力矩最大，所以只要 MMD 真的在推进这条链，前几帧就必须甩起来；"
                      "若真值仍只有几度，就是「这条链在 MMD 里没被推进」的直接证据。");
    f.notes.push_back("与既有 single-joint-pendulum 的两点差别（就是缺口 5 要分离的变量）："
                      "① 支点**静置**（旧样机的动作在平移+旋转支点，把「锚点在动」与「摆没摆起来」混在一起）；"
                      "② 初始角从 45° 改成 90°（水平），让重力矩取到最大。");
    f.notes.push_back("动作只有帧 0 的两个单位键（支点 + 棒）⇒ 全程常量、插值不参与；"
                      "支点全程静置是本样机的前提。");
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model(f.purpose);
    m.model_name_en = f.id;
    // 一个 P2P：把 棒 钉在静态支点上 —— 摆长 = |棒中心 - 支点| = 0.5。
    io::PmxJoint joint;
    joint.name = "P2Pジョイント";
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;
    m.joints.push_back(joint);
    f.notes.push_back(kMorphNote);
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

Fixture make_pendulum_free() {
    Fixture f;
    f.id = "pendulum-free";
    f.purpose = "单摆的负控（**去掉 P2P 关节**，只有刚体）：与 pendulum-tilt 除关节数（1 -> 0）外完全相同；"
                "判「MMD 在这个模型上到底有没有推进物理」";
    f.serves = "C5";
    f.notes.push_back("★ 判什么：棒的动态胶囊**没有任何约束**，所以只要 MMD 在推进物理，它必须下落"
                      "（y 显著下降）。这一份把「物理根本没跑」与「关节/锚点/限位/阻尼语义不同」分开："
                      "若 free 会掉而 tilt 不甩 ⇒ 物理在跑，问题在 P2P 语义；若 free 也不掉 ⇒ MMD 在这个模型上没推进物理。");
    f.notes.push_back("与 pendulum-tilt 的唯一差别：joints 为空（1 -> 0）。骨/刚体/顶点/形态/动作逐字段相同。");
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model(f.purpose);
    m.model_name_en = f.id;
    f.notes.push_back(kMorphNote);
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

// ---- 相机动作（**合法用法**）：只含相机段（本次更正 / plan §21.4 第 8 条）-------------------------
//
// 在 MMD 里相机动作与模型动作本来就是**两个文件**：模型动作里不该有相机帧，相机动作里不该有
// 骨/形态/IK 段。所以「相机段」的测试覆盖必须来自这一份**只含相机段**的文件
// （bone_keys / morph_keys 为空、camera_keys 非空）—— 它同时也是 measures=camera 的**干净通道**样本
// （相机段之前没有任何非空非必需段，之后也没有任何段）。
//
// 相机键沿用旧样机那 3 条（稀疏帧 0/15/30、非默认距离 -40 与视野角 45、6 条曲线不全是默认值），
// 所以读侧的逐字段断言（票 03/06 在 collision-pair.vmd 上做的那些）在这一份上照样有效 ——
// **只是这次是在合法文件上**。
// has_pmx=false ⇒ manifest 里只有这一份 VMD：相机动作不与任何模型绑定。
Fixture make_camera_motion() {
    Fixture f;
    f.id = "camera-only";
    f.has_pmx = false;
    f.serves = "03,24";
    f.vmd_kind = VmdKind::kCameraMotion;
    f.measures = VmdSegment::kCamera;
    f.purpose = "相机动作（**合法的相机段用法**）：只含相机段 —— 骨键/形态键/IK 段全为空，"
                "camera_keys 3 键（帧 0/15/30、非默认距离 -40 与视野角 45、6 条插值曲线不全是默认值）；"
                "模型动作**绝不**再带相机帧（见 VmdKind / vmd_class_problem）";
    f.notes.push_back("★ 为什么单独一份：MMD 里相机动作与模型动作是两个文件 —— 「模型动作加相机帧"
                      "无论如何都不合理」；而且 plan §21.4 的实测证据显示：非空相机段会让 MMD 读不到"
                      "它后面的段。所以相机段只能按约定单独成文件。");
    f.notes.push_back("★ 本份是 measures=camera 的**干净通道**：相机段之前没有任何非空非必需段，"
                      "之后也没有任何段。用例断言：相机动作里不许有骨/形态/IK 段，"
                      "模型动作里不许有相机/光照段；违反就没法生成（除非登记为已知违规）。");
    f.notes.push_back("相机键沿用旧样机那 3 条（distance=-40 非默认、fov=45 非默认、6 条曲线不全是默认值）"
                      "⇒ 读侧可以在**合法文件**上做逐字段断言，不必再去读那些已知违规的模型动作。");
    f.vmd.version = 2;
    f.vmd.model_name = "カメラ";   // 相机动作不与任何模型绑定，这只是 VMD 的模型名字段
    add_camera_track(f.vmd, 30);
    return f;
}

// ============================================================================================
// 票 43：近可及 IK（d/L = 0.60 → 0.96）的**逐帧稠密**目标扫描动作（两份：仓库内资产 + miku）
// ============================================================================================
//
// 判什么（票 43 的 A / B 两条采集）：让**模型自带 IK** 的目标从「容易够到」逐帧走到「近可及」，
// 在同一份动作上把「近可及 ⇒ 我们的解算器步长够不够」采成**分布**（而不是一个点）。
//
// 为什么排程长这样（票 42 的实测把域划死了，见 docs/adr/0011 的补记 2 与 t42 的 REPORT）：
//   * 争议全在**近可及带**：d/L ∈ [0.90,0.95) 里我们 17/57 帧差 >0.05、真 MMD **0** 帧；
//     [0.95,0.99)（miku 帧 100 的 d/L = 0.960 在这一带）我们 21/21 帧 >0.05、真 MMD 6/21。
//   * 既有真值只覆盖到 d/L ≈ 0.60（`assets/oracle/single-leg-ik`；票 42 §4.3 两边对齐到 ~1e-4）
//     ⇒ 扫描从 0.60 起，第 0 帧既是「已经背过书的内部」，也是新旧两份数据的**接续点**。
//
// 排程（**逐帧都有键 ⇒ 插值完全不参与** —— 与 make_dense_translation_motion 同一条理由）：
//   d/L(f) = 0.60 + 0.005·min(f, 60) + 0.001·max(f-60, 0)      （f = 0..120，共 121 帧）
//     * f = 0..60  ：0.005/帧（0.60 → 0.90）—— 两边**已经一致**的内部，粗扫；
//     * f = 61..120：0.001/帧（0.90 → 0.96）—— 争议带，细扫（60 帧全花在这一带）。
//   目标方向 u 是**同一个模型空间方向**（从 -Y 向 +Z 倾 30°），两份动作共用；
//   而且 u 的 x 分量 = 0 ⇒ 目标与链根处在同一个 YZ 平面里（膝那条单轴限位本来就是绕 X）
//   ⇒ **两份之间（以及逐帧之间）唯一被扫的变量就是 d/L**：方向、键密度、留空全都相同。
//
// 不带什么（每条都有理由，别顺手加回来）：
//   * **不带相机段**（0 键）：模型动作里带相机帧违反 MMD 的用法约定；而且实测「非空相机段会让
//     MMD 读不到它后面的段」（plan §21.4：`ik-toggle-off` 与 `ikoff-nocam` 只差那 3 键 183 字节，
//     结论从「照解 IK」翻成「遵守 IK-off」）⇒ 相机段会污染**任何**后续判断。
//   * **不带 IK 段**（0 键）：本份要判的是**模型自带 IK 的解算结果**，不是「MMD 理不理 IK 开关轨」。
//     写 IK 段等于把票 16 那个未决问题混进来；真实 MMD 产出的 `tok.vmd` 的 IK 段也是 **0 帧**。
//     ⇒ 因为动作里没有 IK 记录，采集前**必须人工在表示枠里确认相关 IK 是开的**（采集 README 写了）。
//   * 不带形态键（形态权重保持 0）、不带光照/自阴影段。
namespace {

// 目标方向：模型空间里从 -Y（正下方）向 +Z（前方）倾 30°。
const double kReachTiltDegrees = 30.0;

// d/L 的排程 —— **规格就是上面那段注释**（两段线性：粗扫 0.005/帧、细扫 0.001/帧）。
double reach_d_over_l(std::uint32_t frame) {
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

// 目标方向 u（单位向量，模型空间）。
void reach_direction(double out[3]) {
    const double tilt = kReachTiltDegrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

// 一条腿链的静置几何（链根 / IK 骨原点 / 两节骨长）。
struct LegChainGeometry {
    double hip[3] = {0.0, 0.0, 0.0};   // 链根：IK 的 links 里最靠上的那根骨（= d 的起点）
    double ik[3] = {0.0, 0.0, 0.0};    // 自带 IK 的目标骨（IK 骨）自己的静置原点
    double l1 = 0.0;                   // |链根 → 膝|
    double l2 = 0.0;                   // |膝 → 足首|
};

double reach_distance3(const float a[3], const float b[3]) {
    const double dx = double(a[0]) - double(b[0]);
    const double dy = double(a[1]) - double(b[1]);
    const double dz = double(a[2]) - double(b[2]);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

// 按**英语名**找骨（名字写错 ⇒ 几何退化成 0 ⇒ 生成的动作全是零位移 ⇒ tests/test_43 的
// d/L 判据当场红：这是我们选的失败模式，**不静默**）。
const io::PmxBone* find_bone_by_name_en(const io::PmxFile& model, const char* name_en) {
    for (const io::PmxBone& bone : model.bones)
        if (bone.name_en == name_en) return &bone;
    return nullptr;
}

void copy_origin(const io::PmxBone* bone, double out[3]) {
    if (bone == nullptr) return;   // 保持 0；由 tests/test_43 的判据抓（见上）
    out[0] = double(bone->position[0]);
    out[1] = double(bone->position[1]);
    out[2] = double(bone->position[2]);
}

// 从 PMX 自己的骨原点读几何（**不另抄一份常量**：样机怎么摆，扫描就跟着怎么摆）。
LegChainGeometry read_leg_chain(const io::PmxFile& model, const char* hip_en, const char* knee_en,
                                const char* ankle_en, const char* ik_en) {
    LegChainGeometry chain;
    const io::PmxBone* hip = find_bone_by_name_en(model, hip_en);
    const io::PmxBone* knee = find_bone_by_name_en(model, knee_en);
    const io::PmxBone* ankle = find_bone_by_name_en(model, ankle_en);
    const io::PmxBone* ik = find_bone_by_name_en(model, ik_en);
    copy_origin(hip, chain.hip);
    copy_origin(ik, chain.ik);
    if (hip != nullptr && knee != nullptr) chain.l1 = reach_distance3(hip->position, knee->position);
    if (knee != nullptr && ankle != nullptr) chain.l2 = reach_distance3(knee->position, ankle->position);
    return chain;
}

// 逐帧稠密的目标扫描动作：第 f 帧把 IK 骨平移到「链根 + d(f)·u」。
//
// VMD 的骨键平移是**相对静置原点**的偏移（父骨不动 ⇒ 就是模型空间的偏移），所以写的是
// `目标 − IK 骨静置原点`。旋转全程单位四元数（我们扫的是**位置**，不是姿态）。
io::VmdFile make_reach_sweep_motion(const std::string& model_name, const std::string& ik_bone,
                                    const LegChainGeometry& chain, std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    reach_direction(u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1],
                                  chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]),
                                      float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

}  // namespace

// ---- 票 43 / A：仓库内资产（single-leg-ik.pmx）上的近可及扫描 -------------------------------
//
// has_pmx=false ⇒ 与 `ik-toggle-*` 同一条形状：复用既有的 `single-leg-ik.pmx`，只贡献一份动作
// （这份 PMX 的膝限位形状与 miku 相同、而且**已有真值**：票 42 §4.3 两边对齐到 ~1e-4）。
Fixture make_single_leg_ik_near_reach() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "近可及 IK 的**逐帧稠密目标扫描**（票 43 的 A）：在 single-leg-ik.pmx 上把自带 IK"
        "（左足ＩＫ → 左足首、链根 左足）的目标沿固定方向从 d/L=0.60 推到 0.96，把"
        "「近可及 ⇒ 我们的解算器步长够不够」采成分布；帧 0..120 每帧一条键（插值不参与）";
    f.notes.push_back(
        "★ 判什么（票 43 的 A，仓库内资产、便宜的那条）：把 左足ＩＫ 的目标逐帧推远，d/L 从 0.60"
        "（第 0 帧 = 既有真值已经背过书的内部）走到 0.96（第 120 帧 = 票 42 里 miku 帧 100 所在的那"
        "一带）。判据在采集到手之后：从 MMD 自己的矩阵算 |左足首 − 左足ＩＫ| 与膝内角，与我们在"
        "**同一份动作**上的逐帧结果按 d/L 分箱比；比之前先按控制组对齐输入（目标骨 左足ＩＫ 与"
        "链根 左足 的世界位置）。");
    f.notes.push_back(
        "★ 排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..120）—— 0..60 帧粗扫"
        "（0.005/帧，0.60→0.90，两边已经一致的内部）、61..120 帧细扫（0.001/帧，0.90→0.96，"
        "票 42 量到的争议带）。逐帧稠密键 ⇒ 插值完全不参与；目标方向 u = 模型空间里从 -Y 向 +Z "
        "倾 30°，x 分量恒为 0 ⇒ 目标与链根同处 YZ 平面（膝的单轴限位就是绕 X）。");
    f.notes.push_back(
        "★ **不带相机段**（cams=0）：模型动作里带相机帧违反 MMD 的用法约定，而且实测「非空相机段会"
        "让 MMD 读不到它后面的段」（plan §21.4）⇒ 相机段会污染后续判断。**不带 IK 段**（ik=0）："
        "本份判的是**模型自带 IK 的解算结果**，写 IK 段等于把票 16 那个未决问题（MMD 理不理 IK 开关"
        "轨）混进来；真实 MMD 产出的 tok.vmd 的 IK 段也是 0 帧。⇒ 采集前**必须人工在表示枠里确认 "
        "左足ＩＫ 是开的**（动作里没有 IK 记录 ⇒ 决定权在模型自己的 IK 状态）。");
    f.notes.push_back(
        "★ 只背书**机制**：它回答「近可及带里我们的步长够不够」，**不能**外推到 miku 的那一帧"
        "（那是 B 那份动作 + 那份模型要说的事，见 miku-leg-ik-near-reach.vmd）。");
    f.notes.push_back(
        "共用 single-leg-ik.pmx（has_pmx=false ⇒ 本仓库里没有同名 PMX）。L1 / L2 / 链根与 IK 骨"
        "原点**从那份 PMX 的骨原点读出来**（不另抄常量）：L1 = |左足→左ひざ| = 0.33、"
        "L2 = |左ひざ→左足首| = 0.34、L = 0.67，且 左足 与 左足ＩＫ 的静置原点重合（(0.5,0.75,0)）。");
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"), chain, 120);
    return f;
}

// ---- 票 43 / B：**不在仓库里**的那份模型（.dsh/tda/miku.pmx）上的同一条扫描 -------------------
//
// 那份模型的几何常量是**冻住的**（见下）：生成器**不许**去读本机文件（同一输入 → 同一位，换机器
// 也要一致），而这份动作**只对那份模型有意义**。常量来源（可复读、可核对）：
//
//   model  = <repo>/.dsh/tda/miku.pmx
//   sha256 = 01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47
//   读法   = mmdm inspect --model .dsh/tda/miku.pmx --format json
//            （取 左足 / 左ひざ / 左足首 / 左足ＩＫ 的 origin；独立复核见 tests/test_43_*.py）
//
// ★ 那份模型**不进仓库**（法律原因，不是懒得放）：TDA 的条款 Prohibitions #1「不得再分发未处理的
//   原始模型」⇒ 采集者按仓库策略**自行获取**（tests/ground_truth.py 的「必需但不可提交的资产」
//   一节写着下载入口与判据）。本份动作是我们的字节、可以入库；它引用的只是数值事实（骨长），
//   不是那份模型的任何字节。
LegChainGeometry miku_leg_chain() {
    // 左足（链根）/ 左ひざ / 左足首 / 左足ＩＫ 的静置原点，逐位照抄上面那条 inspect 的输出。
    const double kHip[3] = {0.896440029, 11.3646402, -0.337760061};
    const double kKnee[3] = {0.972199976, 6.34978008, -0.0174900591};
    const double kAnkle[3] = {1.01300001, 0.795060158, 0.680529952};
    const double kIk[3] = {1.01300001, 0.795060039, 0.680530012};
    LegChainGeometry chain;
    for (int i = 0; i < 3; ++i) {
        chain.hip[i] = kHip[i];
        chain.ik[i] = kIk[i];
    }
    const auto distance = [](const double a[3], const double b[3]) {
        const double dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
        return std::sqrt(dx * dx + dy * dy + dz * dz);
    };
    chain.l1 = distance(kHip, kKnee);
    chain.l2 = distance(kKnee, kAnkle);
    return chain;
}

// has_pmx=false ⇒ 清单里只有这一份动作（模型不在仓库里，见上面的注释）。
Fixture make_miku_leg_ik_near_reach() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "近可及 IK 的**逐帧稠密目标扫描**（票 43 的 B）：为 .dsh/tda/miku.pmx（不入库、自行获取）"
        "准备的同一条排程（d/L 0.60→0.96、帧 0..120 每帧一条键），用来判票 42 那一帧"
        "（miku 帧 100，d/L=0.960）所在的带";
    f.notes.push_back(
        "★ 判什么（票 43 的 B，要真值、需人操作）：在与票 42 的 miku 帧 100 **同一条 d/L 带**上采一份"
        " miku 的真值，量「近可及 ⇒ 我们的解算器步长够不够」（票 42 在**别的**资产上量到我们 21/21 "
        "帧差 >0.05、真 MMD 6/21，且真 MMD 自己也会停短）。判据：从 MMD 自己的矩阵算 "
        "|左足首 − 左足ＩＫ| 与膝内角，与我们在**同一份动作**上的逐帧结果按 d/L 分箱比；"
        "比之前先按控制组对齐输入。");
    f.notes.push_back(
        "★ 这份动作**只对 .dsh/tda/miku.pmx 有意义**：排程与 A 那份逐帧一致，但几何（链根 / IK 骨"
        "静置原点 / L1 / L2）取自那份模型自己的骨原点 ⇒ 偏移量按它的尺度放大。常量是**冻住的**"
        "（生成器不读本机文件）：左足 (0.896440029, 11.3646402, -0.337760061)、"
        "左ひざ (0.972199976, 6.34978008, -0.0174900591)、"
        "左足首 (1.01300001, 0.795060158, 0.680529952)、左足ＩＫ (1.01300001, 0.795060039, "
        "0.680530012) ⇒ L1 = 5.025647666、L2 = 5.598554277、L = 10.624201943（票 42 从世界矩阵量到"
        " 5.025647822 / 5.598554333 / 10.624202155 —— 差 2e-7：float32 的世界矩阵 vs 静置原点，"
        "同一位量级）。");
    f.notes.push_back(
        "★ 目标 = 链根 + d·u（u = 模型空间里从 -Y 向 +Z 倾 30°）；"
        "d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)，f = 0..120。第 120 帧 "
        "d = 0.960·L = 10.1992339 —— 与票 42 在 tok.vmd 帧 100 实测的 d = 10.199442470 同带"
        "（**不是**同一帧、方向也不同：本份的方向是我们自己选的）。");
    f.notes.push_back(
        "★ **不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与 A 那份逐字相同（相机段会让 MMD "
        "读不到它后面的段；写 IK 段等于把票 16 的未决问题混进来）。⇒ 采集前**必须在 MMD 表示枠里"
        "确认相关 IK 全开**（左足ＩＫ / 左つま先ＩＫ）并写进 notes —— 动作里没有 IK 记录，决定权在"
        "模型自己的 IK 状态。");
    f.notes.push_back(
        "★ 那份模型**不进仓库**（TDA 的 Prohibitions #1：不得再分发未处理的原始模型；见 "
        "tests/ground_truth.py 的「必需但不可提交的资产」一节）；本份动作是我们的字节、可以入库，"
        "引用的只是数值事实（骨长）。");
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, 120);
    return f;
}

// ---- 票 43b：把同一份 d/L 排程搬进 theta 悬崖（三份新动作；上面那两份的字节**一位都不动**）--------
//
// 票 43b 的测量轮（工作树 .dsh/wt/t43b；材料 build/t43v/REPORT.md）量到三件事：
//   1. 上面那两份动作的 theta（目标方向与**腿自身静置轴线**的夹角）= 30°。在这个方向上，
//      真 MMD 与我们**都够到**（miku，d/L 带 [0.95,1.0)：MMD 均值 0.0109、我们 0.0136，
//      两边残差 > 0.05 的帧数都是 0）⇒ 那一带**不 dispute**：ADR 补记 2 原先按
//      「d/L >= 0.90」划的域外界线划错了**变量**。
//   2. 同一个资产、同一条 d/L 排程、同一个求值器，只把目标方向转到贴近腿轴，我们的解算器
//      在资产自带的 loop=40 下**停短**：miku 上 theta=10° -> 0.103、5° -> 0.329、
//      0°（正下方）-> 0.328（膝 bend 15.5°）。票 42 帧 100 的签名（0.329 / 15.42°）就在那里，
//      那一帧的 theta = 9.3°。
//   3. theta=0 时 miku 上是**收敛停点**（loop 40 -> 0.328、80 -> 0.063、120=200=600 -> 0.0130），
//      而入库资产 A 上 theta=0 是**精确退化轴**（膝 bend = 0.000000000°、loop 40 与 200 逐字节
//      相同、且落在资产自己的限位盒外）⇒ A 的 theta=0 **没有资格**当判据（本轮只把 A 用在 theta=10°）。
//   ⇒ 这三份把目标方向搬进悬崖，并把 d/L 在**末尾保持 10 帧**（窗口，而不是一帧），
//     让采集给出的是**停点的稳定性**，而不是一帧的偶然值。
//
// ★ 单变量对照 ★：d/L 排程的**帧 0..110 与上面那两份逐帧同值**，只有方向不同。
// ★ 真 MMD 在悬崖里的值**还没有采集**；这三份是去采它的输入（本轮**只造输入、不采**）。
namespace {

// 目标方向：模型空间里从 -Y（正下方）向 +Z（前方）倾 tilt_degrees（与 reach_direction 同形状，
// 只是把倾角变成参数）。theta（目标方向与腿自身轴线的夹角）在 single-leg-ik.pmx 上**等于** tilt
// （那条腿静止时正好沿 -Y：链根与 IK 骨都在 (0.5, 0.75, 0)）；在 miku 上腿轴自己离 -Y 有 **3.755°**
// （左足 (0.896440029, 11.3646402, -0.337760061) -> 左ひざ (0.972199976, 6.34978008, -0.0174900591)，
// 轴 = (0.015075, -0.997849, 0.063729)；x 分量非 0 ⇒ theta 与 tilt 不是严格的线性差，
// 实测 tilt=0 -> theta 3.75°、tilt=10 -> theta 6.40°）。三份的 tilt 选值见各自的 maker。
void theta_reach_direction(double tilt_degrees, double out[3]) {
    const double tilt = tilt_degrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

// d/L 排程：帧 0..60 粗扫 0.005/帧（0.60 -> 0.90）、61..110 细扫 0.001/帧（0.90 -> 0.95），
// 111..120 **保持 0.960**（10 帧的窗口）。帧 0..110 的表达式与 reach_d_over_l **逐位相同**
// （同样的运算顺序）⇒ 三份采下来能与上一轮那两份**逐帧对照**；111..120 的 0.950 -> 0.960 那一跳是
// **有意的**：窗口要落在票 42 帧 100 的 d/L = 0.960 上。
double theta_reach_d_over_l(std::uint32_t frame) {
    if (frame > 110) return 0.96;
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

// 与 make_reach_sweep_motion 同形（逐帧稠密、单位四元数、同一组插值块），只多了 tilt 参数。
io::VmdFile make_theta_reach_sweep_motion(const std::string& model_name, const std::string& ik_bone,
                                          const LegChainGeometry& chain, double tilt_degrees,
                                          std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    theta_reach_direction(tilt_degrees, u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = theta_reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1],
                                  chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]),
                                      float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

// 三份的倾角（模型空间里从 -Y 起的倾角；theta 的换算见 theta_reach_direction 的注释）。
const double kTiltZeroDegrees = 0.0;    // u = (0, -1, 0)：正下方（miku 上 theta = 3.75°）
// ★ 名字按**倾角**取、不按 theta：theta 是**测出来的**（A 的腿轴正好是 -Y ⇒ 两者相等；miku 差 3.755°）。★
//   fixture id 里写的 theta 也是测出来的那个值（theta3p75 / theta6p40 / theta10）。
const double kTiltTenDegrees = 10.0;    // u = (0, -cos10°, +sin10°)（miku 上 theta = 6.40°）

}  // namespace

// 票 43b / A：入库资产（single-leg-ik.pmx）上的 **theta = 10°** 扫描。
//
// 为什么 A 只给 theta=10°、不给 theta=0°：票 43b 量到 A 的 theta=0 是**精确退化轴**
// （目标与腿轴逐位共线 ⇒ cross = 0 ⇒ 解算器一步都不走：膝 bend = 0.000000000°、残差恰 = L - d、
// loop 40 与 200 的产物**逐字节相同**），而且那份输出的膝 bend = 0.00° **落在资产自己的限位盒外**
// （PMX 的 左ひざ X 限位 [-180°, -0.5°] 要求 bend >= 0.5°）⇒ 自洽违规，那一格**没有资格**当判据。
// theta=10° 落在悬崖**边上**（本轮实测我们 f120 = 0.0017，不是悬崖里 —— A 的悬崖比 miku 窄，
// 这在报告里如实登记了）；它的价值是：**干净克隆可复现**的那条路上也能取到同一种形状的对照点。
Fixture make_single_leg_ik_near_reach_theta10() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach-theta10";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "theta 悬崖的**入库资产对照点**（票 43b 的 A-theta10；名字里的 10 = 实测 10.00°）：在 single-leg-ik.pmx 上把自带 IK"
        "（左足ＩＫ -> 左足首、链根 左足）的目标沿**离腿轴 10°** 的方向从 d/L=0.60 推到 0.96，"
        "并在 111..120 帧**保持 0.960**（10 帧窗口）；用来在不需要第三方模型的资产上取同形状的对照";
    f.notes.push_back(
        "★ 判什么：票 43b 量到 dispute 的变量不是 d/L 而是 theta（目标方向与腿自身静置轴线的夹角）。"
        "上面那份 single-leg-ik-near-reach.vmd 的 theta = 30°（真 MMD 与我们**都够到**）；"
        "本份把它搬到 10°（悬崖边上）。判据：从 MMD 自己的矩阵算 d/L（1e-5 内应等于排程）与 "
        "|左足首 − 左足ＩＫ|、膝 bend，与我们**同一份动作**上的逐帧结果按 d/L 分带比；"
        "比之前先按控制组对齐输入（目标骨 左足ＩＫ 与链根 左足 的世界位置）。");
    f.notes.push_back(
        "★ 排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..110）、"
        "f = 111..120 **保持 0.960**。帧 0..110 与既有两份**逐帧同值**（单变量对照：只有方向不同）；"
        "111..120 是 10 帧的**窗口**（10 条键的目标**逐位相同**）—— 它同时是「停点稳不稳定」与"
        "「解算器有没有逐帧状态」的判据。");
    f.notes.push_back(
        "★ 方向 u = 模型空间里从 -Y 向 +Z 倾 **10°**（x 分量恒为 0）⇒ 目标与链根同处 YZ 平面。"
        "本资产的静置腿轴**正好**是 -Y ⇒ 本份的 theta = 10°。");
    f.notes.push_back(
        "★ **不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与既有两份逐字相同（相机段会让 MMD "
        "读不到它后面的段；写 IK 段等于把票 16 的未决问题混进来）。⇒ 采集前**必须在 MMD 表示枠里"
        "确认 左足ＩＫ 是开的**（动作里没有 IK 记录）。");
    f.notes.push_back(
        "共用 single-leg-ik.pmx（has_pmx=false）；L1 / L2 / 链根与 IK 骨原点**从那份 PMX 的骨原点"
        "读出来**：L1 = 0.33、L2 = 0.34、L = 0.67，且 左足 与 左足ＩＫ 的静置原点重合 (0.5, 0.75, 0)。");
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_theta_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"),
                                          chain, kTiltTenDegrees, 120);
    return f;
}

// 票 43b / B-1：miku 上的 **theta = 3.75°** 扫描（u = 正下方）—— ★ 判 ① vs ② 的那一份 ★
//
// 它是票 42 帧 100 的**签名复现**：同一个资产、同一个 d/L、我们自己的 dump 在第 120 帧是
// res 0.32766 / 膝 bend 15.54°（票 42 帧 100：0.32900 / 15.42°）。真 MMD 在这一格的值
// **还没有采集** —— 这三份就是去采它的输入。
// ★ 与 A 的 theta=0 不同：miku 的腿轴离 -Y 有 3.755°（见上），所以 u = (0,-1,0) 时本份
//   是「贴近但不共线」（我们的膝 bend = 15.5°，**在**限位盒内）⇒ 有资格当判据。
Fixture make_miku_leg_ik_near_reach_theta3p75() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta3p75";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "票 42 帧 100 的**签名复现输入**（票 43b 的 B-theta3.75）：在 .dsh/tda/miku.pmx（不入库、"
        "自行获取）上把 左足ＩＫ 的目标沿**正下方**从 d/L=0.60 推到 0.96，并在 111..120 帧保持 0.960"
        "（10 帧窗口）；用来采「真 MMD 在这一格够不够到」——那是判 ①（原生）还是 ②（我们的缺陷）的唯一缺口";
    f.notes.push_back(
        "★ 判什么（这一份是判 ① vs ② 的那一份）：票 43b 量到 dispute 的变量**不是 d/L** 而是 "
        "theta（目标方向与腿自身轴线的夹角）。上一轮那份 miku-leg-ik-near-reach.vmd 的 theta = 30°，"
        "在那个方向上真 MMD 与我们**都够到**（d/L 带 [0.95,1.0)：MMD 0.011、我们 0.013）；"
        "本份把方向搬到正下方 —— 我们自己的 dump 在这里是 res 0.32766 / 膝 bend 15.54°，"
        "**正好是票 42 帧 100 的签名**（0.32900 / 15.42°，那一帧的 theta = 9.3°）。");
    f.notes.push_back(
        "★ 排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..110）、"
        "f = 111..120 **保持 0.960**。帧 0..110 与既有两份**逐帧同值**（单变量对照）；"
        "111..120 是 10 帧窗口（10 条键的目标**逐位相同**）—— 它同时是「停点稳不稳定」与"
        "「解算器有没有逐帧状态」的判据：若 MMD 的逐帧结果在这 10 帧里漂移，那就是状态性证据。");
    f.notes.push_back(
        "★ 方向 u = (0, -1, 0)（正下方）。miku 的静置腿轴离 -Y 有 **3.755°**（左足 -> 左ひざ）"
        "⇒ 本份的 theta = **3.75°**（**不是**精确共线：我们的膝 bend 15.54° **在**资产限位盒内，"
        "与入库资产 A 上那个「精确退化轴」的格不是一回事 —— A 的 theta=0 是自洽违规、没有资格当判据）。");
    f.notes.push_back(
        "★ **不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与既有两份逐字相同。⇒ 采集前**必须在 "
        "MMD 表示枠里确认相关 IK 全开**（左足ＩＫ / 左つま先ＩＫ）并写进 notes。");
    f.notes.push_back(
        "★ 那份模型**不进仓库**（TDA 的 Prohibitions #1；见 tests/ground_truth.py 的「必需但不可"
        "提交的资产」一节）。几何常量**冻在生成器里**（生成器不读本机文件）：左足 "
        "(0.896440029, 11.3646402, -0.337760061)、左ひざ (0.972199976, 6.34978008, -0.0174900591)、"
        "左足首 (1.01300001, 0.795060158, 0.680529952)、左足ＩＫ (1.01300001, 0.795060039, "
        "0.680530012) ⇒ L1 = 5.025647666、L2 = 5.598554277、L = 10.624201943。");
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, kTiltZeroDegrees, 120);
    return f;
}

// 票 43b / B-2：miku 上的 **theta = 6.40°** 扫描（tilt = 10°）—— 悬崖边上的第二格。
//
// 我们自己的 dump 在这一格的第 120 帧是 res 0.10280 / 膝 bend 28.33°（theta=0 与 theta=30° 之间）。
// 与 theta=0 那一份一起采，才能把悬崖的**真 MMD 侧**也画出来（两个点 + 上一轮的 30° 那个点）。
Fixture make_miku_leg_ik_near_reach_theta6p40() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta6p40";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "theta 悬崖的第二格（票 43b 的 B-theta6.40）：miku 上把 左足ＩＫ 的目标沿**离腿轴 6.40°**"
        "（模型空间里从 -Y 倾 10°）的方向推到 d/L=0.96 并保持 111..120 帧；与 theta3p75 那一份一起"
        "把悬崖的真 MMD 侧画出来";
    f.notes.push_back(
        "★ 判什么：与 theta3p75 那一份同一件事（theta 是变量），只是取在悬崖的**边上**："
        "我们自己的 dump 在第 120 帧是 res 0.10280 / 膝 bend 28.33°（上一轮 theta=30° 那份是 0.0171）。"
        "两个点 + 上一轮那个 30° 的点，才能看出「我们停短」发生在哪一段 theta 上、真 MMD 又在哪里跟上。");
    f.notes.push_back(
        "★ 排程与 theta3p75 那份**逐帧相同**（含 111..120 的 0.960 保持窗口）：d/L 帧 0..110 与既有两份"
        "逐帧同值；本份与 theta3p75 那份的**唯一差别是方向**（单变量）。");
    f.notes.push_back(
        "★ 方向 u = 模型空间里从 -Y 向 +Z 倾 **10°**（x 分量恒为 0）⇒ 目标与链根同处 YZ 平面；"
        "miku 的静置腿轴离 -Y 有 3.755° ⇒ 本份的 theta = 6.40°。");
    f.notes.push_back(
        "★ **不带相机段**（0 键）、**不带 IK 段**（0 键）；采集前**必须在 MMD 表示枠里确认相关 IK 全开**"
        "（左足ＩＫ / 左つま先ＩＫ）并写进 notes。几何常量与 theta3p75 那份同一组（冻在生成器里，"
        "来源见 miku_leg_chain 的注释；那份模型不入库、自行获取）。");
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, kTiltTenDegrees, 120);
    return f;
}


// ================================================================ 票 55：样机 1「内容丰富」
//
// 为什么需要它：票 51 把 21 个模块从第三方资产上摘下来了，但另外 8 个模块把「源动作」当**内容丰富的
// 输入**用 —— 任意骨/任意帧要有键、要有**非规范插值块**、要有**扁平交错的记录顺序**、帧域要大。
// 库里能当「内容」用的那份动作只有一条轨 ⇒ 那些模块只能留在第三方依赖上。本份用我们自己的生成器
// 把「内容」造出来，判据重新落在库内字节上。
//
// ★ 措辞纪律（票 51 起）★：本节的注释与 notes 里**不许**出现任何第三方资产的名字 / sha256 /
// 字节数 / 样本数 / 统计。「形状为什么必须存在」一律写成**我们的读侧必须处理 X**；确需提历史时只用
// 标准标记「（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）」。
namespace {

// 非规范的 64 字节插值块：规范块里**固定的那些零位**被写脏。
//
// 我们的读侧必须处理 X：MMD 写出的块里只有 16 个字节是曲线参数，其余是滑动副本与固定 0，
// 而真实产物会在「松弛」位置上带非零字节 ⇒ 只按规范重建块**回不去**原字节（历史触发点；
// 见证已按政策移除，数字不可再生、不再作为判据）。所以这里刻意造出这种块，让读侧必须把原块
// 原样带着（io::VmdBoneKey::raw_interpolation）。
//
// 曲线字段（每条通道的 16c + {0,4,8,12}，见 io::canonical_bone_interpolation_block）**一个都不动**
// ⇒ 读侧解出来的 4 条曲线仍然是我给定的那 4 条，只有「原字节」这一档与规范块不同。
//
// byte 63 故意**不**写脏：那一字节带着 VMD 的「物理演算後」位（我们自己的读侧从 nanoem 拿不到它，
// 见 src/io/vmd_reader.cpp 的告警），写脏它会把「原字节」这一档与「物理开关」这一档混在一起。
std::vector<std::uint8_t> non_canonical_block(const io::VmdBezier curve[4], unsigned salt) {
    const std::array<std::uint8_t, io::kVmdBoneInterpolationSize> block =
        io::canonical_bone_interpolation_block(curve);
    static const std::size_t kSlack[] = {2, 3, 15, 31, 46, 47, 61, 62};
    std::vector<std::uint8_t> out(block.begin(), block.end());
    const std::size_t at = kSlack[salt % (sizeof(kSlack) / sizeof(kSlack[0]))];
    out[at] = static_cast<std::uint8_t>(1 + (salt * 37u) % 254u);
    return out;
}

// 一条骨键：曲线由调用方给；non_canonical = true 时带上**非规范原块**。
io::VmdBoneKey content_key(const std::string& name, std::uint32_t frame, float x, float y, float z,
                           const io::VmdBezier curves[4], unsigned salt, bool non_canonical) {
    io::VmdBoneKey key;
    key.bone_name = name;
    key.frame = frame;
    key.position[0] = x;
    key.position[1] = y;
    key.position[2] = z;
    for (int c = 0; c < 4; ++c) key.curve[c] = curves[c];
    if (non_canonical) key.raw_interpolation = non_canonical_block(curves, salt);
    return key;
}

// 逐键的曲线：不追求物理意义，追求**逐键可区分**（「曲线被原样带走」这一档才有载体）。
io::VmdBezier content_curves(unsigned salt, int channel) {
    io::VmdBezier c;
    c.x1 = static_cast<std::uint8_t>(12 + (salt * 7u + static_cast<unsigned>(channel) * 11u) % 100u);
    c.y1 = static_cast<std::uint8_t>(8 + (salt * 13u + static_cast<unsigned>(channel) * 5u) % 110u);
    c.x2 = static_cast<std::uint8_t>(100 + (salt * 3u + static_cast<unsigned>(channel) * 17u) % 27u);
    c.y2 = static_cast<std::uint8_t>(100 + (salt * 5u + static_cast<unsigned>(channel) * 3u) % 20u);
    return c;
}

std::vector<std::uint32_t> frames_step(std::uint32_t from, std::uint32_t to, std::uint32_t step) {
    std::vector<std::uint32_t> out;
    for (std::uint32_t f = from; f <= to; f += step) out.push_back(f);
    return out;
}

// 帧 0 + 给定的中间帧 + 末帧 620（末帧上**也有键**）。
std::vector<std::uint32_t> frames_with_ends(const std::vector<std::uint32_t>& extra) {
    std::vector<std::uint32_t> out;
    out.push_back(0);
    out.insert(out.end(), extra.begin(), extra.end());
    out.push_back(620);
    return out;
}

// 「内容」的排程表：每根骨要哪些帧。不是拍脑袋 —— 逐条对着那几个模块的实际需要：
//   * **帧域 0..620**（够大，"末帧上也有一条键"这类判据有载体）；
//   * **稀疏 + 局部稠密**：センター 在 480..540 上逐 2 帧一条（局部稠密），頭 / 左足首 只有两个端点；
//   * **付与子自己的键**（回転付与子 / 移動付与子）与 **IK 链节骨自己的键**（左ひざ / 左足首，
//     只落在 IK **关闭**的帧 0 / 620 上，免得与 IK 解出的姿态打架）。
struct ContentBoneSchedule {
    std::string name;   // PMX 的**原名**（VMD 按原名匹配）
    std::vector<std::uint32_t> frames;
};

}  // namespace

Fixture make_content_rich() {
    Fixture f;
    f.id = "content-rich";
    f.purpose =
        "内容丰富的**入库动作**样机：16 骨 / 帧域 0..620 / 稀疏与局部稠密并存 / 逐键非默认曲线 / "
        "一份动作里同时有付与子自己的键与 IK 链节骨自己的键（只落在 IK 关闭的帧上）/ 记录按帧号铺平"
        "（不同骨名交错在一个扁平骨段里）/ 其中一部分键的 64 字节插值块**不是规范块**"
        "（我们的读侧必须把原块原样带着）";
    f.serves = "17,18,20,23,25,32,33,35,36,37";
    io::PmxFile& m = f.pmx;
    m.model_name = "内容豊富";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 2;
    m.setting.vertex_index_size = 2;
    // 骨 0..15：腿链 + IK 骨 + 付与链 + 一批「有键的普通骨」。
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("左足", "hip", 0, 0.5f, 0.75f, 0.0f));
    m.bones.push_back(make_bone("左ひざ", "knee", 1, 0.5f, 0.42f, 0.0f));
    m.bones.push_back(make_bone("左足首", "ankle", 2, 0.5f, 0.08f, 0.0f));
    m.bones.push_back(make_bone("左つま先", "toe", 3, 0.5f, 0.02f, 0.15f));
    io::PmxBone ik = make_bone("左足ＩＫ", "leg_ik", 0, 0.5f, 0.75f, 0.0f);
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 3;
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;
    io::PmxIkLink knee_link;
    knee_link.bone_index = 2;
    knee_link.angle_limit = true;
    knee_link.limit_min[0] = -3.1415927f;
    knee_link.limit_min[1] = 0.0f;
    knee_link.limit_min[2] = 0.0f;
    knee_link.limit_max[0] = -0.0087f;
    knee_link.limit_max[1] = 0.0f;
    knee_link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(knee_link);
    io::PmxIkLink hip_link;
    hip_link.bone_index = 1;
    hip_link.angle_limit = false;
    ik.ik_links.push_back(hip_link);
    m.bones.push_back(ik);
    m.bones.push_back(make_bone("親", "append_parent", 0, 0.0f, 0.5f, 0.0f));
    // 付与链：親(6) -> 回転付与子(7) -> 移動付与子(8)；付与親 = 自己的父骨（与 append-chain 同形）。
    io::PmxBone rotate_child = make_bone("回転付与子", "rotate_child", 6, 0.0f, 1.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 6;
    rotate_child.append_weight = 0.6f;
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "move_child", 7, 0.0f, 1.5f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove | io::pmx_bone_flag::kAppendRotate;
    move_child.append_parent_index = 7;
    move_child.append_weight = 0.35f;
    m.bones.push_back(move_child);
    m.bones.push_back(make_bone("センター", "center", 0, 0.0f, 0.9f, 0.0f));
    m.bones.push_back(make_bone("上半身", "upper", 9, 0.0f, 1.1f, 0.0f));
    m.bones.push_back(make_bone("首", "neck", 10, 0.0f, 1.4f, 0.0f));
    m.bones.push_back(make_bone("頭", "head", 11, 0.0f, 1.6f, 0.0f));
    m.bones.push_back(make_bone("左腕", "arm_l", 10, 0.4f, 1.3f, 0.0f));
    m.bones.push_back(make_bone("左ひじ", "elbow_l", 13, 0.8f, 1.2f, 0.0f));
    m.bones.push_back(make_bone("左手首", "wrist_l", 14, 1.2f, 1.1f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    // 先建形态，再建表示枠（表情枠的元素是按 model.morphs 逐个登记的）。
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    // ---- 段的声明 ------------------------------------------------------------------------------
    // 本份不是为「在真实 MMD 里测某一段」而造的 ⇒ measures = none；它是**模型动作**：
    // 有骨键/形态键，且**没有**相机段或光照段（那条纪律见 assets/fixtures/README.md）。
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "★ 为什么存在（一句话）★：我们的读侧与编辑侧必须能在**内容丰富的入库动作**上判事 —— "
        "任意骨/任意帧上可能有键、记录顺序是**按帧号铺平的扁平交错**（不是按骨名分组）、"
        "64 字节插值块可能**不是规范块**、帧域可能很大。这份样机把这些形状一次性摆在库里。"
        "（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。）");
    f.notes.push_back(
        "★ 记录顺序 ★：骨段里的记录按**帧号**铺平（同一帧上有键的骨挨着出现）—— 这是真实 MMD 的写法，"
        "也是我们的读侧必须处理的那一档：读侧要按记录下标（file_record）还原每个键在文件里的槽位，"
        "只按「轨内文件顺序」重编码**回不去**原字节。");
    f.notes.push_back(
        "★ 非规范插值块 ★：一部分键的 64 字节块不是规范块（规范块里固定的那些零位被写脏；曲线字段一个"
        "都没动）。理由：真实产物就是这样（历史触发点；见证已按政策移除，数字不可再生、不再作为判据），"
        "只有把原块原样带着才能无损交还 ⇒ 编辑/往返判据有载体。byte 63 故意不写脏（那一字节是 VMD 的"
        "「物理演算後」位，我们的读侧从 nanoem 拿不到它）。");
    f.notes.push_back(
        "★ 稀疏 + 局部稠密 ★：センター 在 480..540 上逐 2 帧一条（稠密），頭 / 左足首 只有帧 0 与 620 "
        "两个端点（稀疏）。末帧（620）上**也有键**。");
    f.notes.push_back(
        "★ 付与子与 IK 链节 ★：回転付与子 / 移動付与子 有**自己的**键（付与率 0.6 / 0.35）；"
        "左ひざ / 左足首（IK 链节骨）自己的键只落在帧 0 与 620 —— 那段区间里 IK 是**关**的"
        "（IK 打开的关键帧在 300 上），所以键与 IK 解出的姿态不打架。");
    f.notes.push_back(
        "服务票：17（撤销）/ 18（关键帧循环）/ 20（工程文件往返）/ 23、25（记录顺序与原字节）/ "
        "32（动作编辑）/ 33（写回）/ 35（插入键的曲线规则）/ 36（会话诚实）/ 37（拒给 IK 链节写键）。");

    // ---- 动作：记录按**帧号**铺平（同一帧上有键的骨挨着出现）------------------------------------
    const std::vector<ContentBoneSchedule> schedule = {
        {original_bone_name(m, "leg_ik"), frames_with_ends({300})},
        {original_bone_name(m, "center"), frames_with_ends(frames_step(480, 540, 2))},
        {original_bone_name(m, "upper"), frames_with_ends(frames_step(20, 600, 20))},
        {original_bone_name(m, "head"), frames_with_ends({})},
        {original_bone_name(m, "arm_l"), frames_with_ends(frames_step(50, 550, 50))},
        {original_bone_name(m, "elbow_l"), frames_with_ends(frames_step(40, 600, 40))},
        {original_bone_name(m, "wrist_l"), frames_with_ends({100, 250, 380, 500})},
        {original_bone_name(m, "append_parent"), frames_with_ends({310})},
        {original_bone_name(m, "rotate_child"), frames_with_ends({310})},
        {original_bone_name(m, "move_child"), frames_with_ends({310})},
        {original_bone_name(m, "knee"), frames_with_ends({})},
        {original_bone_name(m, "ankle"), frames_with_ends({})},
    };
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    // stable_sort：同一帧内保持骨表顺序（= 一份确定的交错），跨帧按帧号升序。
    std::stable_sort(pending.begin(), pending.end(), [](const Pending& a, const Pending& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    for (const Pending& item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c) curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        // 帧 0 的键一律用**规范块**（同一份文件里两种块都在 ⇒ 判据能区分「原字节」与「规范重建」）。
        const bool non_canonical = item.frame != 0;
        vmd.bone_keys.push_back(content_key(schedule[item.bone_slot].name, item.frame, x, y, z, curves,
                                            item.salt, non_canonical));
    }
    // IK 开关键：帧 0 关 / 帧 300 开 / 帧 620 关（链节骨自己的键只落在关的那两帧上）。
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = original_bone_name(m, "leg_ik");
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 620;
    vmd.ik_keys.push_back(ik2);
    f.vmd = vmd;
    return f;
}

// ================================================================ 票 55：样机 2「退化形状 + 夹取」
//
// 为什么需要它：票 51 删掉了「零厚度盒 + 持续穿透」那条覆盖，也把「真实资产上恰好有越界阻尼」那一档
// 去掉了（完整人物模型实测 0 根越界；那份第三方模型的取值分布不可再生）。本份把这两族在**库内**重新
// 立起来，并**点名**是谁在判它们。
//
// 我们的读侧必须处理 X：
//   * **零厚度盒**（某轴半宽恰好 0）：接触必然退化、惯量在那一轴上是 0 —— 引擎照建不丢，但要说明后果；
//   * **持续穿透对**：两个刚体按构造长期互相穿透 ⇒ 「穿透不持续」这条判据对它们**不适用**，
//     必须单独点名而不是当成无害；
//   * **夹取**：阻尼越过 [0,1] 时 Bullet 会夹（btRigidBody.cpp:149-153）⇒ 文件值与生效值不同，
//     必须逐根点名并说明后果；
//   * **合法但极端的值**（摩擦/弹性 = 0、合法高档阻尼 0.99..1.0、超大质量）原样透传，不许静默改写。
//
// 这份样机的**结构事实**（骨数 / 刚体名 / 那个零厚度轴 / 夹取的两根 / 合法高档那一根）由
// tests/test_55_fixture_shape.py 从**字节**独立钉住（不读 manifest、不调 C++ 校验器）。
Fixture make_degenerate_clamp() {
    Fixture f;
    f.id = "degenerate-clamp";
    f.purpose =
        "退化形状 + 夹取样机：一根**零厚度盒**刚体与一个球**按构造**长期互相穿透（最长穿透对必须被点名）、"
        "越界阻尼被夹取并**逐根点名**、合法高档（0.99..1.0）**不许误报**、合法但极端的值（摩擦/弹性 0、"
        "超大质量）原样透传";
    f.serves = "05,08";
    io::PmxFile& m = f.pmx;
    m.model_name = "退化夾取";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("薄板", "plate", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("貫通球", "sphere", 0, 0.0f, 1.05f, 0.06f));
    m.bones.push_back(make_bone("角減衰", "angular_clamp", 0, 3.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("線減衰", "linear_clamp", 0, 5.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("合法高", "legal_high", 0, 7.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("摩擦零", "zero_friction", 0, 9.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("巨質量", "huge_mass", 0, 11.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("動作元", "motion_holder", 0, 0.0f, 2.0f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;

    const auto add_body = [&m](const std::string& name, const std::string& name_en, std::int32_t bone,
                               io::PmxShape shape, float sx, float sy, float sz, float px, float py, float pz,
                               float mass, float move_damping, float rotation_damping, float restitution,
                               float friction, io::PmxPhysicsMode mode) {
        io::PmxRigidBody rb;
        rb.name = name;
        rb.name_en = name_en;
        rb.bone_index = bone;
        rb.group = 0;
        rb.mask = 0xffff;
        rb.shape = shape;
        rb.size[0] = sx;
        rb.size[1] = sy;
        rb.size[2] = sz;
        rb.position[0] = px;
        rb.position[1] = py;
        rb.position[2] = pz;
        rb.mass = mass;
        rb.move_damping = move_damping;
        rb.rotation_damping = rotation_damping;
        rb.restitution = restitution;
        rb.friction = friction;
        rb.mode = mode;
        m.rigid_bodies.push_back(rb);
    };
    // 1) 零厚度盒（z 半宽恰好 0）+ 一个球：球心在板面上方 0.05、沿 z 偏 0.06
    //    ⇒ 几何穿透深度 = 半径 0.15 - 距离 0.06 = **0.09**（> 默认容差 0.05），而且接触法线是干净的
    //    （球心在板面法线方向上的偏移不为 0 ⇒ 不会出现「最近点 == 球心」的退化法线）。
    //    两个都是**静态**（模式 0）：它们按构造**每一帧都互相穿透**。
    add_body("薄板", "plate", 1, io::PmxShape::Box, 0.3f, 0.3f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f,
             0.0f, 0.5f, io::PmxPhysicsMode::Static);
    add_body("貫通球", "sphere", 2, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 0.0f, 1.05f, 0.06f, 0.0f, 0.0f,
             0.0f, 0.0f, 0.5f, io::PmxPhysicsMode::Static);
    // 2) 夹取两支：角阻尼 2.0（夹到 1.0）、线阻尼 1.5（夹到 1.0 ⇒ 每步线速度清零 ⇒ 悬在空中）。
    add_body("角減衰", "angular_clamp", 3, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 3.0f, 0.5f, 0.0f, 1.0f,
             0.05f, 2.0f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body("線減衰", "linear_clamp", 4, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 5.0f, 1.0f, 0.0f, 1.0f,
             1.5f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    // 3) 合法高档（反向对照）：线 0.9999 / 角 0.99 —— 都在 [0,1] 里 ⇒ **不许**报夹取。
    add_body("合法高", "legal_high", 5, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 7.0f, 1.0f, 0.0f, 1.0f,
             0.9999f, 0.99f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    // 4) 合法但极端：摩擦 0 / 弹性 0 原样透传并点名。
    add_body("摩擦零", "zero_friction", 6, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 9.0f, 1.0f, 0.0f, 1.0f,
             0.05f, 0.05f, 0.0f, 0.0f, io::PmxPhysicsMode::Dynamic);
    // 5) 合法但极端：超大质量（1e30）原样透传并点名（质量不改写；引擎里就是「推不动」）。
    add_body("巨質量", "huge_mass", 7, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 11.0f, 1.0f, 0.0f, 1e30f,
             0.05f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);

    f.notes.push_back(
        "★ 为什么存在（一句话）★：我们的读侧必须处理**退化碰撞体**与**持续穿透**这两档 —— 零厚度盒"
        "（某轴半宽恰好 0）按构造必然长期重叠、「穿透不持续」这条判据对它们不适用，所以要**单独点名**"
        "而不是当成无害、也不许为它放宽阈值；同时必须能在**库内的字节**上判「越界阻尼被夹取、逐根点名、"
        "合法高档不误报」。（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。）");
    f.notes.push_back(
        "★ 零厚度盒 + 持续穿透对（点名）★：薄板 的 z 半宽恰好 0（退化），貫通球 的球心在板面上方 0.05、"
        "沿 z 偏 0.06 ⇒ 几何穿透深度 0.09 > 默认容差 0.05；两者都是静态（模式 0）⇒ **每一帧**都互相"
        "穿透。判据必须点名这一对，并把「非退化口径」与「全口径」的最长持续穿透分开看。");
    f.notes.push_back(
        "★ 夹取（逐根点名）★：角減衰 的角阻尼 = 2.0、線減衰 的线阻尼 = 1.5 —— 都越过 [0,1]，Bullet "
        "夹到 1.0（btRigidBody.cpp:149-153），报告里 file != effective；线阻尼夹到 1.0 的直接物理后果是"
        "**每步线速度清零**（悬在空中不掉）。合法高（线 0.9999 / 角 0.99）是**反向对照**：在 [0,1] 里，"
        "**不许**被报成夹取。");
    f.notes.push_back(
        "★ 合法但极端的值 ★：摩擦零（摩擦 0 / 弹性 0）与 巨質量（质量 1e30）原样透传并在报告里点名；"
        "引擎对**合法**取值不夹取。");
    f.notes.push_back(
        "服务票：05（物理：夹取/极端值/退化形状的行为后果）/ 08（H1：退化形状与最长持续穿透对必须被点名）。");

    // ---- 动作：只给 動作元 一条**纯平移**的轨 ---------------------------------------------------
    // 为什么要有动作：H1 从**产物**（bake 出来的 VMD）重算；纯平移让整机刚性移动，而上面那一对静态
    // 刚体的**相对**位置一点不变 ⇒ 退化对的持续穿透不受动作影响。同时它让「相对根骨」的口径有意义。
    const std::string holder = original_bone_name(m, "motion_holder");
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    io::VmdBoneKey k0 = bone_key(holder, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) k0.curve[c] = curve(20, 20, 107, 107);
    io::VmdBoneKey k1 = bone_key(holder, 30, 0.0f, -0.5f, 0.0f);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = holder;
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 30;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    f.vmd = vmd;
    return f;
}


// ================================================================ 票 55：样机 3「两根键的曲线归属」（**采集材料**）
//
// 为什么它必须由**生成器**产出：CLI 里没有「设曲线」的命令（只有 motion_set_key / motion_delete_key /
// motion_source）⇒「两根键、块不同、旋转幅度大」这种动作只能在这里造。
//
// 这份样机**只做一件事**：给一次人工 MMD 采集当输入 —— 回答「两个键之间的区间，由**哪一根键**的
// 64 字节插值块描述」。★ 归属本身**不由本文件判** ★：自造动作 + 我们的解析解对两种归属**都能变绿**
// （它只判「我们按我们的规则算」）⇒ 本份的判据**只判结构**（键数 / 帧 / 骨名 / 两个块互不相同 /
// 无相机段 / 无 IK 段 / 无形态段），归属等真 MMD 的逐帧产物回来再判。
//
// 取值：
//   * 骨 = 単脚样机（single-leg-ik.pmx）的**根骨 全ての親**（bone[0]，父骨 = -1，**不在任何 IK 链里**）；
//     为什么不能选腿上的骨：那份模型的腿链由 左足ＩＫ 驱动，IK 默认开 ⇒ MMD 会用 IK 结果**覆盖**被
//     驱动的腿骨旋转，采到的就不是「曲线的形状」而是「IK 求解的结果」，这一票要判的东西会被冲掉。
//     旋转根骨则整模型的**世界矩阵**都随曲线走，观测量既干净又大。
//   * 帧 **0** 与 **30**；帧 30 上绕 +Y 转 **90°**（两种归属在帧 15 上差几十度，一眼可分），
//     另有 2 单位的纯 +Y 平移（让平移通道的归属也能在同一次采集里看出来）。
//   * 两根键的 64 字节块在**四条通道上都不同**：一强「先慢后跳」、一强「先跳后慢」。
//   * **形态段 / IK 段 / 相机段 / 光照段全空**（只留骨键）：采集时不必再确认任何开关，也不会有
//     「非空相机段让它后面的段读不到」那一档。
Fixture make_two_key_attribution() {
    Fixture f;
    f.id = "two-key-attribution";
    // 复用**已有**样机的 PMX（本份只贡献动作）：单脚样机的骨 0 就是 全ての親。
    f.has_pmx = false;
    f.serves = "18,55";
    f.purpose =
        "两根键的**曲线归属**采集材料：同一根骨（全ての親）在帧 0 与帧 30 上各一根键，帧 30 绕 +Y 转 90°"
        "（另加 2 单位纯 +Y 平移），两根键的 64 字节插值块**在四条通道上都不同**（一强「先慢后跳」、"
        "一强「先跳后慢」）⇒ 真 MMD 的逐帧产物能回答「区间由哪一根键的块管辖」；本份**只判结构**，"
        "归属等采集回来再判";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "★ 存在的理由（一句话）★：我们的读侧必须能判定「两个键之间的区间由**哪一根键**的 64 字节插值块"
        "管辖」—— 这条语义只能由真 MMD 的逐帧产物当锚点（自造动作 + 我们自己的解析解对两种归属都能"
        "变绿，见本份的判据只判结构）。本份就是那次采集的输入。");
    f.notes.push_back(
        "★ 载体与骨 ★：模型 = 単脚样机的 PMX（骨 0 = 全ての親，父骨 = -1，**不在任何 IK 链里**）。"
        "为什么不选腿上的骨：那份模型的腿链由 左足ＩＫ 驱动，IK 默认开 ⇒ MMD 会用 IK 的结果覆盖被驱动的"
        "腿骨旋转，采到的会是「IK 求解的结果」而不是「曲线的形状」。绕根骨旋转则整模型的世界矩阵都随"
        "曲线走。");
    f.notes.push_back(
        "★ 关键帧与曲线 ★：帧 0（单位姿态）与帧 30（绕 +Y 90°、平移到 (0, 2, 0)）；两根键的块在四条"
        "通道上都不同 —— 帧 0 的块是强「先慢后跳」（四个通道都是 x1=110, y1=10, x2=120, y2=120），"
        "帧 30 的块是强「先跳后慢」（四个通道都是 x1=10, y1=110, x2=20, y2=120）。两种归属在帧 15 上的"
        "差是几十度（旋转）/ 一个多单位（平移），所以一次采集就能分辨。");
    f.notes.push_back(
        "★ 段 ★：**只有骨键** —— 形态段 / IK 段 / 相机段 / 光照段全空（0 键）。所以采集时不必确认任何"
        " IK 开关；也不会有「非空相机段让它后面的段读不到」那一档。");
    f.notes.push_back(
        "★ 判据在哪 ★：本份的**结构事实**（键数 = 2 / 骨名 / 帧 0 与 30 / 两个块互不相同 / 三个可选段"
        "全空）由 tests/test_55_fixture_shape.py 从**字节**独立钉住，并带一条「把两个块改成相同 ⇒ 必须红」"
        "的反证。归属本身**不判**（等人工采集）。");
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = "左脚ＩＫ";   // = 复用那份模型的名字（VMD 的模型名字段只是说明性的）
    // 先慢后跳 / 先跳后慢：四条通道都给满，两个块于是**逐字节不同**。
    const io::VmdBezier slow_start[4] = {curve(110, 10, 120, 120), curve(110, 10, 120, 120),
                                         curve(110, 10, 120, 120), curve(110, 10, 120, 120)};
    const io::VmdBezier hard_start[4] = {curve(10, 110, 20, 120), curve(10, 110, 20, 120),
                                         curve(10, 110, 20, 120), curve(10, 110, 20, 120)};
    const std::string bone = "全ての親";
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) k0.curve[c] = slow_start[c];
    io::VmdBoneKey k1 = bone_key(bone, 30, 0.0f, 2.0f, 0.0f);
    // 绕 +Y 转 90°：q = (0, sin45°, 0, cos45°)。
    k1.rotation[1] = 0.70710678f;
    k1.rotation[3] = 0.70710678f;
    for (int c = 0; c < 4; ++c) k1.curve[c] = hard_start[c];
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    // 形态 / IK / 相机 / 光照段：一个键都不写（默认空）。
    f.vmd = vmd;
    return f;
}

// ================================================================ 票 55b：样机 4「内容丰富 + 可收缩的尾巴」
//
// 为什么需要它（我们的读侧 / 会话必须处理 X）：
//   * **活范围是派生量**（骨 / 形态 / IK / 相机四类键的最大帧 —— 见 src/gui/timeline.cpp 的
//     true_max_key_frame 与 src/eval/motion_edit.cpp 的 stale_max_frame_warning）：末帧上的键被删掉
//     之后范围**应该**变小，但这件事只有在**末帧上只剩骨键**时才看得见 —— IK 段或形态段只要在末帧上
//     还有键，范围就被它们钉住，「收缩」根本无法被判定；
//   * 收缩之后新末帧落在**哪一类**键上也要能被判定（形态段必须计入活范围）：所以本份的形态键（615）
//     比剩下那批骨键的最高帧（600）更靠后；
//   * 定长名字段**不是合法 CP932** 的记录：我们的读侧必须把那 15 个字节**原样带走**（解码成 UTF-8
//     再编码回去不是同一批字节）。
//
// 与 content-rich 是**同一套形状**（骨名 / 帧域 0..620 / 记录按帧号铺平交错 / 一部分键的 64 字节块不是
// 规范块 / 逐键非默认曲线），差别只有三处，而这三处正是上面那三条判据的载体：
//   * IK 的三条开关键落在 0（关）/ 300（开）/ **610**（关）—— 不在末帧上；
//   * 多一条形态键在 615；
//   * 多两条名字段不是合法 CP932 的记录（帧 605 / 608）。
Fixture make_shrinkable_tail() {
    Fixture f;
    f.id = "shrinkable-tail";
    // 复用 content-rich 的 PMX（本份只贡献动作；骨名全都是那份 PMX 的原名）。
    f.has_pmx = false;
    f.serves = "17,20,33,36";
    f.purpose =
        "「活范围可收缩」样机：骨键铺到 620（记录按帧号铺平交错、一部分是非规范块）、IK 的关关键落在 "
        "**610**（不是末帧）、一条形态键在 **615**；末帧 620 上**只有两条骨键** ⇒ 删掉它们之后活范围真的"
        "从 620 掉到 615。另有两条名字段不是合法 CP932 的记录（原名字段必须原样带走）。";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "★ 为什么存在（一句话）★：我们的**活范围**（会话的时间轴末帧 / Motion::max_frame）是**派生量** —— "
        "从骨 / 形态 / IK / 相机四类键的最大帧算出来。所以「末帧上的键被删掉之后范围会变小」这件事，"
        "只有在**末帧上只剩骨键**时才判得出来：IK 段或形态段只要在末帧上还有键，范围就被它们钉住。"
        "本份把「可收缩」这件事摆在库里，并把它当判据钉住（见 tests/test_55_fixture_shape.py）。");
    f.notes.push_back(
        "★ IK 的关关键为什么在 610 ★：IK 段的三条开关键放在 0（关）/ 300（开）/ 610（关）。"
        "**不放在末帧**是有意的：末帧 620 上只有骨键。链节骨（左ひざ / 左足首）自己的键只落在帧 0 上 —— "
        "IK 是**开**的那段区间里往链节骨写键会被算子点名拒绝（票 37），所以本份不给它们那一段区间里的键。");
    f.notes.push_back(
        "★ 形态键为什么在 615 ★：删掉末帧那两条骨键之后，剩下的骨键最高只到 600 ⇒ 活范围的新值"
        "**只能**由形态段（615）给出。这条把「活范围要算进形态段」变成一个可判定的数。");
    f.notes.push_back(
        "★ 名字段不是合法 CP932 的记录 ★：有两条记录的 15 字节名字段不是合法的 CP932 序列（读侧必须把"
        "原字节**原样带走**：解码成 UTF-8 再编码回去不是同一批字节）。它们落在帧 605 / 608 上，"
        "不在任何一条判据会点到的帧上。");
    f.notes.push_back(
        "★ 服务票：17（撤销末帧的键 ⇒ 范围长回去）/ 20（工程文件里的编辑后动作 + 记录 vs 活值）/ "
        "33（范围重算 + 形态段必须计入）/ 36（活帧域收缩）。");
    // 排程：骨名与帧域和 content-rich 同一套（稀疏 + 局部稠密），只有末帧上**只留两条**骨键。
    const auto zero_then = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        return out;
    };
    const auto zero_then_end = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        out.push_back(620);              // 末帧上**也有键**（本份只有两条骨轨走到这里）
        return out;
    };
    const std::vector<ContentBoneSchedule> schedule = {
        {"左足ＩＫ", zero_then({300})},
        {"センター", zero_then_end(frames_step(480, 540, 2))},   // 局部稠密（逐 2 帧）
        {"上半身", zero_then(frames_step(20, 600, 20))},
        {"頭", zero_then_end({})},                               // 稀疏：只有两个端点，**其中一个就是末帧**
        {"左腕", zero_then(frames_step(50, 550, 50))},
        {"左ひじ", zero_then(frames_step(40, 600, 40))},
        {"左手首", zero_then({100, 250, 380, 500})},
        {"全ての親", zero_then({310})},
        {"左つま先", zero_then({310})},
        {"首", zero_then({310})},
        {"左ひざ", {0}},
        {"左足首", {0}},
    };
    // 名字段不是合法 CP932 的那两条（唯一帧 ⇒ 槽位无歧义；它们的**名字**对文件字节没有意义 ——
    // raw_name_field 会被原样写出去）。
    const std::uint32_t kBadNameFrames[] = {605, 608};
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    for (std::uint32_t frame : kBadNameFrames) {
        Pending item;
        item.bone_slot = schedule.size();    // = 「不是排程里的那 12 条轨」
        item.frame = frame;
        item.salt = salt++;
        pending.push_back(item);
    }
    // stable_sort：同一帧内保持骨表顺序（= 一份确定的交错），跨帧按帧号升序（记录按帧号铺平）。
    std::stable_sort(pending.begin(), pending.end(), [](const Pending& a, const Pending& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = "内容豊富";   // = 复用那份 PMX 的模型名（VMD 的模型名字段只是说明性的）
    for (const Pending& item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c) curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        // 帧 0 的键一律用**规范块**（同一份文件里两种块都在 ⇒ 判据能区分「原字节」与「规范重建」）。
        const bool non_canonical = item.frame != 0;
        const std::string name = item.bone_slot < schedule.size() ? schedule[item.bone_slot].name : std::string();
        io::VmdBoneKey key = content_key(name, item.frame, x, y, z, curves, item.salt, non_canonical);
        if (item.bone_slot == schedule.size()) {
            // 语义部分 = 两个**不是合法 CP932 的**字节（0xeb 0xff 这个配对在 CP932 里没有映射）⇒
            // 「解码再编码回去」不是同一批字节，读侧只能把原字节带着（io::VmdBoneKey::raw_name_field）。
            static const std::uint8_t kBadName[io::kVmdNameFieldSize] = {0xeb, 0xff, 0, 0, 0, 0, 0, 0,
                                                                         0,    0,    0, 0, 0, 0, 0};
            key.raw_name_field.assign(kBadName, kBadName + io::kVmdNameFieldSize);
        }
        vmd.bone_keys.push_back(key);
    }
    // IK 开关键：帧 0 关 / 帧 300 开 / 帧 **610** 关（**不是**末帧 —— 末帧上只剩骨键，范围才收得小）。
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = "左足ＩＫ";
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 610;
    vmd.ik_keys.push_back(ik2);
    // 形态键：帧 615（> 剩下那批骨键的最高帧 600 ⇒ 收缩之后的新末帧只能是它）。
    io::VmdMorphKey morph;
    morph.morph_name = kFixtureMorphName;   // = 复用那份 PMX 的形态名
    morph.frame = 615;
    morph.weight = 1.0f;
    vmd.morph_keys.push_back(morph);
    f.vmd = vmd;
    return f;
}

std::vector<Fixture> make_fixtures() {
    // 前 7 条是既有的（顺序**不能动**：make_malformed() 用下标 3 / 6 定位它们的字节）；
    // 后面的是下一轮真值采集用的新资源（票 C3 / C5 / 14 / 16）。
    return {make_single_body_drop(),  make_single_joint_pendulum(), make_chain_hang(),
            make_single_leg_ik(),     make_append_chain(),         make_collision_pair(),
            make_pmx21_soft_body(),
            make_append_translate(),  make_ik_toggle(true, true, "ik-toggle-on"),
            make_ik_toggle(false, true, "ik-toggle-off"),
            make_deform_after_physics(), make_sdef_skin(),
            make_pendulum_tilt(),     make_pendulum_free(),
            // plan §21.4 第 8 条 / 票 24：**干净通道**（cams=0）的 IK 开关对照 —— 与上面那两份
            // 除相机段外逐字节相同。测「相机段之后的段」（IK 段）只能用这两份。
            // 追加在**末尾**：前面的下标被 make_malformed() 钉着（见上面的注释）。
            make_ik_toggle(true, false, "ik-toggle-on-nocam"),
            make_ik_toggle(false, false, "ik-toggle-off-nocam"),
            // 相机段的**合法**载体：只含相机段的那一份（模型动作不再带相机帧）。
            make_camera_motion(),
            // 票 39：付与子**自己带非单位动画键**（旋转支 + 平移支）。追加在**末尾**：前面的下标被
            // make_malformed() 钉着（见上面的注释），而且既有样机的字节一个都不许动。
            make_append_keys(),
            // 票 43：近可及 IK（d/L 0.60 → 0.96）的两份**逐帧稠密目标扫描**动作。同样追加在**末尾**
            // （前面的下标被 make_malformed() 钉着；既有样机的字节一个都不许动）。
            // 两份都 has_pmx=false：A 复用仓库内的 single-leg-ik.pmx（膝限位形状与 miku 相同、
            // 已有真值），B 是给 .dsh/tda/miku.pmx（不入库）用的同一条排程。
            make_single_leg_ik_near_reach(),
            make_miku_leg_ik_near_reach(),
            // 票 43b：把目标方向搬进 theta 悬崖（B-theta3.75 / B-theta6.40 / A-theta10）。
            // 同样追加在**末尾**（前面的下标被 make_malformed() 钉着；既有样机的字节一个都不许动）。
            make_single_leg_ik_near_reach_theta10(),
            make_miku_leg_ik_near_reach_theta3p75(),
            make_miku_leg_ik_near_reach_theta6p40(),
            // 票 55：上面那 7 条既有样机与它们的下标（make_malformed 用下标 3/6 定位字节）**一个都不许动**
            // ⇒ 新样机一律追加在**末尾**。
            // content-rich 是「内容丰富的入库动作」样机（16 骨 / 帧域 0..620 / 交错记录 / 非规范块）；
            // degenerate-clamp 是「零厚度盒 + 持续穿透 + 夹取 + 合法极端值」样机。
            make_content_rich(),
            make_degenerate_clamp(),
            // two-key-attribution：**只贡献动作**（has_pmx=false，复用单脚样机的 PMX）—— 人工 MMD 采集
            // 「两根键的曲线归属」的输入；它的判据只判结构，归属本身等采集。
            make_two_key_attribution(),
            // 票 55b：shrinkable-tail —— 「内容丰富 + 可收缩的尾巴」（has_pmx=false，复用 content-rich 的
            // PMX）。同样是**追加在末尾**（前面的下标被 make_malformed() 钉着）。
            make_shrinkable_tail()};
}

}  // namespace fixtures
}  // namespace mmdm
