module;

#include <cstddef>
#include <iterator>
#include <string>
#include <vector>
#include <string_view>
#include <utility>

module mmdm.motion;

import mmdm.types;

namespace mmdm {
namespace {

// 通道名就是 VMD 那几条通道，顺序与插值块里的通道顺序一致；两条闭集各一份，enum 的下标就是这里的下标。
constexpr const char *kBoneChannelNames[kBoneCurveChannelCount] = {"translation_x", "translation_y", "translation_z",
                                                                   "rotation"};
constexpr const char *kCameraChannelNames[kCameraCurveChannelCount] = {"look_at_x", "look_at_y", "look_at_z",
                                                                       "rotation",  "distance",  "fov"};

constexpr InterpolationCurve BoneKeyframe::*kBoneChannelFields[kBoneCurveChannelCount] = {
    &BoneKeyframe::ix, &BoneKeyframe::iy, &BoneKeyframe::iz, &BoneKeyframe::irotation};
constexpr InterpolationCurve CameraKeyframe::*kCameraChannelFields[kCameraCurveChannelCount] = {
    &CameraKeyframe::ix,        &CameraKeyframe::iy,        &CameraKeyframe::iz,
    &CameraKeyframe::irotation, &CameraKeyframe::idistance, &CameraKeyframe::ifov};

}

const char *bone_curve_channel_name(BoneCurveChannel channel) {
    return kBoneChannelNames[static_cast<std::size_t>(channel)];
}

const char *camera_curve_channel_name(CameraCurveChannel channel) {
    return kCameraChannelNames[static_cast<std::size_t>(channel)];
}

std::vector<std::string> bone_curve_channel_names() {
    return {std::begin(kBoneChannelNames), std::end(kBoneChannelNames)};
}

std::vector<std::string> camera_curve_channel_names() {
    return {std::begin(kCameraChannelNames), std::end(kCameraChannelNames)};
}

InterpolationCurve &bone_curve_of(BoneKeyframe &key, BoneCurveChannel channel) {
    return key.*kBoneChannelFields[static_cast<std::size_t>(channel)];
}

const InterpolationCurve &bone_curve_of(const BoneKeyframe &key, BoneCurveChannel channel) {
    return key.*kBoneChannelFields[static_cast<std::size_t>(channel)];
}

InterpolationCurve &camera_curve_of(CameraKeyframe &key, CameraCurveChannel channel) {
    return key.*kCameraChannelFields[static_cast<std::size_t>(channel)];
}

const InterpolationCurve &camera_curve_of(const CameraKeyframe &key, CameraCurveChannel channel) {
    return key.*kCameraChannelFields[static_cast<std::size_t>(channel)];
}

}
