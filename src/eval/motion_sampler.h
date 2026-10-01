//           世界矩阵反解成局部旋转后，用「右键曲线 + slerp」复现的误差**小到可忽略**，而「左键曲线 + slerp」
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <cstddef>
#include <vector>

namespace mmdm {

float vmd_bezier_eval_x(const InterpolationCurve& curve, float t);
float vmd_bezier_eval_y(const InterpolationCurve& curve, float t);
float vmd_bezier_find_x(const InterpolationCurve& curve, float time);
float vmd_bezier_eval(const InterpolationCurve& curve, float time);

struct SampledBoneMotion {
    bool has_keys = false;
    Vec3 translate;   // 动画平移（VMD 原值，MMD 坐标与单位）
    Quat rotate;      // 动画旋转（VMD 原值）
};

struct SampledMotion {
    std::vector<SampledBoneMotion> bones;   // 与 skeleton.bones 对齐
    std::vector<float> morph_weights;       // 与 model.morphs 对齐，默认 0
    std::vector<char> ik_enabled;           // 与 skeleton.bones 对齐，默认 1

    void resize(const ModelInstance& model) {
        bones.assign(model.skeleton.bones.size(), SampledBoneMotion{});
        morph_weights.assign(model.morphs.size(), 0.0f);
        ik_enabled.assign(model.skeleton.bones.size(), 1);
    }
};

// 越界下标 = false（调用方不该拿越界的骨来问，但这里也不许越界读）。
bool ik_switch_on(const SampledMotion& sampled, BoneIndex ik_bone);

struct MotionMatchStats {
    std::size_t bone_tracks = 0;
    std::size_t bone_tracks_unmatched = 0;
    std::size_t ik_tracks = 0;
    std::size_t ik_tracks_unmatched = 0;
    std::size_t morph_tracks = 0;
    std::size_t morph_tracks_unmatched = 0;
    std::size_t driven_bones = 0;   // 真正会被动画键驱动的骨骼数
};

class MotionSampler {
public:
    explicit MotionSampler(const ModelInstance& model);

    void sample(FrameIndex frame, SampledMotion& out) const;

    const MotionMatchStats& stats() const { return stats_; }
    const ModelInstance& model() const { return model_; }

private:
    const ModelInstance& model_;
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
    std::vector<int> ik_track_bone_;
    MotionMatchStats stats_;
};


struct SampledCamera {
    bool has_keys = false;        // false = 这份动作里一个相机键都没有（调用方必须自己处理，别当成默认相机）
    CameraParameters camera;      // 逐帧的 MMD 语义参数（含派生的 eye）
};

SampledCamera sample_camera(const std::vector<CameraKeyframe>& keys, FrameIndex frame);

}  // namespace mmdm
