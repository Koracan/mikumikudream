//   * 姿态通道是**模型空间**的，而本文件的刚体/关节/bone_pose 都在**共享物理世界的世界空间**里：
//   * 写回也写进姿态通道：模式 1 写位置 + 旋转，模式 2 只写旋转（位置留给求值发布的动画姿态）；
//     让「同一起始帧连跑两次逐位相同」成立（见 bullet_physics_stepper.cpp 的 world-rewound）。
//
// 报告的值对象住在 core/physics_report.h：消费方不需要这个文件，也不需要 Bullet。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

class BulletPhysicsStepper final : public PhysicsStepper {
public:
    BulletPhysicsStepper(const PhysicsProfile& profile, WorldStartPoint world_start);
    ~BulletPhysicsStepper() override;

    void set_substeps(int substeps) override;
    // 注入缝：换一处世界输入。生产路径没有调用者，见 core/physics_stepper.h 的同名声明。
    void inject_world_inputs(const PhysicsWorldInputSwap& swap) override;
    void begin_frame(Scene& scene, FrameIndex frame) override;
    void substep(Scene& scene, const PhysicsStepContext& context) override;
    void end_frame(Scene& scene, FrameIndex frame) override;

    int substeps() const;
    long long steps() const override;
    double step_seconds() const { return step_seconds_; }
    const PhysicsRunReport& report() const override { return report_; }

    // 一次 substep 都不调用）。end_frame 只在真的走过 substep 时才回写姿态通道；没走过时通道里留的是
    // publish_pose() 刚发布的 FK 姿态。
    bool last_frame_advanced() const override;

    void current_body_samples(std::vector<PhysicsBodySample>& out) const override;
    PhysicsContactStats contacts() const override;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    // 「世界的起点」是这一次会话给的一格，begin_frame 只读它（它不在报告里：报告是物理层的事实，
    // 而这一格是调用方的选择；把它混进报告会让探针/烘焙的产物跟着动）。
    WorldStartPoint world_start_ = WorldStartPoint::StartFrame;
    PhysicsRunReport report_;
    double step_seconds_ = 0.0;
};

}  // namespace mmdm
