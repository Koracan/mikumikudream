#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {

struct Vec2 {
    float x = 0.0f, y = 0.0f;
};
struct Vec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};
struct Vec4 {
    float x = 0.0f, y = 0.0f, z = 0.0f, w = 0.0f;
};

using FrameIndex = std::int32_t;
using BoneIndex = int;

constexpr int kTimelineFPS = 30;
constexpr int kMaxVertexBoneWeights = 4;

struct Timeline {
    int fps = kTimelineFPS;
    FrameIndex start = 0;
    FrameIndex end = 0;
    FrameIndex length() const { return end >= start ? end - start + 1 : 0; }
};

struct IkJointLimit {
    BoneIndex bone = -1;
    bool has_angle_limit = false;
    Vec3 lower_limit, upper_limit;
};

struct BoneAppend {
    BoneIndex parent = -1;
    float ratio = 0.0f;
    bool translation = false;
    bool orientation = false;
    bool local = false;
    bool external = false;
};

struct BoneIk {
    bool enabled = false;
    BoneIndex target = -1;
    int iteration_count = 0;
    float angle_limit = 0.0f;
    std::vector<IkJointLimit> joint_limits;
};

struct Bone {
    std::string name;
    std::string name_en;
    BoneIndex index = -1;
    BoneIndex parent = -1;
    int deform_layer = 0;
    Vec3 origin;

    bool movable = true;
    bool rotateable = true;
    bool visible = true;
    bool user_handleable = true;
    bool deform_after_physics = false;

    BoneAppend append;
    BoneIk ik;

    bool has_connection_bone = false;
    BoneIndex connection_bone = -1;
    Vec3 connection_offset;

    bool has_fixed_axis = false;
    Vec3 fixed_axis;
    bool has_local_axes = false;
    Vec3 local_x_axis, local_z_axis;
};

struct DeformSkeleton {
    std::vector<Bone> bones;

    BoneIndex find(const std::string &name) const {
        for (std::size_t i = 0; i < bones.size(); i++) {
            if (bones[i].name == name)
                return static_cast<BoneIndex>(i);
        }
        return -1;
    }
    const Bone *at(BoneIndex index) const {
        return (index >= 0 && static_cast<std::size_t>(index) < bones.size()) ? &bones[static_cast<std::size_t>(index)]
                                                                              : nullptr;
    }
};

enum class VertexBoneType { Unknown = -1, Bdef1 = 0, Bdef2 = 1, Bdef4 = 2, Sdef = 3, Qdef = 4 };
const char *vertex_bone_type_name(VertexBoneType type);

struct VertexBoneWeight {
    BoneIndex bone = -1;
    float weight = 0.0f;
};

struct Vertex {
    Vec3 origin, normal;
    Vec2 texcoord;
    float edge_scale = 1.0f;
    VertexBoneType bone_type = VertexBoneType::Unknown;
    std::array<VertexBoneWeight, kMaxVertexBoneWeights> bone_weights;
    int num_bone_weights = 0;
    Vec3 sdef_c, sdef_r0, sdef_r1;
};

struct Texture {
    std::string path;
};

struct Material {
    std::string name, name_en;
    Vec4 diffuse;
    Vec3 ambient, specular;
    float specular_power = 0.0f;
    Vec3 edge_color;
    float edge_size = 0.0f;
    int diffuse_texture = -1, sphere_texture = -1;
    int sphere_mode = 0;
    int toon_texture = -1;
    bool toon_is_shared = true;
    bool edge_enabled = false;
    bool culling_disabled = false;
    bool casting_shadow = true;
    bool casting_shadow_map = true;
    bool shadow_map_enabled = true;
    bool vertex_color_enabled = false;
    bool point_draw = false, line_draw = false;
    std::uint32_t vertex_index_count = 0;
};

enum class MorphCategory { Unknown = -1, System = 0, Eyebrow = 1, Eye = 2, Mouth = 3, Other = 4 };
enum class MorphType {
    Unknown = -1,
    Group = 0,
    Vertex = 1,
    Bone = 2,
    Texture = 3,
    Uv1 = 4,
    Uv2 = 5,
    Uv3 = 6,
    Uv4 = 7,
    Material = 8,
    Flip = 9,
    Impulse = 10,
};
const char *morph_category_name(MorphCategory category);
const char *morph_type_name(MorphType type);
//  这一种形态被权重驱动之后会不会改变画面：顶点形变、骨骼偏移与组形态会（三者都进求值），
//  贴图、UV、材质、翻转、脉冲这一版不求值，于是不会。求值能力长出哪一类，就改这一张表。
bool morph_type_changes_the_picture(MorphType type);

struct MorphVertexOffset {
    std::uint32_t vertex = 0;
    Vec3 offset;
};
struct MorphUvOffset {
    std::uint32_t vertex = 0;
    Vec4 offset;
};
struct MorphBoneOffset {
    BoneIndex bone = -1;
    Vec3 translation;
    Vec4 orientation;
};
struct MorphGroupOffset {
    int morph = -1;
    float weight = 0.0f;
};
struct MorphMaterialOffset {
    int material = -1;
    int operation = 0;
    Vec3 ambient, diffuse, specular, edge_color;
    float diffuse_opacity = 1.0f;
    float specular_power = 0.0f;
    float edge_opacity = 1.0f;
    float edge_size = 0.0f;
    Vec4 texture_blend, sphere_blend, toon_blend;
};
struct MorphFlipOffset {
    int morph = -1;
    float weight = 0.0f;
};
struct MorphImpulseOffset {
    int rigid_body = -1;
    bool local = false;
    Vec3 velocity, torque;
};

struct Morph {
    std::string name, name_en;
    MorphCategory category = MorphCategory::Unknown;
    MorphType type = MorphType::Unknown;
    std::vector<MorphVertexOffset> vertices;
    std::vector<MorphUvOffset> uvs;
    std::vector<MorphBoneOffset> bones;
    std::vector<MorphGroupOffset> groups;
    std::vector<MorphMaterialOffset> materials;
    std::vector<MorphFlipOffset> flips;
    std::vector<MorphImpulseOffset> impulses;
};

enum class DisplayFrameItemType { Unknown = -1, Bone = 0, Morph = 1 };

struct DisplayFrameItem {
    DisplayFrameItemType type = DisplayFrameItemType::Unknown;
    BoneIndex bone = -1;
    int morph = -1;
};
struct DisplayFrame {
    std::string name, name_en;
    bool special = false;
    std::vector<DisplayFrameItem> items;
};

enum class RigidBodyShape { Unknown = -1, Sphere = 0, Box = 1, Capsule = 2 };

enum class RigidBodyMode {
    Unknown = -1,
    FollowBone = 0,
    Physics = 1,
    PhysicsAndBone = 2,
};
const char *rigid_body_mode_name(RigidBodyMode mode);
const char *rigid_body_shape_name(RigidBodyShape shape);

struct RigidBody {
    std::string name, name_en;
    BoneIndex bone = -1;
    int collision_group = 0;
    std::uint16_t collision_mask = 0;
    RigidBodyShape shape = RigidBodyShape::Unknown;
    // 胶囊 size.y 是两半球心之间的圆柱段长（Bullet 约定，不是全高）。

    Vec3 size;
    Vec3 origin;
    Vec3 orientation;
    float mass = 0.0f;
    float linear_damping = 0.0f;
    float angular_damping = 0.0f;
    float restitution = 0.0f;
    float friction = 0.0f;
    RigidBodyMode mode = RigidBodyMode::Unknown;
    bool bone_relative_position = false;
};

enum class JointType {
    Unknown = -1,
    Spring6Dof = 0,
    Dof6 = 1,
    P2P = 2,
    ConeTwist = 3,
    Slider = 4,
    Hinge = 5,
};
const char *joint_type_name(JointType type);

struct Joint {
    std::string name, name_en;
    int rigid_body_a = -1, rigid_body_b = -1;
    Vec3 origin;
    Vec3 orientation;
    Vec3 linear_lower_limit, linear_upper_limit;
    Vec3 angular_lower_limit, angular_upper_limit;
    Vec3 linear_stiffness, angular_stiffness;
    JointType type = JointType::Unknown;
    int type_byte = -1;
};

struct SoftBodyAnchor {
    int rigid_body = -1;
    std::uint32_t vertex = 0;
    bool near_enabled = false;
};

struct SoftBody {
    std::string name, name_en;
    int shape = 0;
    int material = -1;
    int collision_group = 0;
    std::uint16_t collision_mask = 0;
    int aero_model = 0;
    int cluster_count = 0;
    float total_mass = 0.0f;
    float collision_margin = 0.0f;
    float bending_constraints_distance = 0.0f;
    int velocity_solver_iterations = 0, positions_solver_iterations = 0, drift_solver_iterations = 0,
        cluster_solver_iterations = 0;
    bool bending_constraints_enabled = false, clusters_enabled = false, randomize_constraints = false;
    std::vector<SoftBodyAnchor> anchors;
    std::vector<std::uint32_t> pinned_vertices;
};

// VMD 插值曲线每条 4 组 8 位量化参数；(20,20,107,107) 是 MMD 线性曲线。

struct InterpolationCurve {
    std::uint8_t x1 = 20, y1 = 20, x2 = 107, y2 = 107;
    bool linear() const { return x1 == 20 && y1 == 20 && x2 == 107 && y2 == 107; }
};

struct BoneKeyframe {
    FrameIndex frame = 0;
    Vec3 translation;
    Vec4 rotation;
    InterpolationCurve ix, iy, iz, irotation;
    bool physics_simulation_enabled = true;

    int file_record = -1;
    std::vector<std::uint8_t> raw_name_field;
    std::vector<std::uint8_t> raw_interpolation;
};

struct MorphKeyframe {
    FrameIndex frame = 0;
    float weight = 0.0f;
    int file_record = -1;
    std::vector<std::uint8_t> raw_name_field;
};

struct CameraKeyframe {
    FrameIndex frame = 0;
    Vec3 look_at;
    Vec3 angle;
    float distance = 0.0f;
    int fov = 0;
    bool perspective = true;
    InterpolationCurve ix, iy, iz, irotation, idistance, ifov;
};

struct IkKeyframe {
    FrameIndex frame = 0;
    bool enabled = true;
};

// 顺序 = 源文件里的原始出现顺序：VMD 只是交换格式，无损兼容承诺不重排序。

struct BoneTrack {
    std::string bone_name;
    std::vector<BoneKeyframe> keyframes;
};
struct MorphTrack {
    std::string morph_name;
    std::vector<MorphKeyframe> keyframes;
};
struct IkTrack {
    std::string bone_name;
    std::vector<IkKeyframe> keyframes;
};

// 控制器的值与骨键同义：一条键是「相对捕获位置 rest 的偏移」，活在 parent_bone 的空间里。
struct ControllerKeyframe {
    FrameIndex frame = 0;
    Vec3 position;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

// 非骨控制器自己那一份。rest 是生成时捕获的位置，活在 parent_bone 的空间里；parent_bone 空 = 世界。
// 这一帧的世界位置 = parent 的世界变换 * (rest + 键的 position)。
struct ControllerTrack {
    std::string name;
    std::string parent_bone;
    Vec3 rest;
    std::vector<ControllerKeyframe> keyframes;
};

struct Motion {
    std::string target_model_name;
    float preferred_fps = 0.0f;
    FrameIndex max_frame = 0;
    std::vector<BoneTrack> bone_tracks;
    std::vector<MorphTrack> morph_tracks;
    std::vector<IkTrack> ik_tracks;
    std::vector<ControllerTrack> controller_tracks;
    std::vector<CameraKeyframe> camera_keyframes;

    std::vector<std::uint8_t> raw_model_name_field;

    bool empty() const {
        return bone_tracks.empty() && morph_tracks.empty() && ik_tracks.empty() && controller_tracks.empty() &&
               camera_keyframes.empty();
    }
    std::size_t bone_keyframe_count() const {
        std::size_t n = 0;
        for (const auto &t : bone_tracks)
            n += t.keyframes.size();
        return n;
    }
    std::size_t morph_keyframe_count() const {
        std::size_t n = 0;
        for (const auto &t : morph_tracks)
            n += t.keyframes.size();
        return n;
    }
    std::size_t controller_keyframe_count() const {
        std::size_t n = 0;
        for (const auto &t : controller_tracks)
            n += t.keyframes.size();
        return n;
    }
};

struct BonePoseSample {
    Vec3 position;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    bool physics_driven = false;
    bool physics_position = true;
    //   这一行的写回属于哪一份姿态：发布它的那一趟写下自己发布的那一份，刚体就是按它摆上去的。世界停在原地、
    //   而同一帧的姿态又算了一遍时（拖动与数值输入那两条路），被物理驱动的骨按这一格到此刻那份姿态的刚性增量
    //   跟着走过来，而不是留在算出来时的世界位置上。
    Vec3 belongs_to_position;
    Vec4 belongs_to_rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

struct PoseChannel {
    std::vector<BonePoseSample> bones;
    FrameIndex frame = -1;

    bool published() const { return !bones.empty(); }
    bool aligned(std::size_t bone_count) const { return !bones.empty() && bones.size() == bone_count; }
};

struct SceneWarning {
    std::string code;
    std::string message;
};

struct InstanceTransform {
    Vec3 translation;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};

    bool is_identity() const {
        return translation.x == 0.0f && translation.y == 0.0f && translation.z == 0.0f && rotation.x == 0.0f &&
               rotation.y == 0.0f && rotation.z == 0.0f && rotation.w == 1.0f;
    }
};

//   一份资产的身份：路径、盘上的字节数、盘上那一版几时写的。缓存按这一份认，不按内容摘要认。
struct AssetKey {
    std::string path;
    std::uintmax_t size = 0;
    long long modified = 0;
    bool same_as(const AssetKey &other) const {
        return path == other.path && size == other.size && modified == other.modified;
    }
    std::string text() const {
        return path + "/bytes:" + std::to_string(size) + "/written:" + std::to_string(modified);
    }
};

//   解析出来的那一半：只写一次，之后只读，同一个文件装成几份实例也还是这一份。
struct ModelAsset {
    AssetKey key;
    //   会话发给这一份资产的号：同一份字节的几份实例读同一个号，两份资产各一个。
    std::size_t id = 0;
    std::string name, name_en;
    std::string comment, comment_en;
    std::string format;
    int text_encoding = 0;
    std::size_t additional_uv_count = 0;
    std::vector<std::uint8_t> source_bytes;
    DeformSkeleton skeleton;
    std::vector<Vertex> vertices;
    std::vector<std::uint32_t> indices;
    std::vector<Vec4> additional_uvs;
    std::vector<Texture> textures;
    std::vector<Material> materials;
    std::vector<Morph> morphs;
    std::vector<DisplayFrame> display_frames;
    std::vector<RigidBody> rigid_bodies;
    std::vector<Joint> joints;
    std::vector<SoftBody> soft_bodies;
    std::vector<SceneWarning> warnings;
    void warn(const std::string &code, const std::string &message) { warnings.push_back({code, message}); }
};

//   一份实例：动作、姿态、变换，加上它指向的那一份共享资产。资产那一半是只读的，读者从下面这几格取。
struct ModelInstance {
    std::shared_ptr<const ModelAsset> asset = std::make_shared<const ModelAsset>();
    std::string name, name_en;
    std::string comment, comment_en;
    std::string source_path;
    //   这一份动作的来源：读进来的那个文件；空 = 这一份的动作不是从一个文件来的。
    std::string motion_source;
    //   模型身份：随工程存下来的那个整数，与它在 Scene::models 里的下标无关（0 = 这一份还没有身份）。
    int identity = 0;

    //   资产自带的标签与计数在装配时抄一份到实例上：它们是这一份实例的名字与来源，一个字节的资产也不带。
    std::string format;
    int text_encoding = 0;
    std::size_t additional_uv_count = 0;

    InstanceTransform transform;

    PoseChannel pose;
    Motion motion;

    std::vector<SceneWarning> warnings;
    void warn(const std::string &code, const std::string &message) { warnings.push_back({code, message}); }

    const DeformSkeleton &skeleton() const { return asset->skeleton; }
    const std::vector<Vertex> &vertices() const { return asset->vertices; }
    const std::vector<std::uint32_t> &indices() const { return asset->indices; }
    const std::vector<Vec4> &additional_uvs() const { return asset->additional_uvs; }
    const std::vector<Texture> &textures() const { return asset->textures; }
    const std::vector<Material> &materials() const { return asset->materials; }
    const std::vector<Morph> &morphs() const { return asset->morphs; }
    const std::vector<DisplayFrame> &display_frames() const { return asset->display_frames; }
    const std::vector<RigidBody> &rigid_bodies() const { return asset->rigid_bodies; }
    const std::vector<Joint> &joints() const { return asset->joints; }
    const std::vector<SoftBody> &soft_bodies() const { return asset->soft_bodies; }
    const std::vector<std::uint8_t> &source_bytes() const { return asset->source_bytes; }
    const std::size_t source_byte_count() const { return asset->source_bytes.size(); }

    Vec4 additional_uv(std::size_t vertex, std::size_t k) const {
        const std::size_t n = additional_uv_count;
        const std::size_t at = vertex * n + k;
        return (n != 0 && at < asset->additional_uvs.size()) ? asset->additional_uvs[at] : Vec4{};
    }

    //   One instance's own copy of the shared half, for the probes that perturb an asset to prove a reading
    //   reads it: the instance stops sharing, and every other instance of that file keeps the bytes it had.
    ModelAsset *an_asset_of_its_own() {
        auto copy = std::make_shared<ModelAsset>(*asset);
        asset = copy;
        return const_cast<ModelAsset *>(asset.get());
    }
};

//   Hang one parsed asset on one instance: the instance keeps the asset's labels and its source, and the half
//   that carries the bytes stays the one object every instance of that file points at.
inline void bind_the_asset(ModelInstance &instance, std::shared_ptr<const ModelAsset> asset) {
    instance.asset = std::move(asset);
    instance.name = instance.asset->name;
    instance.name_en = instance.asset->name_en;
    instance.comment = instance.asset->comment;
    instance.comment_en = instance.asset->comment_en;
    instance.source_path = instance.asset->key.path;
    instance.format = instance.asset->format;
    instance.text_encoding = instance.asset->text_encoding;
    instance.additional_uv_count = instance.asset->additional_uv_count;
    instance.warnings = instance.asset->warnings;
}

//   身份写给人看的那一串只拼这一处：#3（界面与读数都读它，不是资产路径，也不是下标）。
inline std::string model_identity_text(int identity) { return "#" + std::to_string(identity); }

//   模型行与模型列表上那一条的文本（身份加名字）：两处显示同一串，所以只有这一处拼。
inline std::string model_label_text(int identity, const std::string &name) {
    const std::string identity_text = model_identity_text(identity);
    return name.empty() ? identity_text : identity_text + " " + name;
}

struct SceneObject {
    enum class Kind { ModelInstance, Accessory };
    Kind kind = Kind::ModelInstance;
    std::size_t index = 0;
    std::string name;
};

struct PhysicsWorld {
    // MMD 单位下重力写死 -98（1 单位约 8cm）；差 10 倍的默认值最难定位。

    Vec3 gravity{0.0f, -98.0f, 0.0f};
};

struct Scene {
    std::vector<ModelInstance> models;
    std::vector<SceneObject> objects;
    PhysicsWorld physics;
    Timeline timeline;
    std::vector<CameraKeyframe> camera_keyframes;
    std::vector<SceneWarning> warnings;

    void warn(const std::string &code, const std::string &message) { warnings.push_back({code, message}); }
};

}
