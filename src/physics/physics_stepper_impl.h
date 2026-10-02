//   * 姿态通道是**模型空间**的，而本文件的刚体/关节/bone_pose 都在**共享物理世界的世界空间**里：
//   * 写回也写进姿态通道：模式 1 写位置 + 旋转，模式 2 只写旋转（位置留给求值发布的动画姿态）；
//     让「同一起始帧连跑两次逐位相同」成立（见 bullet_physics_stepper.cpp 的 world-rewound）。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_profile.h"

#include <memory>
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
    // 那个位置是"初态 = 该帧动画姿态 + 零速度"这条事实在代码里的出处，物理侧不允许靠引擎默认值。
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

// ★ 位置/旋转是**场景世界**的（姿态通道是模型空间，两者相差实例变换）—— 与 current_body_samples
//   同一套坐标，这样 physics_probe / eval_probe 的刚体轨迹与骨骼轨迹可以直接比。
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

// 起始姿态可行性的**单帧快照**：两个口径分开（见 physics/physics_feasibility.h），零容差。
struct PhysicsFeasibilitySnapshot {
    long long frame = 0;
    JointBoxSnapshot boxes;
};

struct PhysicsRunReport {
    int substeps = 2;
    double step_seconds = 0.0;
    long long steps = 0;
    std::vector<PhysicsBodyReport> bodies;
    std::vector<PhysicsJointReport> joints;
    std::vector<PhysicsBonePose> bones;          // end_frame 之后刷新
    std::vector<std::string> warnings;           // 已带 [WARN] 前缀
    PhysicsSettlingReport settling;              // 预滚没跑时 steps = 0（"没量过"与"量到 0"分开看）
    bool has_preroll_end = false;                // 预滚结束帧：可见起始帧推进之前的那一刻
    PhysicsFeasibilitySnapshot preroll_end;
    bool has_start_frame = false;                // 可见起始帧：它推进完 N 个子步之后的那一刻
    PhysicsFeasibilitySnapshot start_frame;
};

class BulletPhysicsStepper final : public PhysicsStepper {
public:
    explicit BulletPhysicsStepper(const PhysicsProfile& profile);
    ~BulletPhysicsStepper() override;

    void set_substeps(int substeps) override;
    void begin_frame(Scene& scene, FrameIndex frame) override;
    void substep(Scene& scene, const PhysicsStepContext& context) override;
    void end_frame(Scene& scene, FrameIndex frame) override;

    int substeps() const;
    long long steps() const;
    double step_seconds() const { return step_seconds_; }
    bool world_built() const;
    const PhysicsRunReport& report() const { return report_; }

    // 一次 substep 都不调用）。end_frame 只在真的走过 substep 时才回写姿态通道；没走过时通道里留的是
    // publish_pose() 刚发布的 FK 姿态。
    bool last_frame_advanced() const;

    void current_body_samples(std::vector<PhysicsBodySample>& out) const;
    PhysicsContactStats contacts() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    PhysicsRunReport report_;
    double step_seconds_ = 0.0;
};

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile);

}  // namespace mmdm
