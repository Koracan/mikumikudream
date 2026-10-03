// 物理报告的**值对象**住在 core：物理层产生它，GUI / 探针 / 烘焙 / 导出消费它 ——
// 于是消费方只看这一份声明，既不需要知道是谁产生的，也不需要知道 Bullet 存在。
//
// 为什么值对象与产生它的引擎分开：「物理关」那条路上也要有报告对象（见 physics_stepper.h 的
// empty_physics_run_report），而那条路上既没有引擎也没有 Bullet。
//
// 位置/旋转是**场景世界**的（姿态通道是模型空间，两者相差实例变换）—— 与 current_body_samples
// 同一套坐标，这样刚体轨迹与骨骼轨迹可以直接比。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct PhysicsBodyReport {
    std::size_t model = 0;
    std::string model_name;
    int rigid_body_index = -1;
    std::string name;
    std::string mode;                    // follow-bone / physics / physics-and-bone
    int mode_byte = -1;                  // PMX 里的原始字节
    std::string shape;
    int bone = -1;
    float mass = 0.0f;                   // 实际交给 Bullet 的质量（模式 0 一律 0）
    int collision_group = 0;
    unsigned collision_mask = 0;
    float linear_damping_file = 0.0f, angular_damping_file = 0.0f;             // PMX 里的值
    float linear_damping_effective = 0.0f, angular_damping_effective = 0.0f;   // Bullet 里的值（夹取后）
    float friction_file = 0.0f, friction_effective = 0.0f;
    float restitution_file = 0.0f, restitution_effective = 0.0f;
    bool damping_clamped = false;
    // （= bone_pose(start) * offset，与模式 0 每帧的摆位同一个公式；没有姿态通道时退回实例变换 ∘ 建模位置）。
    Vec3 initial_position;
    Vec4 initial_rotation;
    // 那个位置是「初态 = 该帧动画姿态 + 零速度」这条事实在代码里的出处，物理侧不允许靠引擎默认值。
    Vec3 initial_linear_velocity;
    Vec3 initial_angular_velocity;
    std::vector<std::string> extreme;    // 合法但极端的取值（含后果），例如 "friction=0 (…)"
};

struct PhysicsJointReport {
    std::size_t model = 0;
    int joint_index = -1;
    std::string name;
    int type_byte = -1;                  // PMX 文件里的原始类型字节（-1 = 读不到，nanoem 归一化了）
    std::string type;
    std::string mapping;                 // 实际建的 Bullet 约束（空 = 没有建）
    bool approximate = false;            // 非 type 0 / 回退 / 限位被忽略
    std::string note;
};

struct PhysicsBonePose {
    std::size_t model = 0;
    int bone = -1;
    std::string name;
    Vec3 position;                       // 场景世界
    Vec4 rotation;                       // 场景世界的四元数 (x, y, z, w)
    bool physics_driven = false;         // 该骨是模式 1/2 刚体的宿主
};

struct PhysicsBodySample {
    Vec3 position;
    Vec4 rotation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    bool body_active = false;            // 没有进入休眠岛
};

struct PhysicsContactStats {
    int manifolds_same_model = 0;
    int manifolds_cross_model = 0;
    int contact_points_cross_model = 0;
};

// 预滚保持段结束时的**收敛残差**：只报不判，也不自动延长预滚。
// 两个速度是预滚结束那一刻动态刚体的最大值；位移是预滚期间**任何一步**里动态刚体移动的最大距离。
struct PhysicsSettlingReport {
    int blend_steps = 0;
    int hold_steps = 0;
    long long steps = 0;
    int dynamic_bodies = 0;
    float max_linear_velocity = 0.0f;
    float max_angular_velocity = 0.0f;
    float max_step_displacement = 0.0f;
};

// 起始姿态可行性：**从刚体的世界位姿直接量**关节的两类盒，零容差，盒子来自资产字节。
//
// 为什么从刚体量而不是从骨反推：产物只把模式 1 刚体的位置写回骨、模式 2 只写旋转，所以
// 「两体的相对平移」在含模式 2 的关节上没有定义（拿真实刚体位姿比，重建误差可达 3.2 单位）。
// 世界里的刚体位姿是引擎真正执行约束的那份状态，所以快照从它量。
//
// 两类**分开报**（口径不同，合成一个数会让一类被另一类遮住）：
//   * 平移盒：两体都跟随骨（模式 0/1）的关节 —— 相对平移落在 A 的关节系里的 lo..hi 内；
//   * 角盒：含「物理演算＋骨位置对齐」（模式 2）的关节 —— 相对旋转的 XYZ 欧拉角落在 lo..hi 内。
// 角口径对第一类会给出大量假阳性，平移口径对第二类没有定义，所以两者判的不是同一批关节。
//
// 这里**只量、不判**：越界只作为报告出现，既不失败、也不自动延长预滚。
struct JointBoxBody {
    bool present = false;                // false = 这颗刚体没有建起来（形状非法被跳过）
    Vec3 position;
    Vec4 rotation;
};

// [model][rigid_body_index]
using JointBoxBodies = std::vector<std::vector<JointBoxBody>>;

struct JointBoxFamily {
    int judged = 0;              // 真的量到的关节数
    int violating = 0;           // 越界的关节数（零容差：excess > 0 就算）
    double worst_excess = 0.0;   // 最大越界量（平移：MMD 单位；角：弧度）
    std::string worst_joint;
    int worst_axis = -1;         // 0/1/2 = x/y/z，-1 = 没有越界
};

struct JointBoxSnapshot {
    JointBoxFamily translation;
    JointBoxFamily angular;
};

// 起始姿态可行性的**单帧快照**：两个口径分开，零容差。
struct PhysicsFeasibilitySnapshot {
    long long frame = 0;
    JointBoxSnapshot boxes;
};

// 隐式地面：**世界**里那个不在任何 PMX 里的静态平面 body。
//
// 为什么它要进报告：它是整个世界里唯一一个"资产里查不到、却真的在碰撞"的刚体。世界只在代码里
// 悄悄建一个 body，读报告的人看到"刚体停在半空中"或"刚体没掉下去"就找不到出处 —— 于是隐式的
// 东西必须**被点名**：这里给出它的平面（法线 + 偏移）、交给 Bullet 的摩擦/恢复系数，以及"它不许被
// PMX 的 group/mask 掩码排除"这一条是不是真的装上了。
// 出处与取值理由写在产生它的那一段（physics/bullet_physics_stepper.cpp 的 build_ground）。
struct ImplicitGroundReport {
    bool present = false;              // 这个世界里有那个地面 body 吗（false 只出现在反证开关那一跑）
    Vec3 normal;                       // 平面法线（世界空间）
    float offset = 0.0f;               // 平面方程 normal·x + offset = 0（世界空间）
    float friction = 0.0f;             // 真的交给 Bullet 的那两个系数（不是文件里的值：它没有文件）
    float restitution = 0.0f;
    bool filter_exempt = false;        // 已登记为"不参与 PMX 的 group/mask 过滤"⇒ 没有任何掩码能排除它
    // 它**实际**拿到的 broadphase 组/掩码（Bullet 给静态体的默认：StaticFilter / AllFilter^StaticFilter，
    // 负数是"全 1"那种写法）。为什么报出来：豁免是不是真的在做事，要看"照 PMX 那套双向组/掩码判定，
    // 这一对本来**不**会碰"—— 只报一个 filter_exempt=true 的话，读的人没法自己算这一条。
    int collision_group = 0;
    int collision_mask = 0;
};

struct PhysicsRunReport {
    int substeps = 2;
    double step_seconds = 0.0;
    long long steps = 0;
    std::vector<PhysicsBodyReport> bodies;
    std::vector<PhysicsJointReport> joints;
    std::vector<PhysicsBonePose> bones;          // end_frame 之后刷新
    std::vector<std::string> warnings;           // 已带 [WARN] 前缀，只负责**报**，不许被拿去做结论
    PhysicsSettlingReport settling;              // 预滚没跑时 steps = 0（"没量过"与"量到 0"分开看）
    ImplicitGroundReport implicit_ground;        // 世界里的那个隐式地面（见上面那个值对象的理由）
    bool has_preroll_end = false;                // 预滚结束帧：可见起始帧推进之前的那一刻
    PhysicsFeasibilitySnapshot preroll_end;
    bool has_start_frame = false;                // 可见起始帧：它推进完 N 个子步之后的那一刻
    PhysicsFeasibilitySnapshot start_frame;

    // 世界被重建的那一次（帧号倒回去、或同一段帧重跑）：跨层只传这一个标志。
    // 为什么要有它：判断「世界重建了没有」不许去匹配 warnings 里的英文散文 —— 改一句话就会
    // 静默改掉消费方的结论，而且散文是给人读的，不是接口。
    // 帧号不进报告：需要「重建发生在哪一帧、之前停在哪一帧」的读者已经有家（步进器那条警告散文
    // 里带着它们），报告里再放一份就是没有主人的字段。
    bool world_rewound = false;
};

}  // namespace mmdm
