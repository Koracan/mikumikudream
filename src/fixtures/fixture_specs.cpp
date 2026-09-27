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

// 每个样机都带一份动作：骨骼键 + 相机轨 + IK 开关键，覆盖 VMD 的几类字段。
io::VmdFile make_basic_motion(const std::string& model_name, const std::string& bone, std::uint32_t last_frame) {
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
    add_camera_track(vmd, last_frame);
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
                                    std::uint32_t last_frame, float x, float y, float z) {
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
    add_camera_track(vmd, last_frame);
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
    f.vmd = make_translation_motion(m.model_name, original_bone_name(m, "root"), 30, 0.0f, 0.7f, 0.0f);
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
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "pivot"), 40);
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
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "anchor"), 60);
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
    // 让 IK 真的动起来：把 IK 骨往下、往前拖（踝要跟着走）。
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "leg_ik"), 30);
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
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "parent"), 20);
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
    f.vmd = make_basic_motion(f.pmx.model_name, original_bone_name(f.pmx, "root"), 30);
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
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "cloth"), 30);
    io::VmdMorphKey morph_key;
    morph_key.morph_name = "フリップ";
    morph_key.frame = 10;
    morph_key.weight = 1.0f;
    vmd.morph_keys.push_back(morph_key);
    f.vmd = vmd;
    return f;
}

std::vector<Fixture> make_fixtures() {
    return {make_single_body_drop(),  make_single_joint_pendulum(), make_chain_hang(),
            make_single_leg_ik(),     make_append_chain(),         make_collision_pair(),
            make_pmx21_soft_body()};
}

}  // namespace fixtures
}  // namespace mmdm
