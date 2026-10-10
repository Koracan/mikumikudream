//   * 姿态通道是**模型空间**的，而本文件的刚体/关节/bone_pose 都在**共享物理世界的世界空间**里：
//   * 写回也写进姿态通道：模式 1 写位置 + 旋转，模式 2 只写旋转（位置留给求值发布的动画姿态）；
//     让「同一起始帧连跑两次逐位相同」成立（重建由调用方显式请求，见 request_rebuild）。
//
// 报告的值对象住在 core/physics_report.h：消费方不需要这个文件，也不需要 Bullet。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

class BulletPhysicsStepper final : public PhysicsStepper {
public:
    explicit BulletPhysicsStepper(const PhysicsProfile& profile);
    ~BulletPhysicsStepper() override;

    // 公共结构那几口（建世界 / 重置 / 预滚 / 走子步 / 报告 / 世界帧号那一格）+ 续走那一口。
    void build_world(Scene& scene, FrameIndex seed_frame) override;
    // 显式请求重建：请求先记下，等下一次 begin_frame（姿态发布之后）执行。
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) override;
    void reset_world() override;
    void preroll(Scene& scene) override;
    void begin_frame(Scene& scene, FrameIndex frame) override;
    void substep(Scene& scene, const PhysicsStepContext& context) override;
    void end_frame(Scene& scene, FrameIndex frame) override;
    void continue_substeps(Scene& scene, int count, double step_seconds) override;
    const PhysicsRunReport& report() const override { return report_; }
    PhysicsWorldReadings readings() const override;

    void set_substeps(int substeps) override;
    // 这一次建世界带的预滚两段（种子的暂态；0/0 = 不带）。缺省 = 构造时 profile 自己那两段。
    void set_seed_preroll(int blend_steps, int hold_steps) override;
    // 注入缝：换一处世界输入。生产路径没有调用者，见 core/physics_stepper.h 的同名声明。
    void inject_world_inputs(const PhysicsWorldInputSwap& swap) override;

    int substeps() const;
    long long steps() const override;
    double step_seconds() const { return step_seconds_; }

    // 本帧一次 substep 都没调用）。end_frame 只在真的走过 substep 时才回写姿态通道；没走过时通道里留的是
    // publish_pose() 刚发布的 FK 姿态。
    bool last_frame_advanced() const override;

    void current_body_samples(std::vector<PhysicsBodySample>& out) const override;
    PhysicsContactStats contacts() const override;

private:
    // 执行重建的那一下（把世界扔掉重建 + 报出 world_rewound 与那一句具名说明）。
    void perform_rebuild(Scene& scene, FrameIndex seed_frame, const PhysicsWorldRebuildNote& note);
    // 这一次**建世界**用的那一份 profile：与 profile_ 逐字段相同，只有预滚两段换成有效值
    //（set_seed_preroll 交下来的那两段）。建世界只有这一处入口，于是"带不带种子的暂态"只有一处答案。
    PhysicsProfile seeded_profile() const;
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    PhysicsRunReport report_;
    double step_seconds_ = 0.0;
    // 这一次建世界/重建用的**预滚两段**（种子的暂态）。构造时取 profile 自己那两段，此后只由
    // set_seed_preroll() 改 —— 它**不进**世界输入水印（见 physics/physics_inputs.h 的那一段说明）。
    int seed_preroll_blend_ = 0;
    int seed_preroll_hold_ = 0;
    // 调用方请求的重建：记下它，等下一次 begin_frame 执行（理由见 request_rebuild 的注释）。
    bool rebuild_pending_ = false;
    FrameIndex rebuild_seed_frame_ = -1;
    PhysicsWorldRebuildNote rebuild_note_;
};

}  // namespace mmdm
