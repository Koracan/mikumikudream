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
//   * ★ 票 30（两遍的**边界**）★：`deform_after_physics` **只**决定「第二遍（物理之后）重算哪些骨」，
//     它**不**决定「第一遍算不算这根骨」。第一遍的产物是**本帧的动画姿态**，而它要经 publish_pose()
//     发布到姿态通道给物理读（模式 0 摆刚体 / 模式 2 对位置 / 刚体初值）与报告读；第一遍跳过标记骨会让
//     通道里那根骨的世界变换退化成**父骨**的世界变换（state.local 还是默认单位阵），物理因此看到错的位置
//     —— `eval_probe` 的「mode-1/2 results reach the evaluation in the same frame」就是在
//     deform-after-physics.pmx 上抓这条（起始帧上报 |本骨动画位置 − 父骨位置|）。修法与证据见
//     skeleton_evaluator.cpp 的 evaluate_pass()。
//   * **静置数据只读**（票 11）：求值只读 `Bone::origin`（静置局部偏移），当前姿态写在场景的
//     **姿态通道**（`ModelInstance::pose`，core/scene.h 的 PoseChannel）里。物理读通道驱动模式 0、
//     把模式 1/2 的结果写回通道，求值再把它吃进「物理之后」那一遍。因此「从哪一帧开始跑」不改变结果。
//   * 确定性：求值只依赖「模型 + 动作 + 帧号 + 子步数 + 物理状态」，没有时间、没有随机数；
//     同一段帧、同一起始状态两次求值逐位相同。
#pragma once

#include "core/physics_stepper.h"
#include "core/scene.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 一根骨在某帧求值后的状态（MMD 坐标与单位）。
// ★ 空间约定（票 05 加实例变换之后写死）：
//   * translate / rotate / anim_* / ik_rotate / append_* / local 都是**模型空间**的量 —— 求值的全部语义
//     （IK 解算、付与/付与親、轴限位）都在模型空间里成立，实例变换**不**进这些字段；
//   * world 是**场景世界**的行主序矩阵 = 实例变换 ∘ 模型空间世界矩阵（单位变换时逐位等于后者）。
//     蒙皮（skin()）、dump（dump_bones/eval_probe）与物理报告都用它，所以「把模型挪过去」只有一处实现。
//   为什么 local 与世界不在同一空间：local 是「相对父骨」的量（与静置数据同源），把它也搬去场景世界
//   会让「本骨 = 父骨世界 × local」这条恒等式在非单位实例变换下不再成立，反而更容易写错。
struct BonePose {
    Vec3 translate;          // 局部平移 = 静止偏移 + 动画平移 + 付与平移
    Quat rotate;             // 局部旋转 = IK 旋转 * 动画旋转 * 付与旋转
    Vec3 anim_translate;     // 动画平移（VMD 采样值）
    Quat anim_rotate;        // 动画旋转（VMD 采样值）
    Quat ik_rotate;          // IK 解出的旋转（未参与 IK 时是单位四元数）
    Vec3 append_translate;   // 付与（平移）量
    Quat append_rotate;      // 付与（旋转）量
    Mat4 local;              // 模型空间：局部的父->子变换
    Mat4 world;              // 行主序**场景世界**矩阵（平移在 3/7/11），含实例变换 —— 本票的验收对象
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

    // ---- 起始帧（CONTEXT.md 的「起始帧」；ADR-0009）----
    //
    // 一次求值/烘焙的**起点帧**：物理世界的初态取自**这一帧的动画姿态**（零速度），而且**这一帧内不
    // 推进物理** —— 它的输出逐位等于该帧的 FK 姿态，物理从**下一帧**开始。它与「帧 0」不是一回事：
    // `bake --start 10` 的起始帧是 10。
    //
    // 字段为什么在求值器（运行期上下文）而不是 profiles/*.json：profile 是**参数集**（它由
    // profiles/README.md 冻结、每个字段都必须出现、改动要连同 manifest 一起记），而起始帧是**这一次
    // 运行**的上下文，随调用方的 --start 变。名字就叫 start_frame，不引入同义词（CONTEXT.md 的词表）。
    //
    // 显式设置用 set_start_frame()；**没有显式设置**时，本次求值的第一帧就是起始帧 —— 调用方
    // （bake / dump_bones / export_abc / eval_probe）一律从它自己的 start 开始逐帧求值，所以两者同值；
    // 之后若求值到**更小**的帧号（物理世界会在那里被重建），起始帧跟着下调到那一帧，与
    // bullet_physics_stepper 的 world-rewound 语义一致。
    static constexpr FrameIndex kStartFrameAuto = -1;   // 「还没定下来」的哨兵

    void set_start_frame(FrameIndex frame);                   // 显式指定（bake 从 --start 给）
    FrameIndex start_frame() const { return start_frame_; }   // 未求值过时是 kStartFrameAuto
    bool start_frame_explicit() const { return start_frame_explicit_; }
    bool is_start_frame(FrameIndex frame) const {
        return start_frame_ != kStartFrameAuto && frame == start_frame_;
    }

    // 求值整个场景的一帧（每个模型实例各跑一遍管线；物理是共享世界，按场景推进一步）。
    // 起始帧上不推进物理（见上）：begin_frame 照常调用（世界要建起来、模式 0 的刚体要摆好），
    // 但 substep 一次都不调，end_frame 因此也不回写 —— 输出就是该帧的 FK 姿态。
    void evaluate(Scene& scene, FrameIndex frame);

    // 顶点蒙皮（BDEF1/2/4 + SDEF 的真实球面形变，见 skinning.h）。票 07 的 ABC 会调它。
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
    // 起始帧的解析（ADR-0009）：显式给过就用它；否则把本次求值到的最小帧号定为起始帧。
    FrameIndex resolve_start_frame(FrameIndex frame);

    PhysicsStepper* stepper_ = nullptr;
    int substeps_ = 1;
    std::string profile_;
    // 起始帧（ADR-0009，见上面的说明）。kStartFrameAuto = 还没定下来。
    FrameIndex start_frame_ = kStartFrameAuto;
    bool start_frame_explicit_ = false;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;
    // bind 姿态的骨骼原点（**静置数据**的只读副本，第一次 evaluate() 时抓）。
    // bind 逆必须是资产的静置姿态（saba 的 m_inverseInit 只在建模时算一次、之后不变）。
    // 票 11 之后 `Bone::origin` 在整条管线上都是**只读**的（求值不写它、物理把结果写进姿态通道），
    // 所以这份快照与「每次当场读 scene 的 origin」**逐位相同**；`eval_probe` 的
    // 「bind snapshot vs live rest data」检查（含 --corrupt_rest 反证）就是钉这一条。
    // 历史上它曾经是**承重的**：票 05 的物理把 `Bone::origin` 当回写通道，不缓存快照会让物理位移在
    // 蒙皮矩阵里自我抵消（票 07 实测帧 0 的 0.0955 假差异）。那条回写被票 11 拔掉之后，
    // 这个症状从根上不可能再出现；快照保留为一份便宜的护栏（也省掉每帧重复累加 bind 层级）。
    std::vector<std::vector<Vec3>> bind_origins_;
};

}  // namespace mmdm
