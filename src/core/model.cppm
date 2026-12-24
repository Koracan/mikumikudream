module;

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <unordered_map>
#include <vector>

export module mmdm.model;

import mmdm.types;
import mmdm.edit;

export namespace mmdm {
constexpr int kTimelineFPS = 30;
constexpr int kMaxVertexBoneWeights = 4;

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

//   The names a skeleton's bones answer to, so one name costs one probe instead of a walk. A model file
//   builds it once and nothing changes the bones afterwards; a skeleton nobody built it for is still
//   answered, by the walk this replaces.
class BoneNames {
  public:
    void build(const std::vector<Bone> &bones) {
        by_name_.reserve(bones.size());
        for (std::size_t i = 0; i < bones.size(); i++)
            by_name_.emplace(bones[i].name, static_cast<BoneIndex>(i));
    }
    bool built() const { return !by_name_.empty(); }
    //   One entry is a name, its bone, and the two pointers a hash map's node keeps to be found again.
    std::size_t bytes() const {
        return by_name_.size() * (sizeof(std::string) + sizeof(BoneIndex) + 2 * sizeof(void *));
    }
    BoneIndex find(const std::string &name) const {
        const auto found = by_name_.find(name);
        return found == by_name_.end() ? -1 : found->second;
    }

  private:
    std::unordered_map<std::string, BoneIndex> by_name_;
};

//   The bones each of the model's own IK names as one of its joints, so a question about one bone reads that bone's own
//   links instead of every IK's joint list. A model file builds it once and nothing changes the bones afterwards; a
//   skeleton nobody built it for is still answered, by the walk this replaces.
class IkLinks {
  public:
    void build(const std::vector<Bone> &bones) {
        const std::size_t count = bones.size();
        start_.assign(count + 1, 0);
        for (const Bone &bone : bones) {
            if (!bone.ik.enabled)
                continue;
            for (const IkJointLimit &limit : bone.ik.joint_limits) {
                if (limit.bone >= 0 && static_cast<std::size_t>(limit.bone) < count)
                    start_[static_cast<std::size_t>(limit.bone) + 1] += 1;
            }
        }
        for (std::size_t at = 0; at < count; at++)
            start_[at + 1] += start_[at];
        links_.assign(static_cast<std::size_t>(start_[count]), -1);
        std::vector<int> cursor(start_.begin(), start_.end() - 1);
        for (std::size_t ik = 0; ik < count; ik++) {
            if (!bones[ik].ik.enabled)
                continue;
            for (const IkJointLimit &limit : bones[ik].ik.joint_limits) {
                if (limit.bone < 0 || static_cast<std::size_t>(limit.bone) >= count)
                    continue;
                const std::size_t slot = static_cast<std::size_t>(cursor[static_cast<std::size_t>(limit.bone)]++);
                links_[slot] = static_cast<BoneIndex>(ik);
            }
        }
    }
    bool built() const { return !start_.empty(); }
    std::span<const BoneIndex> of(BoneIndex bone) const {
        if (!built() || bone < 0 || static_cast<std::size_t>(bone) + 1 >= start_.size())
            return {};
        const std::size_t from = static_cast<std::size_t>(start_[static_cast<std::size_t>(bone)]);
        const std::size_t to = static_cast<std::size_t>(start_[static_cast<std::size_t>(bone) + 1]);
        return std::span<const BoneIndex>(links_.data() + from, to - from);
    }

  private:
    std::vector<BoneIndex> links_;
    std::vector<int> start_;
};

struct Skeleton {
    std::vector<Bone> bones;
    BoneNames names;
    IkLinks ik_links;

    BoneIndex find(const std::string &name) const {
        if (names.built())
            return names.find(name);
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
//  这一种形态被权重驱动之后会不会改变画面：顶点形变、骨骼偏移、组形态与材质颜色会（四者都进求值），
//  贴图、UV、翻转、脉冲这一版不求值，于是不会。求值能力长出哪一类，就改这一张表。
bool morph_type_changes_picture(MorphType type);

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

// 交换格式那一份：键的次序是文件给的，写出口按值上的规范序重排（这里不是次序的第二个来源）。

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

// 非骨控制器自己那一份：键就是骨键，一条键是相对捕获位置的偏移，捕获位置与它所在的骨空间由骨架算出来（链的计划）。
struct ControllerTrack {
    std::string name;
    std::vector<BoneKeyframe> keyframes;
};

struct Motion {
    std::string target_model_name;
    FrameIndex max_frame = 0;
    std::vector<BoneTrack> bone_tracks;
    std::vector<MorphTrack> morph_tracks;
    std::vector<IkTrack> ik_tracks;
    std::vector<ControllerTrack> controller_tracks;
    std::vector<ExternalParentTrack> external_parent_tracks;
    std::vector<CameraKeyframe> camera_keyframes;

    bool empty() const {
        return bone_tracks.empty() && morph_tracks.empty() && ik_tracks.empty() && controller_tracks.empty() &&
               external_parent_tracks.empty() && camera_keyframes.empty();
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
    std::size_t ik_keyframe_count() const {
        std::size_t n = 0;
        for (const auto &t : ik_tracks)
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

//   One sentence the loader said about an asset or an action it read: the code, and the words a reader prints.
struct LoadWarning {
    std::string code;
    std::string message;
};

//   一份资产的身份：路径、盘上的字节数、盘上那一版几时写的。缓存按这一份认，不按内容摘要认。
struct AssetKey {
    std::string path;
    std::uintmax_t size = 0;
    long long modified = 0;
    bool same_as(const AssetKey &other) const {
        return path == other.path && size == other.size && modified == other.modified;
    }
    std::string text() const;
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
    Skeleton skeleton;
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
    std::vector<LoadWarning> warnings;
    void warn(const std::string &code, const std::string &message) { warnings.push_back({code, message}); }
};

//   \u6a21\u578b\u884c\u4e0e\u6a21\u578b\u5217\u8868\u4e0a\u90a3\u4e00\u6761\u7684\u6587\u672c\uff08\u8eab\u4efd\u52a0\u540d\u5b57\uff09\uff1a\u4e24\u5904\u663e\u793a\u540c\u4e00\u4e32\uff0c\u6240\u4ee5\u53ea\u6709\u8fd9\u4e00\u5904\u62fc\u3002
std::string model_identity_text(int identity);
std::string model_label_text(int identity, const std::string &name);

//   A physics bone: the host of a rigid body the solver drives. A rigid body that follows its bone is driven by that
//   bone instead, so it says nothing about who writes the bone's local.
bool bone_is_driven_by_physics(const ModelAsset &asset, BoneIndex bone);

struct SceneObject {
    enum class Kind { Model, Accessory };
    Kind kind = Kind::Model;
    std::size_t index = 0;
    std::string name;
};
}

export namespace mmdm {

//   The parent one bone really has: a link that leaves the table or closes a loop is dropped, so that bone stands as a
//   root and the rest of the table stays a tree.
struct BoneLink {
    BoneIndex parent = -1;
    bool closes_a_loop = false;
};

BoneLink bone_link(const Skeleton &skeleton, BoneIndex bone);

//   The offset one bone keeps from its parent at rest, which is zero for a bone that stands as a root.
Vec3 bone_rest_offset(const Skeleton &skeleton, BoneIndex bone);

}

export namespace mmdm {

//   The two roads between the file's own shape and the value a session holds, and the only two: one turns a motion the
//   reader produced into the value, the other turns a value into the shape the writer encodes. Nothing else converts,
//   because the exchange shape is what a file is and the value is what an edit is.
MotionValue value_of_a_loaded_motion(const Motion &loaded);
Motion motion_a_draft_writes(const MotionValue &value);

}
