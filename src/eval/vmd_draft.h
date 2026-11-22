#pragma once

#include "core/edit_values.h"
#include "io/vmd_file.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

//   The record stream one motion value writes: one list per class, each already in the value's own order (frame
//   ascending, and the records of one frame in the order the value carries them), so the writer adds no order of
//   its own and an edit history cannot reach the bytes.
struct VmdDraft {
    std::string model_name;
    std::vector<io::VmdBoneKey> bone_keys;
    std::vector<io::VmdMorphKey> morph_keys;
    std::vector<io::VmdCameraKey> camera_keys;
    std::map<FrameIndex, std::vector<std::pair<std::string, bool>>> ik_frames;

    io::VmdFile to_vmd_file() const;
};

io::VmdBezier to_vmd_curve(const InterpolationCurve &curve);

//   一块镜头键落字节只有这一处拼法：写一份动作的镜头轨与只导镜头轨那一道门读的是同一个它。
io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe &keyframe, const Vec3 &hint);

//   A track's keys as VMD records: each key's euler is decomposed against the one before it, so the numbers keep the
//   branch they were read from instead of jumping when a turn crosses a half-turn.
std::vector<io::VmdCameraKey> camera_keys_as_vmd(const std::vector<CameraKeyframe> &camera_keys);

constexpr std::size_t kCurveChannelCount = 4;
using KeyCurveBytes = std::array<std::uint8_t, 4>;
using KeyCurves = std::array<KeyCurveBytes, kCurveChannelCount>;

constexpr KeyCurves kDefaultInsertedKeyCurves = {
    {{20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}}};

KeyCurves curves_of_key(const io::VmdBoneKey &key);
void set_curves(io::VmdBoneKey &key, const KeyCurves &curves);
KeyCurves curves_of_key(const BoneKeyframe &key);
void set_curves(BoneKeyframe &key, const KeyCurves &curves);

//   One motion value, the name the file carries for the model it moves, and the camera track that rides along in
//   the same file: everything the record stream is a function of.
VmdDraft draft_from_motion(const MotionValue &motion, const std::string &model_name,
                           const std::vector<CameraKeyframe> &camera_keys);

struct MotionReproduction {
    bool ok = false;
    std::string error;
    std::vector<std::string> warnings;
    std::vector<std::uint8_t> bytes;
    bool matches_source = false;
    std::size_t first_difference = 0;
};

MotionReproduction reproduce_motion(const MotionValue &motion, const std::string &model_name,
                                    const std::vector<CameraKeyframe> &camera_keys,
                                    const std::vector<std::uint8_t> &source_bytes);
MotionReproduction reproduce_motion(const VmdDraft &draft, const std::vector<std::uint8_t> &source_bytes);

std::size_t first_difference(const std::vector<std::uint8_t> &a, const std::vector<std::uint8_t> &b);

}
