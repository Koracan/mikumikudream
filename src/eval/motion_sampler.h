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
        bones.assign(model.skeleton().bones.size(), SampledBoneMotion{});
        morph_weights.assign(model.morphs().size(), 0.0f);
        ik_enabled.assign(model.skeleton().bones.size(), 1);
    }
};

bool ik_switch_on(const SampledMotion &sampled, BoneIndex ik_bone);

// 非骨控制器的值：与骨键同义（相对捕获位置 rest 的偏移，活在父骨的空间里）。
struct SampledController {
    bool has_keys = false;
    Vec3 offset;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

// 按名字找一条控制器轨道（找不到 = nullptr）。这个名字是不是一根骨不在这里判。
const ControllerTrack *find_controller_track(const Motion &motion, const std::string &name);

// 这一帧控制器的值：最近的一对键之间线性插值（位置线性、旋转 slerp），两头取最近的那个键。
// 轨道在、键一个都没有 = has_keys false 与零偏移。False = 动作里没有这条轨道。
bool sample_controller_track(const Motion &motion, const std::string &name, FrameIndex frame, SampledController *out);

struct ControllerWorld {
    Vec3 position;
    Quat rotation;
};

// 解到世界：父骨这一帧的世界变换由调用方给（parent_bone 空 = 单位阵）。
ControllerWorld controller_in_world(const ControllerTrack &track, const SampledController &value,
                                    const Mat4 &parent_world);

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
