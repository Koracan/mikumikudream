#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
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

using FrameIndex = std::int32_t;          // 时间轴帧号（整数帧）
using BoneIndex = int;                    // 形变骨架里的骨骼下标；-1 = 无

constexpr int kTimelineFPS = 30;          // 时间轴帧率
constexpr int kMaxVertexBoneWeights = 4;  // BDEF4 的上限


struct Timeline {
    int fps = kTimelineFPS;
    FrameIndex start = 0;
    FrameIndex end = 0;
    FrameIndex length() const { return end >= start ? end - start + 1 : 0; }
};


struct IkJointLimit {
    BoneIndex bone = -1;                  // 参与解算的骨
    bool has_angle_limit = false;
    Vec3 lower_limit, upper_limit;        // 弧度（MMD 原样）
};

struct BoneAppend {
    BoneIndex parent = -1;                // 付与親；-1 = 无
    float ratio = 0.0f;                   // 付与率
    bool translation = false;             // 付与（平移）
    bool orientation = false;             // 付与（旋转）
    bool local = false;                   // 付与先局部（付与親的影响先于自身局部变换）
    bool external = false;                // 外部親：付与親在本模型之外（本版不跨模型求值，读入时警告）
};

struct BoneIk {
    bool enabled = false;                 // 本骨是 IK 骨
    BoneIndex target = -1;                // PMX 的「IK 目标骨」= nanoem 的 effector
    int iteration_count = 0;              // 循环次数
    float angle_limit = 0.0f;             // 单位角度限制（弧度，MMD 原样）
    std::vector<IkJointLimit> joint_limits;
};

struct Bone {
    std::string name;                     // 名称（内部 UTF-8）
    std::string name_en;                  // 英文名（PMX 才有；PMD/VMD 为空）
    BoneIndex index = -1;                 // 形变骨架里的下标（== 数组下标，显式存一份便于引用）
    BoneIndex parent = -1;                // 父骨骼
    int deform_layer = 0;                 // 变形层级（PMX 的「変形階層」；越小越先求值）
    Vec3 origin;                          // 骨骼原点（MMD 坐标与单位，原样）

    bool movable = true;                  // 可移动
    bool rotateable = true;               // 可旋转
    bool visible = true;                  // 表示
    bool user_handleable = true;          // 操作可能
    bool deform_after_physics = false;    // DeformAfterPhysics：物理演算後に変形

    BoneAppend append;                    // 付与 / 付与親 / 付与率
    BoneIk ik;                            // IK 目标 / 循环 / 角度限制

    // 接続先（PMX 的「接続先」）：has_connection_bone 为真时跟 connection_bone，否则用 connection_offset。
    bool has_connection_bone = false;
    BoneIndex connection_bone = -1;
    Vec3 connection_offset;

    bool has_fixed_axis = false;          // 固定轴
    Vec3 fixed_axis;
    bool has_local_axes = false;          // 局部轴
    Vec3 local_x_axis, local_z_axis;
};

struct DeformSkeleton {
    std::vector<Bone> bones;

    BoneIndex find(const std::string& name) const {
        for (std::size_t i = 0; i < bones.size(); i++) {
            if (bones[i].name == name) return static_cast<BoneIndex>(i);
        }
        return -1;
    }
    const Bone* at(BoneIndex index) const {
        return (index >= 0 && static_cast<std::size_t>(index) < bones.size()) ? &bones[static_cast<std::size_t>(index)] : nullptr;
    }
};


enum class VertexBoneType { Unknown = -1, Bdef1 = 0, Bdef2 = 1, Bdef4 = 2, Sdef = 3, Qdef = 4 };
const char* vertex_bone_type_name(VertexBoneType type);

struct VertexBoneWeight {
    BoneIndex bone = -1;
    float weight = 0.0f;
};

struct Vertex {
    Vec3 origin, normal;
    Vec2 texcoord;
    float edge_scale = 1.0f;
    VertexBoneType bone_type = VertexBoneType::Unknown;
    // BDEF1 -> 1 项；BDEF2 -> 2 项（权重按 1-w/w 存两档，实际只用第 0 项作 weight）；BDEF4 -> 4 项；SDEF -> 2 项。
    // 权重一律是 PMX 的原值；BDEF2/SDEF 的第 1 项权重由 1 - weight[0] 得到（原样存了两个值，别重算）。
    std::array<VertexBoneWeight, kMaxVertexBoneWeights> bone_weights;
    int num_bone_weights = 0;
    Vec3 sdef_c, sdef_r0, sdef_r1;        // SDEF 参数（仅 SDEF 有意义）
};

struct Texture {
    std::string path;                     // PMX 里的相对路径，原样
};

struct Material {
    std::string name, name_en;
    Vec4 diffuse;                         // RGB + opacity
    Vec3 ambient, specular;
    float specular_power = 0.0f;
    Vec3 edge_color;
    float edge_size = 0.0f;
    int diffuse_texture = -1, sphere_texture = -1;   // 纹理下标
    int sphere_mode = 0;                             // 0=无 1=乘算 2=加算 3=副纹理
    int toon_texture = -1;                           // 共享 toon 时是 0..9 的序号，否则是纹理下标
    bool toon_is_shared = true;
    bool edge_enabled = false;
    bool culling_disabled = false;
    bool casting_shadow = true;            // 本影
    bool casting_shadow_map = true;        // 地图影
    bool shadow_map_enabled = true;        // 自阴影
    bool vertex_color_enabled = false;     // 顶点色
    bool point_draw = false, line_draw = false;
    std::uint32_t vertex_index_count = 0;  // 本材质对应的索引个数（材质是索引流的连续区间）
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
    Flip = 9,        // PMX 2.1：Flip 形态
    Impulse = 10,    // PMX 2.1：Impulse（物理冲量）形态
};
const char* morph_category_name(MorphCategory category);
const char* morph_type_name(MorphType type);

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
    Vec4 orientation;                     // 四元数
};
struct MorphGroupOffset {
    int morph = -1;
    float weight = 0.0f;
};
struct MorphMaterialOffset {
    int material = -1;
    int operation = 0;                    // 0=乘算 1=加算
    Vec3 ambient, diffuse, specular, edge_color;
    float diffuse_opacity = 1.0f;
    float specular_power = 0.0f;
    float edge_opacity = 1.0f;
    float edge_size = 0.0f;
    Vec4 texture_blend, sphere_blend, toon_blend;   // 纹理混合比（RGBA 四个分量）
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
    std::vector<MorphFlipOffset> flips;        // PMX 2.1
    std::vector<MorphImpulseOffset> impulses;  // PMX 2.1
};


enum class DisplayFrameItemType { Unknown = -1, Bone = 0, Morph = 1 };

struct DisplayFrameItem {
    DisplayFrameItemType type = DisplayFrameItemType::Unknown;
    BoneIndex bone = -1;
    int morph = -1;
};
struct DisplayFrame {
    std::string name, name_en;
    bool special = false;                 // 特殊枠（Root / 表情）
    std::vector<DisplayFrameItem> items;
};


enum class RigidBodyShape { Unknown = -1, Sphere = 0, Box = 1, Capsule = 2 };

enum class RigidBodyMode {
    Unknown = -1,
    FollowBone = 0,       // 0：跟随骨骼（静态刚体——物理骨骼里作为刚体宿主的那些）
    Physics = 1,          // 1：物理演算（被物理驱动，不回写骨骼）
    PhysicsAndBone = 2,   // 2：物理演算 + 骨骼位置合わせ（被物理驱动并回写骨骼）
};
const char* rigid_body_mode_name(RigidBodyMode mode);
const char* rigid_body_shape_name(RigidBodyShape shape);

struct RigidBody {
    std::string name, name_en;
    BoneIndex bone = -1;                  // 宿主骨骼（物理骨骼）
    int collision_group = 0;              // 碰撞组（0..15）
    std::uint16_t collision_mask = 0;     // 碰撞掩码（组掩码位）
    RigidBodyShape shape = RigidBodyShape::Unknown;
    // size.y 的语义按形状不同：球 = x 半径；箱 = 半长；
    // 胶囊 = x 半径 + y **两半球心之间的圆柱段长度**（不含两端半球）—— PMX/MMD 与 Bullet
    // btCapsuleShape(radius, height) 同义：照 saba 原样透传、不 ×2；读侧也不做换算。
    Vec3 size;
    Vec3 origin;                          // MMD 坐标与单位，原样
    Vec3 orientation;                     // 欧拉角（弧度）
    float mass = 0.0f;
    float linear_damping = 0.0f;
    float angular_damping = 0.0f;
    float restitution = 0.0f;
    float friction = 0.0f;
    RigidBodyMode mode = RigidBodyMode::Unknown;
    bool bone_relative_position = false;  // 位置合わせ（相对骨骼位置）—— PMX 的额外字节
};

enum class JointType {
    Unknown = -1,
    Spring6Dof = 0,   // 6DOF 弹簧（PMX 的常规关节）
    Dof6 = 1,         // 6DOF
    P2P = 2,
    ConeTwist = 3,
    Slider = 4,
    Hinge = 5,
};
const char* joint_type_name(JointType type);

struct Joint {
    std::string name, name_en;
    int rigid_body_a = -1, rigid_body_b = -1;
    Vec3 origin;
    Vec3 orientation;
    Vec3 linear_lower_limit, linear_upper_limit;
    Vec3 angular_lower_limit, angular_upper_limit;
    Vec3 linear_stiffness, angular_stiffness;
    JointType type = JointType::Unknown;
    int type_byte = -1;   // 文件里的原始类型字节（读到的信息一个不丢；type 是它的语义解读）
};


struct SoftBodyAnchor {
    int rigid_body = -1;
    std::uint32_t vertex = 0;
    bool near_enabled = false;
};

struct SoftBody {
    std::string name, name_en;
    int shape = 0;                        // 0=TriMesh 1=Rope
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


// VMD 的插值曲线是每条曲线 4 组 8 位量化参数（x1,y1,x2,y2）—— MMD 的「贝塞尔插值」原样保存在这里，
// **不在读入时采样**：怎么用这 4 个控制参数是求值侧的决定。
// (20,20,107,107) 是 MMD 的线性曲线（新建关键帧的默认值）。
struct InterpolationCurve {
    std::uint8_t x1 = 20, y1 = 20, x2 = 107, y2 = 107;
    bool linear() const { return x1 == 20 && y1 == 20 && x2 == 107 && y2 == 107; }
};

struct BoneKeyframe {
    FrameIndex frame = 0;
    Vec3 translation;
    Vec4 rotation;                        // 四元数
    InterpolationCurve ix, iy, iz, irotation;
    bool physics_simulation_enabled = true;  // VMD 的「物理演算後」标志

    // 同一帧上所有有键的骨挨着出现。内部表示是
    // 「按骨名分轨」的，所以光靠「每条轨道内部按文件顺序」复原不出文件里的扁平顺序 ⇒ 重编码必然与源
    // file_record = 这条键在源文件**骨段**里的记录下标（0 起；-1 = 不是从文件读来的/未知）。
    // 它是**数据**、不是排序提示：写侧（collapse 的 VmdDraft::to_vmd_file）按它把记录摆回文件顺序。
    int file_record = -1;
    // 定长 15 字节名字段的原字节（空 = 由 bone_name 重新编码就够）。只有「解码再编码回不去」的记录才带它
    std::vector<std::uint8_t> raw_name_field;
    // 64 字节插值块的原字节（空 = 由 ix/iy/iz/irotation 规范重建）。块里只有 16 个字节是曲线参数，
    // 与源文件就在**第一个差异字节**上对不上。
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
    Vec3 look_at;                         // 注视点
    Vec3 angle;                           // 旋转（弧度）
    float distance = 0.0f;
    int fov = 0;                          // 视角（整数度）
    bool perspective = true;
    InterpolationCurve ix, iy, iz, irotation, idistance, ifov;
};

struct IkKeyframe {                        // VMD 的 IK 开关段（表示枠里的 IK 骨）
    FrameIndex frame = 0;
    bool enabled = true;
};

// **顺序 = 源文件里的原始出现顺序**：VMD 只是交换格式，「无损兼容」承诺不重排序，
// 所以同一条轨道内不与帧号顺序一致的那些键（以及两条轨道在同一帧各有键时的轨道先后）都原样保留。
// 求值**不依赖**这个顺序：src/eval/motion_sampler.cpp 的 locate_span 按帧号定位区间。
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

struct Motion {
    std::string target_model_name;        // 动作文件里记的模型名（VMD 头；空串 = 未指定）
    float preferred_fps = 0.0f;           // 动作文件里记的帧率（VMD 头；0 = 未声明）
    FrameIndex max_frame = 0;
    std::vector<BoneTrack> bone_tracks;
    std::vector<MorphTrack> morph_tracks;
    std::vector<IkTrack> ik_tracks;
    // 相机轨属场景，这里是一个扁平序列：**按文件里的原始出现顺序**。
    // 采样同样按帧号定位（sample_camera → locate_span），与顺序无关。
    std::vector<CameraKeyframe> camera_keyframes;

    // VMD 头里 20 字节模型名字段的**原字节**（空 = 由 target_model_name 重新编码就够）
    // 只能原样带着。
    std::vector<std::uint8_t> raw_model_name_field;

    bool empty() const {
        return bone_tracks.empty() && morph_tracks.empty() && ik_tracks.empty() && camera_keyframes.empty();
    }
    std::size_t bone_keyframe_count() const {
        std::size_t n = 0;
        for (const auto& t : bone_tracks) n += t.keyframes.size();
        return n;
    }
    std::size_t morph_keyframe_count() const {
        std::size_t n = 0;
        for (const auto& t : morph_tracks) n += t.keyframes.size();
        return n;
    }
};


// ★ 「世界」在这里指**模型自己的 MMD 世界空间**（Bone::origin 所在的那一套），**不含实例变换**：
//   实例变换是场景对象的状态（`ModelInstance::transform`），谁把姿态变成场景世界的坐标谁就自己乘它
//   （物理步进器在 begin_frame 读、end_frame 写；求值在 collect() 输出 BonePose::world 时乘）。
//   这样分的好处是「通道的内容 = 资产的姿态」，与 `Bone::origin` 同一套坐标，单位变换下逐位不变。
// 通道为空 = 本帧没有发布姿态，消费方按静置处理（origin + 单位旋转）；physics_probe 这类
struct BonePoseSample {
    Vec3 position;                          // 模型空间的世界位置（不含实例变换）
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};  // 模型空间的世界旋转：四元数 (x, y, z, w)
    bool physics_driven = false;            // 本帧由物理写回（模式 1/2）：求值的「物理之后」那一遍以此为准
    // ★ 写回里**位置**算不算权威（只对 physics_driven 的骨有意义）：
    //   * 模式 1（physics）= true：刚体决定整根骨的世界姿态，position 与 rotation 都照用；
    //   * 模式 2（physics-and-bone）= false：位置**不是**物理给的，而是「物理旋转后的父链」给的
    //     （父骨世界 × 自己的局部平移）；通道里的 position 是求值这一帧发布的 FK 位置，物理不覆盖它。
    //   这一位就是 saba 的 DynamicAndBoneMergeMotionState::ReflectGlobalTransform 里
    //   「btGlobal[3] = global[3]」（位置取骨骼层级、旋转取刚体）在通道里的写法。
    bool physics_position = true;
};

struct PoseChannel {
    std::vector<BonePoseSample> bones;      // 与 DeformSkeleton::bones 对齐；空 = 未发布
    FrameIndex frame = -1;                  // 这份姿态属于哪一帧（-1 = 未发布；诊断用）

    bool published() const { return !bones.empty(); }
    // 发布过、且与给定骨骼数对齐（消费方要求对齐：错位的姿态比没有姿态更危险）。
    bool aligned(std::size_t bone_count) const { return !bones.empty() && bones.size() == bone_count; }
};


struct SceneWarning {
    std::string code;                     // 机器可读的稳定标识
    std::string message;                  // 人类可读，**必须写出后果**（不是「不支持」了事）
};


// 语义**写死**为「在模型自己的 MMD 世界空间里，先绕模型原点旋转、再平移」：
//     p_scene = R * p_model + T
// 于是「模型空间 = 场景世界」在 transform 为单位变换时逐位成立：既有资产与既有样机的输出不变。
//   * 这是 MMD/Blender 里「物体变换」的通用读法（Blender 的 matrix_world = T * R * S，S 本版恒为 1）；
//     把 R 与 T 的先后反过来会让「实例绕自己的原点转」变成「绕场景原点转」，这是可观测的差异。
//   * 非均匀缩放不是刚体变换：它会把模型剪切，而蒙皮矩阵（BonePose::world × bind⁻¹）里没有任何
//     通道能把它带下去。所以 API 层（CLI flag / 算子参数 / 日后的工程文件）收到缩放必须**当场报错**，
//     不许静默取平均或取 x —— 解析与拒绝的**唯一**实现在 src/core/instance_transform.cpp。
struct InstanceTransform {
    Vec3 translation;                     // T：平移（MMD 坐标与单位，原样）
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};  // R：旋转四元数 (x, y, z, w)；单位 = 不旋转

    bool is_identity() const {
        return translation.x == 0.0f && translation.y == 0.0f && translation.z == 0.0f &&
               rotation.x == 0.0f && rotation.y == 0.0f && rotation.z == 0.0f && rotation.w == 1.0f;
    }
};

struct ModelInstance {
    std::string name, name_en;
    std::string comment, comment_en;
    std::string source_path;              // 读入路径（诊断用，绝对路径）

    // 无损兼容的载体：**读入时的原字节**。
    // nanoem 没有任何「未识别块原样保留」通道，所以字面无损只能靠我们自己留着这份字节。
    std::vector<std::uint8_t> source_bytes;

    std::string format;                   // "PMX 2.0" / "PMX 2.1" / "PMD 1.0"
    int text_encoding = 0;                // PMX 头的编码标志：0 = UTF-16LE，1 = UTF-8
    std::size_t additional_uv_count = 0;  // 追加 UV 个数（PMX 2.x）

    // 只索引它、不另存一份（两份必然漂）。语义见 InstanceTransform 的注释：p_scene = R * p_model + T。
    // 它是**场景对象**的状态（可编辑、日后进撤销栈与工程文件），不是资产数据：静置数据不许因为它而变。
    InstanceTransform transform;

    DeformSkeleton skeleton;              // 形变骨架（含静置数据 Bone::origin，只读；**模型空间**）
    PoseChannel pose;                     // 姿态通道（逐帧当前姿态，**模型空间**：实例变换不进通道）
    std::vector<Vertex> vertices;
    std::vector<std::uint32_t> indices;   // 三角面索引（材质按 Material::vertex_index_count 分段）
    std::vector<Vec4> additional_uvs;     // 追加 UV，行优先：vertex * additional_uv_count + k
    std::vector<Texture> textures;
    std::vector<Material> materials;
    std::vector<Morph> morphs;            // 形态
    std::vector<DisplayFrame> display_frames;  // 显示枠
    std::vector<RigidBody> rigid_bodies;
    std::vector<Joint> joints;
    std::vector<SoftBody> soft_bodies;    // PMX 2.1

    Motion motion;                        // 该实例的动作（导入的 VMD 或烘焙产物）

    std::vector<SceneWarning> warnings;
    void warn(const std::string& code, const std::string& message) { warnings.push_back({code, message}); }

    Vec4 additional_uv(std::size_t vertex, std::size_t k) const {
        const std::size_t n = additional_uv_count;
        const std::size_t at = vertex * n + k;
        return (n != 0 && at < additional_uvs.size()) ? additional_uvs[at] : Vec4{};
    }
};

struct SceneObject {
    // 本结构不复制一份 —— 两份变换必然漂，而「把模型挪过去」只允许有一条路径。
    enum class Kind { ModelInstance, Accessory };
    Kind kind = Kind::ModelInstance;
    std::size_t index = 0;                // 指向 models 下标（配件未实现）
    std::string name;
};

// 共享物理世界（属场景，不属模型：不同模型实例的刚体在同一个世界里互相碰撞）。
struct PhysicsWorld {
    // MMD 单位下的重力是 **-98**（= -9.8 × 10）：MMD 的 1 单位 ≈ 8cm，物理重力按它的单位写成 9.8 * 10。
    // 差 10 倍的默认值最难定位（表现为「物理稍微不对」），所以按 MMD 写死；
    Vec3 gravity{0.0f, -98.0f, 0.0f};
};

struct Scene {
    std::vector<ModelInstance> models;
    std::vector<SceneObject> objects;
    PhysicsWorld physics;
    Timeline timeline;
    std::vector<CameraKeyframe> camera_keyframes;   // 相机轨道（属场景）
    std::vector<SceneWarning> warnings;

    void warn(const std::string& code, const std::string& message) { warnings.push_back({code, message}); }
};

}  // namespace mmdm
