// PMX（2.0 / 2.1）的**文件级**模型 + 写侧（票 02）。
//
// 分层契约（plan §2）：这里只描述 PMX 字节流里的字段，**不是**内部场景模型。
// 写侧归票 02，读侧归票 03，两边复用同一批结构体。
//
// 字节布局来源（只读参考，没有直接复制代码）：
//   - MMDBridge MikuMikuFormats/Pmx.h、Pmx.cpp（CC0）—— 字段顺序与分支条件
//   - mmd_tools core/pmx/__init__.py —— 有分歧处用它裁决（IK 链接：先最小后最大）
//   - 真实模型 （已移除的本机第三方见证现场）（（数量按政策移除））—— 按本文件的布局从字节 0 走到
//     末尾**全通**（consumed 的字节数按政策移除；见 src/io/README.md 的「PMX 布局实证」一节）
//
// 确定性：write_pmx 绝不写时间戳/随机数/未初始化字节；同一输入 → 逐位相同的输出。
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace io {

// 文件头设置：编码方式、追加 UV 数、各索引宽度（1/2/4 字节）。
enum class PmxEncoding : std::uint8_t { Utf16Le = 0, Utf8 = 1 };

struct PmxSetting {
    PmxEncoding encoding = PmxEncoding::Utf16Le;
    std::uint8_t additional_uv = 0;
    std::uint8_t vertex_index_size = 2;
    std::uint8_t texture_index_size = 1;
    std::uint8_t material_index_size = 1;
    std::uint8_t bone_index_size = 1;
    std::uint8_t morph_index_size = 1;
    std::uint8_t rigidbody_index_size = 1;
};

// 骨骼标志位（PMX 规范）。名字取 mmd_tools 的字段名，避免歧义。
namespace pmx_bone_flag {
constexpr std::uint16_t kTailIsBone = 0x0001;        // 有：接続先は骨。无：座標オフセット
constexpr std::uint16_t kRotatable = 0x0002;
constexpr std::uint16_t kMovable = 0x0004;
constexpr std::uint16_t kVisible = 0x0008;
constexpr std::uint16_t kControllable = 0x0010;
constexpr std::uint16_t kIk = 0x0020;
constexpr std::uint16_t kAppendRotate = 0x0100;      // 回転付与
constexpr std::uint16_t kAppendMove = 0x0200;        // 移動付与
constexpr std::uint16_t kFixedAxis = 0x0400;         // 軸固定
constexpr std::uint16_t kLocalAxis = 0x0800;         // ローカル軸
constexpr std::uint16_t kDeformAfterPhysics = 0x1000;  // 物理後変形
constexpr std::uint16_t kExternalParent = 0x2000;    // 外部親変形（key）
}  // namespace pmx_bone_flag

enum class PmxSkinningType : std::uint8_t {
    BDef1 = 0,
    BDef2 = 1,
    BDef4 = 2,
    // SDEF：写侧**不再**拒绝（票 C3/C5 的资源准备）。PMX 里 SDEF 顶点 = 2 个骨索引 + 1 个权重 +
    // C / R0 / R1 各 3 个 float（比 BDEF2 多 9 个 float）。取值理由见
    // src/fixtures/fixture_specs.cpp 的 make_sdef_skin()（可直接复核）。
    SDef = 3,
    QDef = 4,   // 写侧不支持（只读；本轮没有 QDEF 的采集需求）
};

struct PmxSkinning {
    PmxSkinningType type = PmxSkinningType::BDef1;
    std::int32_t bone_index[4] = {-1, -1, -1, -1};
    float bone_weight[4] = {1.0f, 0.0f, 0.0f, 0.0f};
    float sdef_c[3] = {0.0f, 0.0f, 0.0f};
    float sdef_r0[3] = {0.0f, 0.0f, 0.0f};
    float sdef_r1[3] = {0.0f, 0.0f, 0.0f};
};

struct PmxVertex {
    float position[3] = {0.0f, 0.0f, 0.0f};
    float normal[3] = {0.0f, 0.0f, 0.0f};
    float uv[2] = {0.0f, 0.0f};
    // 追加 UV：长度应为 setting.additional_uv * 4（每个追加 UV 是 4 个 float）。
    std::vector<float> additional_uv;
    PmxSkinning skinning;
    float edge = 1.0f;
};

struct PmxMaterial {
    std::string name;
    std::string name_en;
    float diffuse[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float specular[3] = {0.0f, 0.0f, 0.0f};
    float specularity = 0.0f;
    float ambient[3] = {0.0f, 0.0f, 0.0f};
    std::uint8_t draw_flag = 0;
    float edge_color[4] = {0.0f, 0.0f, 0.0f, 1.0f};
    float edge_size = 0.0f;
    std::int32_t diffuse_texture_index = -1;
    std::int32_t sphere_texture_index = -1;
    std::uint8_t sphere_mode = 0;
    // common_toon = 1 时 toon_texture_index 在文件里是 1 字节（共享 toon 编号）。
    std::uint8_t common_toon = 0;
    std::int32_t toon_texture_index = -1;
    std::string memo;
    std::int32_t index_count = 0;  // 本材质的面索引个数（3 的倍数）
};

struct PmxIkLink {
    std::int32_t bone_index = -1;
    bool angle_limit = false;
    // 文件里先写最小、再写最大（mmd_tools 的顺序；mmdbridge 读侧写反了）。
    float limit_min[3] = {0.0f, 0.0f, 0.0f};
    float limit_max[3] = {0.0f, 0.0f, 0.0f};
};

struct PmxBone {
    std::string name;
    std::string name_en;
    float position[3] = {0.0f, 0.0f, 0.0f};
    std::int32_t parent_index = -1;
    std::int32_t layer = 0;
    std::uint16_t flags = pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable |
                          pmx_bone_flag::kVisible | pmx_bone_flag::kControllable;
    float tail_offset[3] = {0.0f, 1.0f, 0.0f};  // flags 无 kTailIsBone 时用
    std::int32_t tail_bone_index = -1;           // flags 有 kTailIsBone 时用
    std::int32_t append_parent_index = -1;       // 付与親
    float append_weight = 0.0f;                  // 付与率
    float fixed_axis[3] = {1.0f, 0.0f, 0.0f};
    float local_axis_x[3] = {1.0f, 0.0f, 0.0f};
    float local_axis_y[3] = {0.0f, 1.0f, 0.0f};
    std::int32_t external_key = 0;
    std::int32_t ik_target_bone_index = -1;
    std::int32_t ik_loop = 0;
    float ik_angle_limit = 0.0f;  // 弧度
    std::vector<PmxIkLink> ik_links;
};

enum class PmxMorphCategory : std::uint8_t { System = 0, Eyebrow = 1, Eye = 2, Mouth = 3, Other = 4 };

enum class PmxMorphType : std::uint8_t {
    Group = 0,
    Vertex = 1,
    Bone = 2,
    Uv = 3,
    AdditionalUv1 = 4,
    AdditionalUv2 = 5,
    AdditionalUv3 = 6,
    AdditionalUv4 = 7,
    Material = 8,  // 写侧暂不支持（只读）
    Flip = 9,
    Impulse = 10,
};

struct PmxMorphGroupOffset { std::int32_t morph_index = -1; float weight = 0.0f; };
struct PmxMorphVertexOffset { std::int32_t vertex_index = -1; float offset[3] = {0.0f, 0.0f, 0.0f}; };
struct PmxMorphUvOffset { std::int32_t vertex_index = -1; float offset[4] = {0.0f, 0.0f, 0.0f, 0.0f}; };
struct PmxMorphBoneOffset {
    std::int32_t bone_index = -1;
    float translation[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};
};
struct PmxMorphFlipOffset { std::int32_t morph_index = -1; float value = 0.0f; };
struct PmxMorphImpulseOffset {
    std::int32_t rigidbody_index = -1;
    bool local = false;
    float velocity[3] = {0.0f, 0.0f, 0.0f};
    float torque[3] = {0.0f, 0.0f, 0.0f};
};

struct PmxMorph {
    std::string name;
    std::string name_en;
    PmxMorphCategory category = PmxMorphCategory::Other;
    PmxMorphType type = PmxMorphType::Vertex;
    // 只有与 type 对应的那个 vector 会被写出（偏移个数 = 它的 size）。
    std::vector<PmxMorphGroupOffset> group_offsets;
    std::vector<PmxMorphVertexOffset> vertex_offsets;
    std::vector<PmxMorphBoneOffset> bone_offsets;
    std::vector<PmxMorphUvOffset> uv_offsets;
    std::vector<PmxMorphFlipOffset> flip_offsets;
    std::vector<PmxMorphImpulseOffset> impulse_offsets;
};

struct PmxFrameElement {
    // 0 = 骨骼（用 bone_index_size），1 = 形态（用 morph_index_size）。
    std::uint8_t target = 0;
    std::int32_t index = -1;
};

struct PmxFrame {
    std::string name;
    std::string name_en;
    // 0 = 通常枠，1 = 特殊枠（Root / 表情 / IK。真实模型里 Root 与表情都是 1）。
    std::uint8_t special_flag = 0;
    std::vector<PmxFrameElement> elements;
};

enum class PmxShape : std::uint8_t { Sphere = 0, Box = 1, Capsule = 2 };

enum class PmxPhysicsMode : std::uint8_t {
    Static = 0,                     // 剛体追従（静态）
    Dynamic = 1,                    // 物理演算
    DynamicWithBonePosition = 2,    // 物理演算 + ボーン位置合わせ
};

struct PmxRigidBody {
    std::string name;
    std::string name_en;
    std::int32_t bone_index = -1;
    std::uint8_t group = 0;         // 碰撞组 0..15
    std::uint16_t mask = 0xffff;    // 碰撞掩码（按组位）
    PmxShape shape = PmxShape::Sphere;
    float size[3] = {0.5f, 0.5f, 0.5f};
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};  // 弧度
    float mass = 1.0f;
    float move_damping = 0.0f;
    float rotation_damping = 0.0f;
    float restitution = 0.0f;   // 反発力
    float friction = 0.0f;      // 摩擦力
    PmxPhysicsMode mode = PmxPhysicsMode::Dynamic;
};

// PMX 规范的关节类型字节（2.0/2.1 一致）：0..5 连续，Slider = 4、Hinge = 5。
// 票 02 返工前这里写成 5/6，比规范多一格：写出来的样机带着越界字节 6，
// 被读取器（nanoem）归一成 -1 之后语义就丢了（票 03/05 都实测到过）。
enum class PmxJointType : std::uint8_t {
    Generic6DofSpring = 0,
    Generic6Dof = 1,
    Point2Point = 2,
    ConeTwist = 3,
    Slider = 4,
    Hinge = 5,
};

struct PmxJoint {
    std::string name;
    std::string name_en;
    PmxJointType type = PmxJointType::Generic6DofSpring;
    std::int32_t rigidbody_a = -1;   // 剛体A
    std::int32_t rigidbody_b = -1;   // 剛体B
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};
    float translation_limit_min[3] = {0.0f, 0.0f, 0.0f};
    float translation_limit_max[3] = {0.0f, 0.0f, 0.0f};
    float rotation_limit_min[3] = {0.0f, 0.0f, 0.0f};
    float rotation_limit_max[3] = {0.0f, 0.0f, 0.0f};
    float spring_translation[3] = {0.0f, 0.0f, 0.0f};
    float spring_rotation[3] = {0.0f, 0.0f, 0.0f};
};

// PMX 2.1 软体段。字段顺序来自 PMX 2.1 规范；mmdbridge 的 Pmx.h 有同名成员，
// 但它的 Read 没实现（注释掉了），所以这里只以规范为准。
namespace pmx_soft_body_flag {
constexpr std::uint8_t kBLnk = 0x01;
constexpr std::uint8_t kCluster = 0x02;
constexpr std::uint8_t kLink = 0x04;
}  // namespace pmx_soft_body_flag

struct PmxSoftBodyAnchor {
    std::int32_t rigidbody_index = -1;
    std::int32_t vertex_index = -1;
    bool near_mode = false;
};

struct PmxSoftBody {
    std::string name;
    std::string name_en;
    std::uint8_t shape = 0;          // 0 = 三角メッシュ, 1 = ロープ
    std::int32_t material_index = -1;
    std::uint8_t group = 0;
    std::uint16_t mask = 0xffff;
    std::uint8_t flags = pmx_soft_body_flag::kBLnk | pmx_soft_body_flag::kCluster |
                         pmx_soft_body_flag::kLink;
    std::int32_t blink_distance = 0;
    std::int32_t cluster_count = 0;
    float total_mass = 1.0f;
    float collision_margin = 0.0f;
    std::int32_t aero_model = 0;
    float vcf = 1.0f, dp = 0.0f, dg = 0.0f, lf = 0.0f, pr = 0.0f, vc = 0.0f;
    float df = 0.0f, mt = 0.0f, chr = 0.0f, khr = 0.0f, shr = 0.0f, ahr = 0.0f;
    float srhr_cl = 0.0f, skhr_cl = 0.0f, sshr_cl = 0.0f;
    float sr_splt_cl = 0.0f, sk_splt_cl = 0.0f, ss_splt_cl = 0.0f;
    std::int32_t v_it = 0, p_it = 0, d_it = 0, c_it = 0;
    float lst = 0.0f, ast = 0.0f, vst = 0.0f;
    std::vector<PmxSoftBodyAnchor> anchors;
    std::vector<std::int32_t> pinned_vertices;
};

struct PmxFile {
    float version = 2.0f;  // 只写 2.0 或 2.1
    PmxSetting setting;
    std::string model_name;
    std::string model_name_en;
    // model_comment 就是「文件头说明」：样机把自己的用途写在这里。
    std::string model_comment;
    std::string model_comment_en;
    std::vector<PmxVertex> vertices;
    std::vector<std::int32_t> indices;  // 顶点索引（三角形列表）
    std::vector<std::string> textures;
    std::vector<PmxMaterial> materials;
    std::vector<PmxBone> bones;
    std::vector<PmxMorph> morphs;
    std::vector<PmxFrame> frames;
    std::vector<PmxRigidBody> rigid_bodies;
    std::vector<PmxJoint> joints;
    std::vector<PmxSoftBody> soft_bodies;
};

// 各段在写出的字节流里的起始偏移。畸变样机（在骨骼段中间截断）靠它定位。
struct PmxLayout {
    std::size_t header = 0;
    std::size_t model_info = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::size_t textures = 0;
    std::size_t materials = 0;
    std::size_t bones = 0;
    std::size_t morphs = 0;
    std::size_t frames = 0;
    std::size_t rigid_bodies = 0;
    std::size_t joints = 0;
    std::size_t soft_bodies = 0;
    std::size_t end = 0;
};

// 写出到内存 / 文件。layout 非空时回填各段偏移。
bool write_pmx_bytes(const PmxFile& model, std::vector<std::uint8_t>& out, std::string* err = nullptr,
                     PmxLayout* layout = nullptr);
bool write_pmx(const std::string& path, const PmxFile& model, std::string* err = nullptr,
               PmxLayout* layout = nullptr);

}  // namespace io
}  // namespace mmdm
