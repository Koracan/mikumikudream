// 票 05 的真实物理实现：Bullet 2.76 + 逐子步显式固定步长。
//
// 实现的是 tech lead 冻结的接口（core/physics_stepper.h），本文件**不改**那个接口：
//   begin_frame —— 把模式 0（跟随骨骼）的刚体摆到骨骼当前姿态；
//   substep     —— 只推进 context.step_seconds 这一个固定步长（stepSimulation(dt, 1, dt)）；
//   end_frame   —— 把物理结果回写形变骨架（模式 1 与 2 的差别照 PMX 语义，见下）。
//
// 已知的接口/模型缺口（不是本票能改的，如实记在这里）：
//   * scene.h 的 Bone 只有 origin（建模原点），**没有骨骼当前旋转的存储位置**。所以：
//       - 「骨骼当前姿态」= translate(origin)（票 04 落地后由它往 origin 写动画位置；旋转目前拿不到）；
//       - 写回 scene 的只有位置；模式 1/2 的物理旋转保留在步进器内部，从 bone_poses() 取
//         （票 04 需要的话从这里拿，不必改 scene.h）。
//   * 骨骼层级：scene.h 没有「当前局部变换」，所以本实现不把物理骨骼的变换传给它的子骨的当前位置
//     （只有模式 0 的刚体会跟随被物理驱动的宿主骨，因为那走的是内部的 bone_pose 状态）。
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
    Vec3 initial_position;               // 建模时的刚体位置（物理没动之前）
    Vec4 initial_rotation;               // 建模时的刚体旋转（四元数）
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

// 骨骼物理姿态（写回 scene 的是 position；rotation 只能从这里拿）。
struct PhysicsBonePose {
    std::size_t model = 0;
    int bone = -1;
    std::string name;
    Vec3 position;
    Vec4 rotation;                       // 四元数 (x, y, z, w)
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
