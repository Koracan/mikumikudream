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
    explicit SkeletonEvaluator(PhysicsStepper* stepper = nullptr, int substeps = 1,
                               std::string profile_name = std::string(),
                               double step_seconds = kStepSecondsAuto);

    static constexpr FrameIndex kStartFrameAuto = -1;

    void set_start_frame(FrameIndex frame);
    FrameIndex start_frame() const { return start_frame_; }
    bool start_frame_explicit() const { return start_frame_explicit_; }

    void evaluate(Scene& scene, FrameIndex frame);

    void republish_after_physics(Scene& scene, FrameIndex frame);

    void skin(const Scene& scene, std::size_t model_index);

    const std::vector<ModelEvaluation>& results() const { return results_; }
    const std::vector<ModelEvaluation>& poses_before_write_back() const { return before_write_back_; }
    const std::vector<EvalWarning>& warnings() const { return warnings_; }
    void add_warning(const std::string& code, const std::string& message);

    bool physics_advanced() const { return stepper_ != nullptr; }
    int substeps() const { return substeps_; }
    double step_seconds() const;
    const std::string& profile_name() const { return profile_; }

private:
    FrameIndex resolve_start_frame(FrameIndex frame);

    struct SamplerCache {
        explicit SamplerCache(const ModelInstance& instance);

        MotionSampler sampler;
        const ModelInstance* instance = nullptr;
        std::vector<std::string> names;
        std::vector<std::pair<const void*, std::size_t>> key_tables;

        void snapshot(const ModelInstance& instance);
        bool matches(const ModelInstance& instance) const;
    };
    MotionSampler& sampler_for(std::size_t model_index, const ModelInstance& instance);
    std::vector<std::unique_ptr<SamplerCache>> samplers_;

    PhysicsStepper* stepper_ = nullptr;
    int substeps_ = 1;
    double step_seconds_ = kStepSecondsAuto;
    std::string profile_;
    FrameIndex start_frame_ = kStartFrameAuto;
    bool start_frame_explicit_ = false;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;
    std::vector<ModelEvaluation> before_write_back_;
    std::vector<std::vector<Vec3>> bind_origins_;
};

}
