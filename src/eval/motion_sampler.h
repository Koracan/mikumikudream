//           世界矩阵反解成局部旋转后，用「右键曲线 + slerp」复现的误差**小到可忽略**，而「左键曲线 + slerp」
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <cstddef>
#include <cstdint>
#include <utility>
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

//: 一条轨的键索引：按「（帧号，键在文件里的下标）」升序排好的表。
//:
//: 为什么它等价于把这条轨全扫一遍（逐位等价，不是「差不多」）：全扫那三条取值规则各落在表的
//: **一个**位置上 ——
//:   * 首键 = 帧号最小的键、同帧取**最先**遇到的那一个        → 表头；
//:   * 左端 = 帧号 <= 目标的键里帧号最大的、同帧取**最后**一个 → 「帧号 <= 目标」这一段（表的前缀）的最后一个；
//:   * 右端 = 帧号 >  目标的键里帧号最小的、同帧取**最先**一个 → 后缀的第一个。
//: 而 pair 的次序先比帧号、再比下标，于是「同帧重复键的取舍」由**数据**钉死，与排序算法是否稳定无关
//: （排序结果唯一：帧号相同的两条键按键下标定序）。取到的下标因此与全扫完全相同。
//: 为什么还需要 table：它是「这张表属于哪一份键表」的记号。调用方若在采样器活着的时候换了键表
//: （会话里的编辑），sample() 会退回到全扫那一段 —— 那是护栏，不是承重路径（见 MotionSampler::sample）。
struct TrackKeyIndex {
    const void* table = nullptr;
    std::vector<std::pair<FrameIndex, std::uint32_t>> ordered;
};

class MotionSampler {
public:
    explicit MotionSampler(const ModelInstance& model);

    // 采样器是**照着某一份动作**建的：它在构造时把「轨 -> 骨/形态」的换算与每条轨的键索引都定下来。
    // 动作的轨表或键表在采样器活着的时候被改写（加键、删键、换轨）⇒ 必须重建采样器，
    // 否则这张表回答的还是旧键表的下标（sample() 会认出来并退回全扫，代价是那一帧变慢，值不会错）。
    void sample(FrameIndex frame, SampledMotion& out) const;

    const MotionMatchStats& stats() const { return stats_; }
    const ModelInstance& model() const { return model_; }

private:
    const ModelInstance& model_;
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
    std::vector<int> ik_track_bone_;
    std::vector<TrackKeyIndex> bone_track_index_;
    std::vector<TrackKeyIndex> morph_track_index_;
    std::vector<TrackKeyIndex> ik_track_index_;
    MotionMatchStats stats_;
};


struct SampledCamera {
    bool has_keys = false;        // false = 这份动作里一个相机键都没有（调用方必须自己处理，别当成默认相机）
    CameraParameters camera;      // 逐帧的 MMD 语义参数（含派生的 eye）
};

SampledCamera sample_camera(const std::vector<CameraKeyframe>& keys, FrameIndex frame);

}  // namespace mmdm
