// 物理侧**不得**自己累加时间 —— 绝不让 Bullet 走 maxSubSteps 那条路，
// 每个子步只推进 context.step_seconds 这一个固定步长。这是「同输入逐位相同」的前提。
//
// 这是**唯一**的步进器接口：物理开与物理关都从它后面走，消费方只看它、不许 downcast 到具体实现
// （具体实现与它的工厂住在 physics/，只有物理层自己需要知道）。
//
// 这里只有**公共结构**：建世界 / 重置 / 走子步 / 预滚 / 报告，外加世界帧号那一格。两份预览平等地
// 站在它上面，所以它不认识任何一方的名字：没有一个模式名、没有一个模式值。「要不要重建世界」
// 也**不**在这里判 —— 那三条判定住在导出预览那条策略里（src/session/timeline_world.cpp），它读
// readings() 交出来的那些格子自己判，再用 request_rebuild() 显式请求。判定一旦住进步进器，
// 同一条缝就有两处答案，而其中一处是谁也不该有的模式判断。
#pragma once

#include "core/physics_report.h"
#include "core/scene.h"

#include <string>

namespace mmdm {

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

// 步进器交出来的**读数**：策略判「这一次要不要重建世界」需要的每一格都在这里，而判定本身不在这里。
// 为什么必须交出来而不是让步进器自己判：判定属于调用方（两条预览各有一条策略），步进器只负责
// 如实报出世界此刻的事实 —— 谁握住事实、谁做决定，两件事分开才只有一处答案。
struct PhysicsWorldReadings {
    bool has_world = false;                // 此刻有没有一个世界（false = 还没建起来）
    FrameIndex world_frame = -1;           // 世界停在哪一帧（世界帧号那一格；-1 = 世界还没站到任何一帧上）
    long long steps = 0;                   // 这个世界一共走了多少物理步（预滚也算在里面）
    long long steps_at_frame_begin = 0;    // 世界开始当前这一帧时走了多少步（「同一帧重跑」的读数）
    std::uint64_t built_inputs_digest = 0; // 建这个世界用的那一次世界输入水印
};

// 一次**显式的重建请求**自带的备注。为什么由调用方给：步进器只报告它自己核得过来的事实（重建之前
// 世界停在哪一帧、旧世界是哪一份输入、这一次要的是哪一份），而「为什么要重建」只有策略知道；
// 这两样事实足够让报告把那句话说完整，又不必让步进器去猜调用方的理由。
struct PhysicsWorldRebuildNote {
    FrameIndex previous_frame = -1;            // 重建之前世界停在哪一帧（-1 = 还没有世界）
    std::uint64_t previous_inputs_digest = 0;  // 旧世界是哪一份输入建起来的
    std::uint64_t wanted_inputs_digest = 0;    // 这一次要的是哪一份输入
};

class PhysicsStepper {
public:
    virtual ~PhysicsStepper() = default;

    // ---- 建世界 / 重置 ---------------------------------------------------------------
    // 建世界：从 seed_frame 的姿态把世界种下来、跑完预滚（世界种子的一部分），速度为零。
    virtual void build_world(Scene& scene, FrameIndex seed_frame) = 0;

    // 显式的重建请求（**策略**的口子）：把此刻这个世界整个丢掉，按这一次的世界输入从头再来。
    // 步进器不自己决定什么时候调它（那三条判定住在导出预览那条策略里）。
    // 请求在**下一次 begin_frame** 时执行：世界的种子是求值器为那一帧发布的姿态，早一步执行
    // 读到的还是上一帧留在通道里的那一份，同一个请求会种出另一个世界。
    virtual void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) = 0;

    // 重置：把这个世界整个丢掉，一次子步都不留（下一次推进之前必须先 build_world / request_rebuild）。
    virtual void reset_world() = 0;

    // ---- 预滚（世界种子的一部分）-----------------------------------------------------
    // 建世界时跑到它自己那段上去：混合段 + 保持段，两端速度为零，固定步长、不可传参。
    virtual void preroll(Scene& scene) = 0;

    // ---- 走子步 ----------------------------------------------------------------------
    // 世界站到这一帧上：喂它这一帧的姿态（宿主骨 + 运动学刚体摆位），并记下「这一帧的世界从这里开始」。
    // 这里**不判**要不要重建 —— 世界还不存在时建它是没有选择的（一步都走不了），而「已经有一个世界、
    // 要不要扔掉重建」是策略的事。
    virtual void begin_frame(Scene& scene, FrameIndex frame) = 0;

    // 走一个子步：时间恰好是 context.step_seconds（绝不让 Bullet 自己累加）。
    virtual void substep(Scene& scene, const PhysicsStepContext& context) = 0;

    // 发布：本帧真的走过子步，才把物理结果写回姿态通道（没走过时通道里留的是本帧发布的 FK 姿态）。
    virtual void end_frame(Scene& scene, FrameIndex frame) = 0;

    // 在**世界已经站在的那一帧**上再走 count 个子步并发布：不重置、不换帧、不改世界帧号那一格。
    // 这是「同一帧上继续走」的那条口（常驻推进要用它）—— 它对「再要一次同一帧」的答案是接着走，
    // 而不是把世界扔掉重建。
    virtual void continue_substeps(Scene& scene, int count, double step_seconds) = 0;

    // ---- 报告 + 世界帧号那一格 -------------------------------------------------------
    virtual const PhysicsRunReport& report() const = 0;
    virtual PhysicsWorldReadings readings() const = 0;

    // 本帧推进多少个子步。求值器在 begin_frame 之前说一次，因为预滚（世界种子的一部分）
    // 要在建世界时就用**同一个固定步长**跑 —— 步长由 N 算出来，绝不做浮点累加。
    virtual void set_substeps(int substeps) { (void)substeps; }

    // 这一次**建世界**带的预滚两段（世界种子的暂态）：0/0 = 世界就是种子那一刻本身 —— 刚体摆在种子
    // 姿态上、速度为零，一个预滚子步都不跑。与 set_substeps(N) 同一个形状：谁要在下一次建世界 / 重建
    // **之前**说一次，说完由 build_world / request_rebuild 那两条路用它。
    //
    // 交下来的是**两段长度**，不是"哪一份预览"：这里没有模式名、也没有模式值 —— 谁来决定这两段多长
    // 住在调用方那条策略里（见 session/timeline_world.cpp 的 seed_preroll_for）。默认实现什么都不做：没有世界可建
    // 的空步进器照旧；具体实现自己那一份的缺省值就是 profile 自己那两段（不改这一口时逐位不变）。
    virtual void set_seed_preroll(int blend_steps, int hold_steps) { (void)blend_steps; (void)hold_steps; }

    // 换一处世界输入。**生产路径上一个调用者都没有**：生产路径的输入只由构造函数（profile 身份
    // 与重力）与 set_substeps()（N）给定，换输入就是换一次会话/重建一次世界。
    // 这条口子存在的唯一理由：让「同一帧号换输入必须重建」有一条真的会红的判据
    // （physics_probe 的 --inject_input_change，见 src/physics/bullet_physics_stepper.cpp）。
    // 空步进器没有世界可换，所以默认实现什么都不做。
    virtual void inject_world_inputs(const PhysicsWorldInputSwap& swap) { (void)swap; }

    // 消费方真正需要的东西。默认实现就是「什么都没发生」，于是空步进器只靠这一份默认值就有
    // 一份报告对象，而不是一个「报告缺席」的洞。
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
    void build_world(Scene&, FrameIndex) override {}
    void request_rebuild(FrameIndex, const PhysicsWorldRebuildNote&) override {}
    void reset_world() override {}
    void preroll(Scene&) override {}
    void set_substeps(int) override {}
    void begin_frame(Scene&, FrameIndex) override {}
    void substep(Scene&, const PhysicsStepContext&) override {}
    void end_frame(Scene&, FrameIndex) override {}
    void continue_substeps(Scene&, int, double) override {}
    const PhysicsRunReport& report() const override { return empty_physics_run_report(); }
    PhysicsWorldReadings readings() const override { return PhysicsWorldReadings{}; }
};

}  // namespace mmdm
