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
    int file_record = -1;
    std::int64_t order = 0;
};

struct BoneKeyGroup {
    std::string name;
    std::vector<DraftBoneKey> keys;
};

constexpr std::int64_t kAppendedOrder = std::int64_t(1) << 40;
constexpr std::int64_t kGroupedOrderBase = std::int64_t(1) << 41;

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey> &keys, FrameIndex frame);

struct DraftMorphKey {
    io::VmdMorphKey key;
    int file_record = -1;
};

struct VmdDraft {
    std::string model_name;
    std::vector<std::uint8_t> raw_model_name_field;
    std::vector<BoneKeyGroup> bone_groups;
    std::vector<DraftMorphKey> morph_keys;
    std::vector<io::VmdCameraKey> camera_keys;
    std::map<FrameIndex, std::vector<std::pair<std::string, bool>>> ik_frames;

    io::VmdFile to_vmd_file() const;
};

io::VmdBezier to_vmd_curve(const InterpolationCurve &curve);

//   一块镜头键落字节只有这一处拼法：写一份动作的镜头轨与只导镜头轨那一道门读的是同一个它。
io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe &keyframe);

constexpr std::size_t kCurveChannelCount = 4;
using KeyCurveBytes = std::array<std::uint8_t, 4>;
using KeyCurves = std::array<KeyCurveBytes, kCurveChannelCount>;

constexpr KeyCurves kDefaultInsertedKeyCurves = {
    {{20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}}};

constexpr std::size_t kNoInsertedCurveSource = static_cast<std::size_t>(-1);

template <typename FrameAt, typename CurvesAt>
KeyCurves inserted_key_curves(std::size_t count, FrameIndex frame, FrameAt frame_at, CurvesAt curves_at) {
    std::size_t source = kNoInsertedCurveSource;
    for (std::size_t i = 0; i < count; i++) {
        const FrameIndex at = frame_at(i);
        if (at > frame && (source == kNoInsertedCurveSource || at < frame_at(source)))
            source = i;
    }
    if (source == kNoInsertedCurveSource) {
        for (std::size_t i = 0; i < count; i++) {
            const FrameIndex at = frame_at(i);
            if (at < frame && (source == kNoInsertedCurveSource || at > frame_at(source)))
                source = i;
        }
    }
    if (source == kNoInsertedCurveSource)
        return kDefaultInsertedKeyCurves;
    return curves_at(source);
}

KeyCurves curves_of_key(const io::VmdBoneKey &key);
void set_curves(io::VmdBoneKey &key, const KeyCurves &curves);
KeyCurves curves_of_key(const BoneKeyframe &key);
void set_curves(BoneKeyframe &key, const KeyCurves &curves);

enum class UnkeyedPlacement {
    Grouped,
    Anchored,
};

VmdDraft draft_from_motion(const ModelInstance &model, const Motion &camera_motion,
                           UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);

struct MotionReproduction {
    bool ok = false;
    std::string error;
    std::vector<std::string> warnings;
    std::vector<std::uint8_t> bytes;
    bool matches_source = false;
    std::size_t first_difference = 0;
};

MotionReproduction reproduce_motion(const ModelInstance &model, const Motion &camera_motion,
                                    const std::vector<std::uint8_t> &source_bytes,
                                    UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);
MotionReproduction reproduce_motion(const VmdDraft &draft, const std::vector<std::uint8_t> &source_bytes);

std::size_t first_difference(const std::vector<std::uint8_t> &a, const std::vector<std::uint8_t> &b);

}
