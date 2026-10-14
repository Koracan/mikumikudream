// 探针的**内部件**（只给 physics_probe_operator.cpp 与 physics_probe_scenes.cpp 看）：
//   * 六个内建合成场景（--synthetic 的六个模式）的入口；
//   * 两条**反证缝**：包装步进器，刻意注入一处非法 substep / 一处世界输入变化 —— 它们要红的地方
//     在生产路径上不可达（两个调用点都先 begin_frame、N 与 dt 都由 profile 算出来），所以只能这么造。
#pragma once

#include "core/physics_report.h"
#include "core/physics_stepper.h"
#include "core/scene.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"

#include <cmath>
#include <cstdint>
#include <limits>
#include <string>

namespace mmdm {

// ---- 内建合成场景（--synthetic 的六个模式；装配在 physics_probe_scenes.cpp）----
void build_three_modes_scene(Scene& scene);
void build_clamp_scene(Scene& scene);
void build_extremes_scene(Scene& scene);
void build_chain_clean_scene(Scene& scene);
void build_pendulum_static_scene(Scene& scene);
void build_collision_demo_scene(Scene& scene);

// 刻意注入非法 substep context 的缝。
//
// 三条 substep 警戒（substep() 在 begin_frame() 之前 / 子步序号越界 / step_seconds 与 profile 的固定步长
// 不符）在生产路径上**不可达**：两个调用点都先 begin_frame、substep_index 恒在 [0, count) 内、
// step_seconds 恒由 profile 算出来。它们是**防御线**，不是生产路径会走到的分支 —— 所以给它们判据时
// 只能由这里刻意注入一次非法 context。
//
// 为什么写成装饰器而不是第二个循环：驱动器只有一条（drive_physics），而装饰器能用上基类的全部接口 ——
// 只有 report / steps / last_frame_advanced / contacts / current_body_samples 都在
// PhysicsStepper 上，这个类才写得出来（它不需要 Bullet，也不需要任何具体实现）。
class SubstepInjector final : public PhysicsStepper {
public:
    SubstepInjector(PhysicsStepper& inner, std::string mode, int substeps, double step_seconds)
        : inner_(inner), mode_(std::move(mode)), substeps_(substeps > 0 ? substeps : 1),
          step_seconds_(step_seconds) {}

    void set_substeps(int substeps) override {
        substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    // 第一次 begin_frame **之前**先交给步进器一个合法 context：那一支警戒（世界还没建就 substep）
    // 只在这里可观测。之后的 begin_frame 会看到帧号没有前进 ⇒ 照常重建世界（那条警告不是本缝要的）。
    void begin_frame(Scene& scene, FrameIndex frame) override {
        if (mode_ == "no-begin-frame" && !injected_) {
            injected_ = true;
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = 0;
            context.substep_count = substeps_;
            context.step_seconds = step_seconds_;
            inner_.substep(scene, context);
        }
        inner_.begin_frame(scene, frame);
    }

    void substep(Scene& scene, const PhysicsStepContext& context) override {
        if (!injected_ && mode_ != "none") {
            injected_ = true;   // 只注入一次：第一个可见帧的第一个子步
            PhysicsStepContext illegal = context;
            if (mode_ == "bad-range") {
                illegal.substep_index = illegal.substep_count;        // [0, count) 之外
            } else if (mode_ == "bad-step-seconds") {
                illegal.step_seconds = context.step_seconds * 1.5;    // 与 1/(frame_rate*N) 不符
            } else if (mode_ == "zero-step-seconds") {
                illegal.step_seconds = 0.0;                            // 世界一步都不会走
            } else if (mode_ == "plus-one-ulp") {
                // 边界：比固定步长多最后一位，世界仍然必须恰好走一步（不许把这一步吃掉）。
                illegal.step_seconds = std::nextafter(context.step_seconds,
                                                     std::numeric_limits<double>::infinity());
            }
            inner_.substep(scene, illegal);
            return;
        }
        inner_.substep(scene, context);
    }

    void end_frame(Scene& scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene& scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    // 公共结构其余几口原样转手：装饰器只负责注入，不负责改世界的形状。
    void build_world(Scene& scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene& scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }

    const PhysicsRunReport& report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample>& out) const override {
        inner_.current_body_samples(out);
    }

private:
    PhysicsStepper& inner_;
    std::string mode_;
    int substeps_ = 2;
    double step_seconds_ = 0.0;
    bool injected_ = false;
};

// 刻意在**同一个帧号**上换一处世界输入的缝。
//
// 为什么需要它：换 profile / 换子步 / 换重力 / 换实例摆位在生产入口集合里都不可达
//（换这些 = 重建整个会话），于是"重建看的是**世界输入**、不是帧号"这件事造不出会红的反证。
// 这条缝照 --inject_substep 的先例：只注入一次、只改一处、自己点名，默认路径一个字节不动。
//
// 形状：在第 k 帧先走一次正常的 begin_frame()（世界照常向前），然后在**不改帧号**的前提下换一处
// 输入，再对**同一个帧号**调一次 begin_frame()。结论读步进器报告里的 world_rewound（不读散文）：
//   * mode=none                            —— 两次调用之间一处都没换 ⇒ **不许**重建
//                                              （同帧号 + 同水印 + 世界一步都没走）；
//   * gravity / substeps / profile-identity —— 水印变了 ⇒ **必须**重建。
// 红臂落在 none 那一条上：把 begin_frame 的判据改回"只看帧号"（frame <= last_frame），
// "同一帧再来一次"就会被当成回溯 ⇒ none 那一跑也报 world_rewound，那条判据当场红。
//
// 注入是**持续的**：注入之后每一帧都按新输入算。为什么：步进器里 N 那一半会被每个 substep 的
// context 覆盖回入口的值，只注入一次的话水印每帧都会翻回去，变成"每帧重建"（那不是"换了一次输入"）。
class InputChangeInjector final : public PhysicsStepper {
public:
    InputChangeInjector(PhysicsStepper& inner, std::string mode, FrameIndex inject_frame,
                        const PhysicsProfile& profile, int substeps, const Scene& scene)
        : inner_(inner), mode_(std::move(mode)), inject_frame_(inject_frame), profile_(profile),
          substeps_(substeps > 0 ? substeps : 1) {
        before_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
        if (mode_ == "gravity") {
            // 换一处：重力（单位与 profile 相同，MMD 那一档是 -98）。幅度 20 够大到轨迹必然分开。
            swap_.has_gravity = true;
            swap_.gravity = profile_.gravity;
            swap_.gravity.y += 20.0f;
            profile_.gravity = swap_.gravity;
        } else if (mode_ == "substeps") {
            // 换一处：N。+1 正是**绕过入口**的那种值 —— 入口只接受 profile 允许的集合，这里直接改。
            substeps_ += 1;
        } else if (mode_ == "profile-identity") {
            // 换一处：profile 身份（名字那一端）。这个名字入口查不到 —— 又一处"绕过入口"。
            swap_.has_profile_identity = true;
            swap_.profile_identity = profile_.name + "+injected";
            profile_.name = swap_.profile_identity;
        }
        after_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
    }

    void set_substeps(int substeps) override {
        // 入口在建世界之前说一次 N。注入之后按**新** N 走（持续注入），所以这里不把它收回来。
        if (mode_ != "substeps") substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    void begin_frame(Scene& scene, FrameIndex frame) override {
        if (applied_) apply_once();          // 持续：注入之后每一帧都按新输入算（幂等）
        inner_.begin_frame(scene, frame);    // 第一次：入口那条路（此时还没有换输入）
        if (!applied_ && frame >= inject_frame_) {
            applied_ = true;
            apply_once();
            // 判定不住在步进器里（公共结构没有"要不要重建"这一条），所以**缝自己扮演调用方**：
            // 它换了世界输入，于是它显式请求重建 —— 这正是导出预览那条策略在做的事。水印没有变
            // （mode=none）时什么都不请求：同一帧号 + 同一水印 + 世界一步都没走 ⇒ 不重建。
            if (after_digest_ != before_digest_) {
                PhysicsWorldReadings before = inner_.readings();
                PhysicsWorldRebuildNote note;
                note.previous_frame = before.world_frame;
                note.previous_inputs_digest = before.built_inputs_digest;
                note.wanted_inputs_digest = after_digest_;
                inner_.request_rebuild(frame, note);
            }
            inner_.begin_frame(scene, frame);   // 第二次：**同一个帧号** —— 判据在这里生效
            rewound_ = inner_.report().world_rewound;
            observed_ = true;
        }
    }

    void substep(Scene& scene, const PhysicsStepContext& context) override { inner_.substep(scene, context); }

    void end_frame(Scene& scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene& scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    // 公共结构其余几口原样转手：这条缝只注入"换一处输入"与"谁来请求重建"，不改世界的形状。
    void build_world(Scene& scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene& scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }

    const PhysicsRunReport& report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample>& out) const override {
        inner_.current_body_samples(out);
    }

    // 缝自己的读数（探针把它们打成一条**字段**行：读的人不许去匹配散文）。
    bool observed() const { return observed_; }
    bool rewound() const { return rewound_; }
    FrameIndex inject_frame() const { return inject_frame_; }
    std::uint64_t before_digest() const { return before_digest_; }
    std::uint64_t after_digest() const { return after_digest_; }

private:
    void apply_once() {
        if (mode_ == "substeps") {
            inner_.set_substeps(substeps_);
            return;
        }
        if (mode_ != "none") inner_.inject_world_inputs(swap_);
    }

    PhysicsStepper& inner_;
    std::string mode_;
    FrameIndex inject_frame_ = 0;
    PhysicsProfile profile_;              // 这一次世界真的用的那一份（注入改的就是它）
    int substeps_ = 1;                    // 这一次世界真的用的 N（注入之后是新值）
    PhysicsWorldInputSwap swap_;
    std::uint64_t before_digest_ = 0;
    std::uint64_t after_digest_ = 0;
    bool applied_ = false;
    bool observed_ = false;
    bool rewound_ = false;
};

}  // namespace mmdm
