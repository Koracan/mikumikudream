module;

#include <cstddef>
#include <cstdint>
#include <expected>
#include <string>
#include <vector>

export module mmdm.pmx;

import mmdm.model;

export namespace mmdm {
namespace io {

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

namespace pmx_bone_flag {
constexpr std::uint16_t kTailIsBone = 0x0001;
constexpr std::uint16_t kRotatable = 0x0002;
constexpr std::uint16_t kMovable = 0x0004;
constexpr std::uint16_t kVisible = 0x0008;
constexpr std::uint16_t kControllable = 0x0010;
constexpr std::uint16_t kIk = 0x0020;
constexpr std::uint16_t kAppendRotate = 0x0100;
constexpr std::uint16_t kAppendMove = 0x0200;
constexpr std::uint16_t kFixedAxis = 0x0400;
constexpr std::uint16_t kLocalAxis = 0x0800;
constexpr std::uint16_t kDeformAfterPhysics = 0x1000;
constexpr std::uint16_t kExternalParent = 0x2000;
}

enum class PmxSkinningType : std::uint8_t {
    BDef1 = 0,
    BDef2 = 1,
    BDef4 = 2,
    SDef = 3,
    QDef = 4,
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
    std::uint8_t common_toon = 0;
    std::int32_t toon_texture_index = -1;
    std::string memo;
    std::int32_t index_count = 0;
};

struct PmxIkLink {
    std::int32_t bone_index = -1;
    bool angle_limit = false;
    float limit_min[3] = {0.0f, 0.0f, 0.0f};
    float limit_max[3] = {0.0f, 0.0f, 0.0f};
};

struct PmxBone {
    std::string name;
    std::string name_en;
    float position[3] = {0.0f, 0.0f, 0.0f};
    std::int32_t parent_index = -1;
    std::int32_t layer = 0;
    std::uint16_t flags =
        pmx_bone_flag::kRotatable | pmx_bone_flag::kMovable | pmx_bone_flag::kVisible | pmx_bone_flag::kControllable;
    float tail_offset[3] = {0.0f, 1.0f, 0.0f};
    std::int32_t tail_bone_index = -1;
    std::int32_t append_parent_index = -1;
    float append_weight = 0.0f;
    float fixed_axis[3] = {1.0f, 0.0f, 0.0f};
    float local_axis_x[3] = {1.0f, 0.0f, 0.0f};
    float local_axis_y[3] = {0.0f, 1.0f, 0.0f};
    std::int32_t external_key = 0;
    std::int32_t ik_target_bone_index = -1;
    std::int32_t ik_loop = 0;
    float ik_angle_limit = 0.0f;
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
    Material = 8,
    Flip = 9,
    Impulse = 10,
};

struct PmxMorphGroupOffset {
    std::int32_t morph_index = -1;
    float weight = 0.0f;
};
struct PmxMorphVertexOffset {
    std::int32_t vertex_index = -1;
    float offset[3] = {0.0f, 0.0f, 0.0f};
};
struct PmxMorphUvOffset {
    std::int32_t vertex_index = -1;
    float offset[4] = {0.0f, 0.0f, 0.0f, 0.0f};
};
//   材质形态的那一格：operation 是 PMX 的那两个数（0 乘算、1 加算），其余每一格都是它要挪到的那个值。
//   每一格的默认值是乘算那一档的"这一格不动"（1），于是只写它真要动的那几行就够了。
struct PmxMorphMaterialOffset {
    std::int32_t material_index = -1;
    std::uint8_t operation = 0;
    //   PMX 的漫反射是 rgba 四格：第四格是不透明度，与颜色同一格。
    float diffuse[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float specular[3] = {1.0f, 1.0f, 1.0f};
    float specularity = 1.0f;
    float ambient[3] = {1.0f, 1.0f, 1.0f};
    float edge_color[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float edge_size = 1.0f;
    float texture_blend[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float sphere_blend[4] = {1.0f, 1.0f, 1.0f, 1.0f};
    float toon_blend[4] = {1.0f, 1.0f, 1.0f, 1.0f};
};

struct PmxMorphBoneOffset {
    std::int32_t bone_index = -1;
    float translation[3] = {0.0f, 0.0f, 0.0f};
    float rotation[4] = {0.0f, 0.0f, 0.0f, 1.0f};
};
struct PmxMorphFlipOffset {
    std::int32_t morph_index = -1;
    float value = 0.0f;
};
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
    std::vector<PmxMorphGroupOffset> group_offsets;
    std::vector<PmxMorphVertexOffset> vertex_offsets;
    std::vector<PmxMorphBoneOffset> bone_offsets;
    std::vector<PmxMorphMaterialOffset> material_offsets;
    std::vector<PmxMorphUvOffset> uv_offsets;
    std::vector<PmxMorphFlipOffset> flip_offsets;
    std::vector<PmxMorphImpulseOffset> impulse_offsets;
};

struct PmxFrameElement {
    std::uint8_t target = 0;
    std::int32_t index = -1;
};

struct PmxFrame {
    std::string name;
    std::string name_en;
    std::uint8_t special_flag = 0;
    std::vector<PmxFrameElement> elements;
};

enum class PmxShape : std::uint8_t { Sphere = 0, Box = 1, Capsule = 2 };

enum class PmxPhysicsMode : std::uint8_t {
    Static = 0,
    Dynamic = 1,
    DynamicWithBonePosition = 2,
};

struct PmxRigidBody {
    std::string name;
    std::string name_en;
    std::int32_t bone_index = -1;
    std::uint8_t group = 0;
    std::uint16_t mask = 0xffff;
    PmxShape shape = PmxShape::Sphere;
    float size[3] = {0.5f, 0.5f, 0.5f};
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};
    float mass = 1.0f;
    float move_damping = 0.0f;
    float rotation_damping = 0.0f;
    float restitution = 0.0f;
    float friction = 0.0f;
    PmxPhysicsMode mode = PmxPhysicsMode::Dynamic;
};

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
    std::int32_t rigidbody_a = -1;
    std::int32_t rigidbody_b = -1;
    float position[3] = {0.0f, 0.0f, 0.0f};
    float rotation[3] = {0.0f, 0.0f, 0.0f};
    float translation_limit_min[3] = {0.0f, 0.0f, 0.0f};
    float translation_limit_max[3] = {0.0f, 0.0f, 0.0f};
    float rotation_limit_min[3] = {0.0f, 0.0f, 0.0f};
    float rotation_limit_max[3] = {0.0f, 0.0f, 0.0f};
    float spring_translation[3] = {0.0f, 0.0f, 0.0f};
    float spring_rotation[3] = {0.0f, 0.0f, 0.0f};
};

namespace pmx_soft_body_flag {
constexpr std::uint8_t kBLnk = 0x01;
constexpr std::uint8_t kCluster = 0x02;
constexpr std::uint8_t kLink = 0x04;
}

struct PmxSoftBodyAnchor {
    std::int32_t rigidbody_index = -1;
    std::int32_t vertex_index = -1;
    bool near_mode = false;
};

struct PmxSoftBody {
    std::string name;
    std::string name_en;
    std::uint8_t shape = 0;
    std::int32_t material_index = -1;
    std::uint8_t group = 0;
    std::uint16_t mask = 0xffff;
    std::uint8_t flags = pmx_soft_body_flag::kBLnk | pmx_soft_body_flag::kCluster | pmx_soft_body_flag::kLink;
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
    float version = 2.0f;
    PmxSetting setting;
    std::string model_name;
    std::string model_name_en;
    std::string model_comment;
    std::string model_comment_en;
    std::vector<PmxVertex> vertices;
    std::vector<std::int32_t> indices;
    std::vector<std::string> textures;
    std::vector<PmxMaterial> materials;
    std::vector<PmxBone> bones;
    std::vector<PmxMorph> morphs;
    std::vector<PmxFrame> frames;
    std::vector<PmxRigidBody> rigid_bodies;
    std::vector<PmxJoint> joints;
    std::vector<PmxSoftBody> soft_bodies;
};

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

bool write_pmx_bytes(const PmxFile &model, std::vector<std::uint8_t> &out, std::string *err = nullptr,
                     PmxLayout *layout = nullptr);
bool write_pmx(const std::string &path, const PmxFile &model, std::string *err = nullptr, PmxLayout *layout = nullptr);

}
}

export namespace mmdm {

struct LoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;
    double convert_ms = 0.0;
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

//   The identity of a file as it stands on disk right now: the path, how many bytes it holds, and when it was
//   written. A cache keyed on this answers "the same file" without reading a digest of the content.
std::expected<AssetKey, std::string> asset_key_of(const std::string &path);

//   Parse one file into the immutable half. The key is the caller's: the caller already had to recognise the
//   file before it could decide to parse it, so the key is computed once, at that door.
bool load_model_asset(const AssetKey &key, ModelAsset &out, std::string &error, LoadStats *stats = nullptr);

//   Parse one file and hand back an instance that owns its own copy of that half (the readers that hold one
//   model and no session go through here; a session hands its instances the shared half instead).
//   The one read door of a model file: the asset it holds, already keyed by the file it came from.
bool load_model_file(const std::string &path, ModelAsset &out, std::string &error, LoadStats *stats = nullptr);

//   How many model files this process has parsed through the door above (a file parsed twice is two). It is
//   the count of the parse itself, so a cache that answers without parsing does not move it.
long long model_parses();

}
