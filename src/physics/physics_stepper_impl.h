// 票 05 的真实物理实现：Bullet 2.76 + 逐子步显式固定步长。
//
// 实现的是 tech lead 冻结的接口（core/physics_stepper.h），本文件**不改**那个接口：
//   begin_frame —— 把模式 0（跟随骨骼）的刚体摆到骨骼当前姿态；
//   substep     —— 只推进 context.step_seconds 这一个固定步长（stepSimulation(dt, 1, dt)）；
//   end_frame   —— 把物理结果回写形变骨架（模式 1 与 2 的差别照 PMX 语义，见下）。
//
// 姿道通道（票 11 起，core/scene.h 的 PoseChannel / ModelInstance::pose）：
//   * 「骨骼当前姿态」的位置与旋转都从姿态通道读（求值器每帧发布），**静置数据 Bone::origin 只读**；
//   * 姿态通道是**模型空间**的，而本文件的刚体/关节/bone_pose 都在**共享物理世界的世界空间**里：
//     实例变换（ModelInstance::transform，票 05）只在「读通道」「写通道」「建世界」三处乘/乘逆；
//   * 写回也写进姿态通道：模式 1 写位置 + 旋转，模式 2 只写旋转（位置留给求值发布的动画姿态）；
//   * 通道为空（physics_probe 这类直接驱动物理世界的自检调用方）时退回静置 origin + 单位旋转，
//     并保留步进器自己在上一帧的写回（内部 bone_pose / driven_* 仍是那条路径的载体）；
//   * 求值把时间倒回去（同一 Scene 从同一个起始帧重跑）时，begin_frame 会把世界回退重建，
//     让「同一起始帧连跑两次逐位相同」成立（见 bullet_physics_stepper.cpp 的 world-rewound）。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>
#include <string>
#include <vector>

namespace mmdm {

// 刚体级报告：既回答「参数有没有被夹取」，也回答「哪些刚体是合法但极端的值」。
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
    // 刚体在**场景世界**里的初值（ADR-0009）：位置/旋转取自**起始帧的动画姿态**所驱动的骨骼位置
    // （= bone_pose(start) * offset，与模式 0 每帧的摆位同一个公式；没有姿态通道时退回实例变换 ∘ 建模位置）。
    Vec3 initial_position;
    Vec4 initial_rotation;
    // 线速度与角速度**显式清零**之后的读数（ADR-0009）。落点见 bullet_physics_stepper.cpp 的 build_body：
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
    std::string type;                    // JointType 的语义解读（票 03 给的）
    std::string mapping;                 // 实际建的 Bullet 约束（空 = 没有建）
    bool approximate = false;            // 非 type 0 / 回退 / 限位被忽略
    std::string note;
};

// 骨骼物理姿态（诊断用；权威数据是 scene 的姿态通道，这里只是它的文本化副本）。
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

struct PhysicsRunReport {
    int substeps = 2;
    double step_seconds = 0.0;
    long long steps = 0;
    std::vector<PhysicsBodyReport> bodies;
    std::vector<PhysicsJointReport> joints;
    std::vector<PhysicsBonePose> bones;          // end_frame 之后刷新
    std::vector<std::string> warnings;           // 已带 [WARN] 前缀
};

class BulletPhysicsStepper final : public PhysicsStepper {
public:
    explicit BulletPhysicsStepper(const PhysicsProfile& profile);
    ~BulletPhysicsStepper() override;

    void begin_frame(Scene& scene, FrameIndex frame) override;
    void substep(Scene& scene, const PhysicsStepContext& context) override;
    void end_frame(Scene& scene, FrameIndex frame) override;

    // 自检/报告用：子步数、步长、已推进的步数、刚体/关节表、警告
    int substeps() const { return substeps_; }
    long long steps() const { return steps_; }
    double step_seconds() const { return step_seconds_; }
    bool world_built() const;
    const PhysicsRunReport& report() const { return report_; }

    // 最近一次 begin_frame 之后有没有真的推进过物理（ADR-0009：**起始帧上是 false**，因为求值器在起始帧
    // 一次 substep 都不调用）。end_frame 在 false 时**不回写姿态通道** —— 起始帧的输出因此逐位等于该帧的
    // FK 姿态（写回会动姿态通道，而起始帧上物理不许动它）。
    bool last_frame_advanced() const;

    // 当前世界里的刚体状态（顺序与 report().bodies 一致）
    void current_body_samples(std::vector<PhysicsBodySample>& out) const;
    // 跨实例/同实例的接触统计（多模型碰撞对的硬证据）
    PhysicsContactStats contacts() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    PhysicsRunReport report_;
    int substeps_ = 2;
    long long steps_ = 0;
    double step_seconds_ = 0.0;
};

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile);

}  // namespace mmdm
