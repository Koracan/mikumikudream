// 形变骨架求值（票 04）：**动画 → 付与/付与親 → IK → 物理 → 蒙皮**（plan §5/§10、CONTEXT.md 的词）。
//
// 契约：
//   * 坐标系是 MMD 左手系，内部不做任何镜像（ADR-0008）。参考实现 saba 内部是右手系（到处 InvZ），
//     这里只搬语义，不搬坐标系。
//   * 求值顺序来自 saba 的权威顺序（`MMDModel.cpp:156-170`）：
//     `morph → UpdateNodeAnimation(false)[付与/付与親/IK] → 物理 → UpdateNodeAnimation(true)[物理之后变形]`。
//   * 每个「变形层级」（deform_layer）**小的先求值**；同一层内保持骨骼下标顺序（稳定排序）。
//     deform_layer 的真实后果只有一个：**付与/IK 的求值顺序**。所以「付与親的层级比付与子大」时，
//     付与子看到的是付与親**尚未**求得付与量时的值——这是可观测的、也是刻意的（见 tests/test_04_eval.py）。
//   * `deform_after_physics` 的骨骼走「物理之后」那一遍：它是在**物理那一遍之后**重新算局部变换的，
//     因此它能看见第一遍里已经算好的付与/IK 结果。物理本身由 mmdm::PhysicsStepper 接口推进
//     （core/physics_stepper.h，票 04/05 的冻结接口）；没给 stepper 时用 NullPhysicsStepper，
//     并且**必须**发一条说明后果的警告（见 warnings()）。
//   * 确定性：求值只依赖「模型 + 动作 + 帧号 + 子步数」，没有时间、没有随机数；同一输入两次求值逐位相同。
#pragma once

#include "core/physics_stepper.h"
#include "core/scene.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 一根骨在某帧求值后的状态（全部是 MMD 坐标与单位）。
struct BonePose {
    Vec3 translate;          // 局部平移 = 静止偏移 + 动画平移 + 付与平移
    Quat rotate;             // 局部旋转 = IK 旋转 * 动画旋转 * 付与旋转
    Vec3 anim_translate;     // 动画平移（VMD 采样值）
    Quat anim_rotate;        // 动画旋转（VMD 采样值）
    Quat ik_rotate;          // IK 解出的旋转（未参与 IK 时是单位四元数）
    Vec3 append_translate;   // 付与（平移）量
    Quat append_rotate;      // 付与（旋转）量
    Mat4 local;
    Mat4 world;              // 行主序世界矩阵（平移在 3/7/11）—— 本票的验收对象
};

// 求值期的警告。code 是机器可读的稳定标识（票 08 的报告会消费）；message **必须写出后果**。
struct EvalWarning {
    std::string code;
    std::string message;
};

struct ModelEvaluation {
    std::size_t model_index = 0;
    std::vector<BonePose> bones;          // 与 skeleton.bones 对齐
    std::vector<float> morph_weights;     // 组形态传播之后的形态权重（与 model.morphs 对齐）
    std::vector<Vec3> skinned_positions;  // 只在 skin() 之后有意义
    std::vector<Vec3> skinned_normals;
};

class SkeletonEvaluator {
public:
    // stepper == nullptr 时用 NullPhysicsStepper，并记一条 eval.physics_not_advanced 警告。
    // substeps/profile 只影响 PhysicsStepContext（step_seconds = 1 / (30 * substeps)）与警告文字。
    explicit SkeletonEvaluator(PhysicsStepper* stepper = nullptr, int substeps = 1,
                               std::string profile_name = std::string());

    // 求值整个场景的一帧（每个模型实例各跑一遍管线；物理是共享世界，按场景推进一步）。
    void evaluate(Scene& scene, FrameIndex frame);

    // 顶点蒙皮（BDEF1/2/4 + SDEF 按 BDEF2 语义）。票 07 的 ABC 会调它；本票的验收只要求骨骼世界矩阵。
    // 内部把 `BonePose::world` 先乘上 bind 姿态的逆再交给 skin_vertices（见 .cpp 里的说明与 saba 的出处）：
    // 静置姿态下蒙皮结果是**资产原始顶点**，动画下是 MMD 语义的蒙皮点。
    void skin(const Scene& scene, std::size_t model_index);

    const std::vector<ModelEvaluation>& results() const { return results_; }
    const std::vector<EvalWarning>& warnings() const { return warnings_; }
    // 按 code 幂等（重复的同类警告只留第一条）。
    void add_warning(const std::string& code, const std::string& message);

    bool physics_advanced() const { return stepper_ != nullptr; }
    int substeps() const { return substeps_; }
    double step_seconds() const;
    const std::string& profile_name() const { return profile_; }

private:
    PhysicsStepper* stepper_ = nullptr;
    int substeps_ = 1;
    std::string profile_;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;
    // bind 姿态的骨骼原点（只读副本，第一次 evaluate() 时抓）。
    // 为什么必须自己留一份：物理把 `Bone::origin` 当成**回写通道**（physics_stepper_impl.h：模式 1 的
    // 刚体位置写回 scene 的骨骼原点），所以那个字段在第一次物理子步之后就不再是资产的静置原点了。
    // 而 bind 逆必须是**资产**的静置姿态（saba 的 m_inverseInit 只在建模时算一次、之后不变），
    // 否则物理位移会在蒙皮矩阵里被自己抵消掉 —— 实测就是帧 0 出现 0.0955 的假差异（见票 07 Comments）。
    std::vector<std::vector<Vec3>> bind_origins_;
};

}  // namespace mmdm
