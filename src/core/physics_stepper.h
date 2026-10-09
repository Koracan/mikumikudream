// 物理侧**不得**自己累加时间 —— 绝不让 Bullet 走 maxSubSteps 那条路，
// 每个子步只推进 context.step_seconds 这一个固定步长。这是「同输入逐位相同」的前提。
//
// 这是**唯一**的步进器接口：物理开与物理关都从它后面走，消费方只看它、不许 downcast 到具体实现
//（具体实现与它的工厂住在 physics/，只有物理层自己需要知道）。
#pragma once

#include "core/physics_report.h"
#include "core/scene.h"

#include <string>

namespace mmdm {

// 世界的起点：这是**一条缝**（世界从哪开始），不是两套实现。步进器只认这一格 —— 从名字到这一格的
// 那次比较只有一处（gui/timeline.cpp 的 world_start_point_for），于是「世界要不要从头再来」不会在
// 时间轴那边各判一次、也不会与步进器自己的判断漂开。缺省是 StartFrame：没有显式点名的那几条路
// （烘焙、物理探针、视口那几条）行为一个字都不动。
enum class WorldStartPoint {
    StartFrame,     // 世界的状态 = 从起始帧连续跑到目标帧（回溯即重建，逐位可复现）
    CurrentState,   // 世界带着此刻的状态继续走（回溯不重置它，结果与"从起始帧跑过来"不是同一份）
};

struct PhysicsStepContext {
    FrameIndex frame = 0;       // 时间轴帧号（整数帧）
    int substep_index = 0;      // 本帧内的子步序号，[0, substep_count)
    int substep_count = 0;      // 每帧子步数 N（来自物理 profile）
    double step_seconds = 0.0;  // 恰好等于 1/(30*N)：本子步要显式推进的时间
};

// 「物理关」也有报告对象：一份**稳定**的空报告 —— 同一个对象、字段永远是默认值。
// 为什么要有它：「没有报告」与「报告说这一帧什么都没发生」是两件事，前者逼每个消费方各写一个分支。
//
// 射程如实写：今天真的读这份空报告的只有 bake 的 physics-off 那条路（它把 report()/steps() 当
// 唯一一份接口用）。GUI 那条路没有步进器就走自己的记账（会话在 profile=none 时不建步进器，
// 这条已被判据钉住），要让它也读这份空报告就得改输出文本，不在本次射程内。
inline const PhysicsRunReport& empty_physics_run_report() {
    static const PhysicsRunReport report;
    return report;
}

// 注入缝要换的那两样「与场景无关」的世界输入。字段刻意只用 core 里已经有的类型：
// 水印怎么算住在 physics/（physics_inputs.h 的 physics_world_digest），这条口子只负责把
// "换成了什么"交过去，不负责解释它。
struct PhysicsWorldInputSwap {
    bool has_gravity = false;
    Vec3 gravity;                    // 新重力（与 profile 同一个单位）
    bool has_profile_identity = false;
    std::string profile_identity;    // 新 profile 身份（名字那一端）
};

class PhysicsStepper {
public:
    virtual ~PhysicsStepper() = default;

    // 本帧推进多少个子步。求值器在 begin_frame 之前说一次，因为预滚（世界种子的一部分）
    // 要在建世界时就用**同一个固定步长**跑 —— 步长由 N 算出来，绝不做浮点累加。
    virtual void set_substeps(int substeps) { (void)substeps; }

    // 换一处世界输入。**生产路径上一个调用者都没有**：生产路径的输入只由构造函数（profile 身份
    // 与重力）与 set_substeps()（N）给定，换输入就是换一次会话/重建一次世界。
    // 这条口子存在的唯一理由：让「同一帧号换输入必须重建」有一条真的会红的判据
    //（physics_probe 的 --inject_input_change，见 src/physics/bullet_physics_stepper.cpp 的 begin_frame）。
    // 空步进器没有世界可换，所以默认实现什么都不做。
    virtual void inject_world_inputs(const PhysicsWorldInputSwap& swap) { (void)swap; }

    virtual void begin_frame(Scene& scene, FrameIndex frame) = 0;

    virtual void substep(Scene& scene, const PhysicsStepContext& context) = 0;

    virtual void end_frame(Scene& scene, FrameIndex frame) = 0;

    // 消费方真正需要的东西。默认实现就是「什么都没发生」，于是空步进器只靠这一份默认值就有
    // 一份报告对象，而不是一个「报告缺席」的洞。
    virtual const PhysicsRunReport& report() const { return empty_physics_run_report(); }
    virtual long long steps() const { return 0; }
    virtual bool last_frame_advanced() const { return false; }
    virtual PhysicsContactStats contacts() const { return PhysicsContactStats{}; }
    virtual void current_body_samples(std::vector<PhysicsBodySample>& out) const { out.clear(); }
};

// 空实现：**必须**发一条说明后果的警告
//（例如「本版不推进物理：物理驱动的骨骼停在动画姿态，物理后变形骨骼不做二次变形」）。
// 报告 / 步数 / 接触 / 刚体采样都走基类的默认值：稳定的空报告。
class NullPhysicsStepper final : public PhysicsStepper {
public:
    void set_substeps(int) override {}
    void begin_frame(Scene&, FrameIndex) override {}
    void substep(Scene&, const PhysicsStepContext&) override {}
    void end_frame(Scene&, FrameIndex) override {}
};

}  // namespace mmdm
