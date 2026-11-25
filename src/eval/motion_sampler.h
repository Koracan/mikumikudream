#pragma once

#include "core/model_asset.h"
#include "core/camera.h"
#include "core/gesture_override.h"
#include "core/math.h"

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

struct SampledIk {
    std::vector<char> enabled;

    void resize(const ModelAsset &asset) { enabled.assign(asset.skeleton.bones.size(), 1); }
};

struct SampledMotion {
    std::vector<SampledBoneMotion> bones;
    std::vector<float> morph_weights;
    SampledIk ik;

    void resize(const ModelAsset &asset) {
        bones.assign(asset.skeleton.bones.size(), SampledBoneMotion{});
        morph_weights.assign(asset.morphs.size(), 0.0f);
        ik.resize(asset);
    }
};

bool ik_switch_on(const SampledIk &switches, BoneIndex ik_bone);

//   The IK switches alone: the one cell an answer about "does the model's own IK drive this bone" reads, filled from
//   the IK tracks without sampling a bone or a morph.
void ik_switches_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, SampledIk &out);

//   One IK track's switch at one frame; a track with no key at all says on, which is what a motion that never wrote that
//   switch means.
bool ik_switch_at(const IkTrackValue &track, FrameIndex frame);

//   One morph track's weight at one frame, off that track's own keys: the whole-pose sample and a writer that has to
//   name the weight of a frame read the same curve here.
float morph_weight_at(const MorphTrackValue &track, FrameIndex frame);

// 非骨控制器的值：与骨键同义（相对捕获位置 rest 的偏移，活在父骨的空间里）。
struct SampledController {
    bool has_keys = false;
    Vec3 offset;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

// 按名字找一条控制器轨道（找不到 = nullptr）。这个名字是不是一根骨不在这里判。
const ControllerTrackValue *find_controller_track(const MotionValue &motion, const std::string &name);

// 这一帧控制器的值：读这条键自己的四条曲线（与骨采样同一处映射，也读同一份候选），平移逐通道线性、旋转 slerp，
// 两头取最近的那个键。轨道在、键一个都没有 = has_keys false 与零偏移。False = 动作里没有这条轨道。
bool sample_controller_track(const MotionValue &motion, const std::string &name, FrameIndex frame,
                             SampledController *out, const GestureOverrideCurve *candidate = nullptr);

struct ControllerWorld {
    Vec3 position;
    Quat rotation;
};

// 解到世界：捕获位置与父骨这一帧的世界变换都由调用方给（捕获骨空 = 单位阵）。
ControllerWorld controller_in_world(const Vec3 &rest, const SampledController &value, const Mat4 &parent_world);

class MotionSampler {
  public:
    //   The two things one sampling call reads: the asset the bone and morph names land on, and the motion value
    //   the keys come from. Both are borrowed, so the caller keeps them where the sampler can read them.
    MotionSampler(const ModelAsset &asset, const MotionValue &motion);

    //   The whole pose: every track the motion carries is sampled.
    void sample(FrameIndex frame, SampledMotion &out) const;

    //   One bone: only the track that carries that bone is sampled.
    SampledBoneMotion bone_at(FrameIndex frame, BoneIndex bone) const;

    //   The curves one candidate key gives, taken as a copy for the samples this sampler hands out. It is not part of
    //   what a sampler is built from, so a candidate that moves reads through the sampler the beat already has.
    void hold_curves(const GestureOverrideCurve &curves) { curves_ = curves; }

    //   The candidate curve one row's key gives, or nothing: the one judge of which draft belongs to which name, so a
    //   bone's sample and a controller's ask the same cell.
    const GestureOverrideCurve *curves_of(const std::string &name) const {
        return curves_.holds() && !curves_.on_camera && curves_.bone == name ? &curves_ : nullptr;
    }

  private:
    const ModelAsset &asset_;
    const MotionValue &motion_;
    GestureOverrideCurve curves_;
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
};

struct SampledCamera {
    bool has_keys = false;
    CameraParameters camera;
};

//   The camera key pair's own six curves, with the channels a candidate key gives put in their place.
SampledCamera sample_camera(const PersistentKeyMap<CameraKeyframe> &keys, FrameIndex frame,
                            const GestureOverrideCurve *curves = nullptr);

}
