#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

namespace mmdm {

float vmd_bezier_eval_x(const InterpolationCurve &curve, float t);
float vmd_bezier_eval_y(const InterpolationCurve &curve, float t);
float vmd_bezier_find_x(const InterpolationCurve &curve, float time);
float vmd_bezier_eval(const InterpolationCurve &curve, float time);

struct SampledBoneMotion {
    bool has_keys = false;
    Vec3 translate;
    Quat rotate;
};

struct SampledMotion {
    std::vector<SampledBoneMotion> bones;
    std::vector<float> morph_weights;
    std::vector<char> ik_enabled;

    void resize(const ModelInstance &model) {
        bones.assign(model.skeleton.bones.size(), SampledBoneMotion{});
        morph_weights.assign(model.morphs.size(), 0.0f);
        ik_enabled.assign(model.skeleton.bones.size(), 1);
    }
};

bool ik_switch_on(const SampledMotion &sampled, BoneIndex ik_bone);

struct MotionMatchStats {
    std::size_t bone_tracks = 0;
    std::size_t bone_tracks_unmatched = 0;
    std::size_t ik_tracks = 0;
    std::size_t ik_tracks_unmatched = 0;
    std::size_t morph_tracks = 0;
    std::size_t morph_tracks_unmatched = 0;
    std::size_t driven_bones = 0;
};

// 曲线归属表跟着键表身份走：键表换了旧表要作废，否则回答的是旧键表的下标。

struct TrackKeyIndex {
    const void *table = nullptr;
    std::vector<std::pair<FrameIndex, std::uint32_t>> ordered;
};

class MotionSampler {
  public:
    explicit MotionSampler(const ModelInstance &model);

    void sample(FrameIndex frame, SampledMotion &out) const;

    const MotionMatchStats &stats() const { return stats_; }
    const ModelInstance &model() const { return model_; }

  private:
    const ModelInstance &model_;
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
    std::vector<int> ik_track_bone_;
    std::vector<TrackKeyIndex> bone_track_index_;
    std::vector<TrackKeyIndex> morph_track_index_;
    std::vector<TrackKeyIndex> ik_track_index_;
    MotionMatchStats stats_;
};

struct SampledCamera {
    bool has_keys = false;
    CameraParameters camera;
};

SampledCamera sample_camera(const std::vector<CameraKeyframe> &keys, FrameIndex frame);

}
