//   * 键的**扁平记录顺序**由读侧给的 file_record 决定（core/scene.h 的 BoneKeyframe::file_record）；
#pragma once

#include "core/scene.h"
#include "io/vmd_file.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct DraftBoneKey {
    io::VmdBoneKey key;
    int file_record = -1;    // 源文件骨段里的记录下标（-1 = 本算子新插的键 / 读侧没给出）
    std::int64_t order = 0;  // 扁平顺序的排序键（to_vmd_file 按它 stable_sort）
};

struct BoneKeyGroup {
    std::string name;
    std::vector<DraftBoneKey> keys;
};

// 反而要把顺序交给运气；继承则让「同一个邻域里的新键」全部相等，由 to_vmd_file 的 stable_sort 兜住
// —— 组内顺序 = 插入顺序 = 帧号顺序（这正是要的）。
// 分组顺序（见 draft_from_motion 的兜底），继承同样把新键留在它那条轨的邻域里。
constexpr std::int64_t kAppendedOrder = std::int64_t(1) << 40;        // 这条轨一个源键都没有
constexpr std::int64_t kGroupedOrderBase = std::int64_t(1) << 41;     // 读侧没给出记录下标时的兜底顺序

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey>& keys, FrameIndex frame);

struct DraftMorphKey {
    io::VmdMorphKey key;
    int file_record = -1;
};

struct VmdDraft {
    std::string model_name;
    std::vector<std::uint8_t> raw_model_name_field;   // 票 25：模型名字段的原字节（NUL 之后的残串装不下）
    std::vector<BoneKeyGroup> bone_groups;
    std::vector<DraftMorphKey> morph_keys;
    std::vector<io::VmdCameraKey> camera_keys;
    std::map<FrameIndex, std::vector<std::pair<std::string, bool>>> ik_frames;   // 逐帧的 IK 开关实体

    io::VmdFile to_vmd_file() const;
};

io::VmdBezier to_vmd_curve(const InterpolationCurve& curve);

// core::BoneKeyframe 的 ix/iy/iz/irotation 是同一份约定）。为什么这里按**字节**而不是按某一侧的键类型走：
constexpr std::size_t kCurveChannelCount = 4;    // X, Y, Z, R
using KeyCurveBytes = std::array<std::uint8_t, 4>;
using KeyCurves = std::array<KeyCurveBytes, kCurveChannelCount>;

// 为什么不直接靠 io::VmdBezier{} / InterpolationCurve{} 的成员初值：那两个初值是**类型**的默认值
constexpr KeyCurves kDefaultInsertedKeyCurves = {{
    {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}}};

constexpr std::size_t kNoInsertedCurveSource = static_cast<std::size_t>(-1);

// 为什么右邻优先：eval/motion_sampler.h 的「插值曲线归属」—— VMD 的插值曲线属于区间的**右端点**，
//   motion_edit.cpp 的 fill_inserted_curves）都只调它，改完**两边各自的用例都必须跟着红**。
template <typename FrameAt, typename CurvesAt>
KeyCurves inserted_key_curves(std::size_t count, FrameIndex frame, FrameAt frame_at, CurvesAt curves_at) {
    std::size_t source = kNoInsertedCurveSource;
    for (std::size_t i = 0; i < count; i++) {
        const FrameIndex at = frame_at(i);
        if (at > frame && (source == kNoInsertedCurveSource || at < frame_at(source))) source = i;
    }
    if (source == kNoInsertedCurveSource) {
        for (std::size_t i = 0; i < count; i++) {
            const FrameIndex at = frame_at(i);
            if (at < frame && (source == kNoInsertedCurveSource || at > frame_at(source))) source = i;
        }
    }
    if (source == kNoInsertedCurveSource) return kDefaultInsertedKeyCurves;
    return curves_at(source);
}

KeyCurves curves_of_key(const io::VmdBoneKey& key);
void set_curves(io::VmdBoneKey& key, const KeyCurves& curves);
KeyCurves curves_of_key(const BoneKeyframe& key);
void set_curves(BoneKeyframe& key, const KeyCurves& curves);

enum class UnkeyedPlacement {
    Grouped,    // 票 23/25 的旧行为：按轨道分组 + kGroupedOrderBase++（collapse 用它）
    Anchored,   // 票 32 的编辑算子：file_record < 0 的键按同轨「按帧号」的邻居槽位摆
};

VmdDraft draft_from_motion(const ModelInstance& model, const Motion& camera_motion,
                           UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);

struct MotionReproduction {
    bool ok = false;                          // 编码本身成功了吗（false 时 error 非空）
    std::string error;
    std::vector<std::string> warnings;        // io::write_vmd_bytes 的警告（调用方自己加前缀）
    std::vector<std::uint8_t> bytes;          // 重编码的产物
    bool matches_source = false;              // bytes == source_bytes
    std::size_t first_difference = 0;         // 与 source_bytes 的第一处不同（相等时 = 公共长度）
};

MotionReproduction reproduce_motion(const ModelInstance& model, const Motion& camera_motion,
                                    const std::vector<std::uint8_t>& source_bytes,
                                    UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);
MotionReproduction reproduce_motion(const VmdDraft& draft, const std::vector<std::uint8_t>& source_bytes);

std::size_t first_difference(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b);

}  // namespace mmdm
