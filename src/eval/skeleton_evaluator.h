//   * 求值顺序来自 saba 的权威顺序（`MMDModel.cpp:156-170`）：
//     付与子看到的是付与親**尚未**求得付与量时的值——这是可观测的、也是刻意的（见 tests/test_04_eval.py）。
//     并且**必须**发一条说明后果的警告（见 warnings()）。
//     通道里那根骨的世界变换退化成**父骨**的世界变换（state.local 还是默认单位阵），物理因此看到错的位置
#pragma once

#include "core/physics_stepper.h"
#include "core/scene.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <cstddef>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

//   为什么 local 与世界不在同一空间：local 是「相对父骨」的量（与静置数据同源），把它也搬去场景世界
struct BonePose {
    Vec3 translate;          // 局部平移 = 静止偏移 + 动画平移 + 付与平移
    Quat rotate;             // 局部旋转 = IK 旋转 * 动画旋转 * 付与旋转
    Vec3 anim_translate;     // 动画平移（VMD 采样值）
    Quat anim_rotate;        // 动画旋转（VMD 采样值）
    Quat ik_rotate;          // IK 解出的旋转（未参与 IK 时是单位四元数）
    Vec3 base_translate;     // 静止偏移 + 骨骼形态（消费者会再加一次：写键的人要把它反解掉）
    Quat base_rotate;        // 静止旋转（单位）+ 骨骼形态（同上）
    Vec3 append_translate;   // 付与（平移）量（消费者也会再加一次）
    Quat append_rotate;      // 付与（旋转）量（同上）
    Mat4 local;              // 模型空间：局部的父->子变换
    Mat4 world;              // 行主序**场景世界**矩阵（平移在 3/7/11），含实例变换
};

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
    // dt 的唯一来源是 resolve_physics_inputs()（physics/physics_inputs.h）：物理开那一路的调用方把它
    // 交进来；没有步进器时（kStepSecondsAuto）用仓库的整数帧时间基 —— 那一路没有世界，dt 只是记账。
    static constexpr double kStepSecondsAuto = -1.0;
    explicit SkeletonEvaluator(PhysicsStepper* stepper = nullptr, int substeps = 1,
                               std::string profile_name = std::string(),
                               double step_seconds = kStepSecondsAuto);

    static constexpr FrameIndex kStartFrameAuto = -1;   // 「还没定下来」的哨兵

    void set_start_frame(FrameIndex frame);                   // 显式指定（bake 从 --start 给）
    FrameIndex start_frame() const { return start_frame_; }   // 未求值过时是 kStartFrameAuto
    bool start_frame_explicit() const { return start_frame_explicit_; }

    void evaluate(Scene& scene, FrameIndex frame);

    //   物理写回**之后**，把「这一帧的结果」重新算出来：动作按同一帧重新采样一遍（同一帧 ⇒ 同一份
    //   FK），但**不**重新发布姿态通道 —— 通道里那份物理写回正是这一笔的输入，发布它等于把它擦掉。
    //   世界不在这里推进：谁推进谁点名（实时预览那条常驻推进走 PhysicsStepper::continue_substeps）。
    //   它存在的理由：要画的那批字节读的是 results()，而 continue_substeps 只把结果写进姿态通道，
    //   不重算 results() —— 少这一笔，窗口上的画面就停在上一拍。
    void republish_after_physics(Scene& scene, FrameIndex frame);

    void skin(const Scene& scene, std::size_t model_index);

    const std::vector<ModelEvaluation>& results() const { return results_; }
    //   编辑读的那一份：物理写回**之前**那一遍姿态（ADR-0036 第 6 条），也就是键空间那一层的世界姿态。
    //   它只由（动作，帧号）决定 —— 世界走过多少子步、这一跑是哪一份预览，一个字都不进它；所以视口里
    //   "拿鼠标改"的几何输入（手柄落点 / 枢轴 / 局部空间的基 / 命中测试）读它，同一次编辑写出的字节
    //   与模式无关就成了结构上的事，而不是一句约定。画的人读的仍然是 results()（写回之后那一遍）。
    //   两遍都是同一个 Runtime::collect 收出来的（一处实现）：两遍收的是同一批骨、逐骨一条判据都没有，
    //   所以"这一遍收哪些骨"不可能是两份答案 —— 给骨头分类这件事因此没有地方可写。
    const std::vector<ModelEvaluation>& poses_before_write_back() const { return before_write_back_; }
    const std::vector<EvalWarning>& warnings() const { return warnings_; }
    void add_warning(const std::string& code, const std::string& message);

    bool physics_advanced() const { return stepper_ != nullptr; }
    int substeps() const { return substeps_; }
    double step_seconds() const;
    const std::string& profile_name() const { return profile_; }

private:
    FrameIndex resolve_start_frame(FrameIndex frame);

    //: 采样器按模型缓存一份：**构造它要在每条轨上逐骨名线性查一遍**（实测 +3.4 s / 7192 帧），
    //: 而它手里同时拿着键索引 —— 两者都只取决于「这一个模型 + 这一份动作」，所以它们一起活过帧循环。
    //: 为什么缓存上还要挂一份快照：它跨帧存活，而输入（骨名序列、形态名序列、三类轨名、每条轨的键表身份）
    //: 在两次 evaluate() 之间可能被改写（会话里的编辑、加载另一份动作、测试注入）。
    //: 快照装的就是**采样器构造函数读到的全部东西**（见 motion_sampler.cpp 的构造函数）；
    //: 逐项相同 ⇒ 查表结果与键索引逐位一样，只要有一项不同就重建（重建 = 今天每帧都在付的那一笔）。
    struct SamplerCache {
        explicit SamplerCache(const ModelInstance& instance);

        MotionSampler sampler;
        const ModelInstance* instance = nullptr;
        std::vector<std::string> names;   // 骨名 + 形态名 + 三类轨名（固定顺序，见 collect_sampler_names）
        std::vector<std::pair<const void*, std::size_t>> key_tables;   // 每条轨的键表：身份 + 条数

        void snapshot(const ModelInstance& instance);
        bool matches(const ModelInstance& instance) const;
    };
    MotionSampler& sampler_for(std::size_t model_index, const ModelInstance& instance);
    std::vector<std::unique_ptr<SamplerCache>> samplers_;

    PhysicsStepper* stepper_ = nullptr;
    int substeps_ = 1;
    double step_seconds_ = kStepSecondsAuto;   // 交进来的那一个（kStepSecondsAuto = 自己按整数帧时间基算）
    std::string profile_;
    FrameIndex start_frame_ = kStartFrameAuto;
    bool start_frame_explicit_ = false;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;              // 物理写回**之后**那一遍（画的人读的）
    std::vector<ModelEvaluation> before_write_back_;    // 物理写回**之前**那一遍（编辑读的，见上面那个访问器）
    // bind 逆必须是资产的静置姿态（saba 的 m_inverseInit 只在建模时算一次、之后不变）。
    std::vector<std::vector<Vec3>> bind_origins_;
};

}  // namespace mmdm
