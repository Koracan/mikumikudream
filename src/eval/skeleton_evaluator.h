#pragma once

#include "core/physics_stepper.h"
#include "core/scene.h"
#include "eval/gesture_override.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <cstddef>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct BonePose {
    Vec3 translate;
    Quat rotate;
    Vec3 anim_translate;
    Quat anim_rotate;
    Quat ik_rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 append_translate;
    Quat append_rotate;
    Mat4 local;
    Mat4 world;
};

struct EvalWarning {
    std::string code;
    std::string message;
};

struct ModelEvaluation {
    std::size_t model_index = 0;
    std::vector<BonePose> bones;
    std::vector<float> morph_weights;
    std::vector<Vec3> skinned_positions;
    std::vector<Vec3> skinned_normals;
};

class SkeletonEvaluator {
  public:
    static constexpr double kStepSecondsAuto = -1.0;
    explicit SkeletonEvaluator(PhysicsStepper *stepper = nullptr, int substeps = 1,
                               std::string profile_name = std::string(), double step_seconds = kStepSecondsAuto);
    ~SkeletonEvaluator();

    static constexpr FrameIndex kStartFrameAuto = -1;

    void set_start_frame(FrameIndex frame);
    FrameIndex start_frame() const { return start_frame_; }
    bool start_frame_explicit() const { return start_frame_explicit_; }

    //   手势覆盖：求值每算一帧都读它（动作之后、IK 与付与之前施加）。它不在求值结果里，也不是编辑数据。
    void set_gesture_override(const GestureOverride &candidate) { gesture_ = candidate; }
    void clear_gesture_override() { gesture_ = GestureOverride{}; }
    const GestureOverride &gesture_override() const { return gesture_; }

    void evaluate(Scene &scene, FrameIndex frame);

    void republish_after_physics(Scene &scene, FrameIndex frame);

    //   The trip that runs after the physics write-back: the physics pose and the pass over the bones
    //   that deform after it, on the state the last evaluation left. It never re-samples the motion,
    //   never runs the FK pass and never steps the physics. False means there is no state of that scene
    //   to run it on (nothing was republished).
    bool republish_the_physics_pass(Scene &scene);

    //   The frame the resident state belongs to (-1 when there is no resident state): the trip
    //   after the physics write-back runs on that state, so it is legal only for that frame.
    FrameIndex resident_frame() const { return resident_frame_; }

    //   What this evaluator has run: the FK pass (the pose work of a whole evaluation), the
    //   physics write-back, and the pass over the bones that deform after the physics.
    long long fk_passes() const { return fk_passes_; }
    long long write_backs() const { return write_backs_; }
    long long after_physics_passes() const { return after_physics_passes_; }

    void skin(const Scene &scene, std::size_t model_index);

    const std::vector<ModelEvaluation> &results() const { return results_; }
    //   求值之后、蒙皮之前的那一半要写这一帧的姿态：控制器那几条约束的链上骨旋转由 src/eval/ik_apply
    //   解出来写回这里，蒙皮与摘要读的就是它（这是这一层唯一的第二个写入口）。
    std::vector<ModelEvaluation> &pose_for_the_ik_half() { return results_; }
    const std::vector<ModelEvaluation> &poses_before_write_back() const { return before_write_back_; }
    const std::vector<EvalWarning> &warnings() const { return warnings_; }
    void add_warning(const std::string &code, const std::string &message);

    bool physics_advanced() const { return stepper_ != nullptr; }
    int substeps() const { return substeps_; }
    double step_seconds() const;
    const std::string &profile_name() const { return profile_; }

  private:
    FrameIndex resolve_start_frame(FrameIndex frame);

    struct SamplerCache {
        explicit SamplerCache(const ModelInstance &instance);

        MotionSampler sampler;
        const ModelInstance *instance = nullptr;
        std::vector<std::string> names;
        std::vector<std::pair<const void *, std::size_t>> key_tables;

        void snapshot(const ModelInstance &instance);
        bool matches(const ModelInstance &instance) const;
    };
    MotionSampler &sampler_for(std::size_t model_index, const ModelInstance &instance);
    std::vector<std::unique_ptr<SamplerCache>> samplers_;

    //   The state the last evaluation left (its per-model runtime). The physics-only pass runs on it.
    struct Resident;
    std::unique_ptr<Resident> resident_;

    PhysicsStepper *stepper_ = nullptr;
    int substeps_ = 1;
    double step_seconds_ = kStepSecondsAuto;
    std::string profile_;
    FrameIndex start_frame_ = kStartFrameAuto;
    bool start_frame_explicit_ = false;
    GestureOverride gesture_;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;
    std::vector<ModelEvaluation> before_write_back_;
    std::vector<std::vector<Vec3>> bind_origins_;
    FrameIndex resident_frame_ = -1;
    long long fk_passes_ = 0;
    long long write_backs_ = 0;
    long long after_physics_passes_ = 0;
};

}
