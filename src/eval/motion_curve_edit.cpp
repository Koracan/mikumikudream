#include "eval/motion_edit.h"

#include <cstddef>
#include <string>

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

std::string joined_names(const char *const *names, std::size_t count, const char *separator) {
    std::string out;
    for (std::size_t channel = 0; channel < count; channel++) {
        if (channel != 0)
            out += separator;
        out += names[channel];
    }
    return out;
}

template <class Channel>
bool channel_from_name(const char *const *names, std::size_t count, const std::string &name, Channel *out) {
    for (std::size_t channel = 0; channel < count; channel++) {
        if (name != names[channel])
            continue;
        if (out != nullptr)
            *out = static_cast<Channel>(channel);
        return true;
    }
    return false;
}

}

const char *bone_curve_channel_name(BoneCurveChannel channel) {
    return kBoneChannelNames[static_cast<std::size_t>(channel)];
}

bool bone_curve_channel_from_name(const std::string &name, BoneCurveChannel *out) {
    return channel_from_name(kBoneChannelNames, kBoneCurveChannelCount, name, out);
}

const char *camera_curve_channel_name(CameraCurveChannel channel) {
    return kCameraChannelNames[static_cast<std::size_t>(channel)];
}

bool camera_curve_channel_from_name(const std::string &name, CameraCurveChannel *out) {
    return channel_from_name(kCameraChannelNames, kCameraCurveChannelCount, name, out);
}

std::string bone_curve_channel_names(const char *separator) {
    return joined_names(kBoneChannelNames, kBoneCurveChannelCount, separator);
}

std::string camera_curve_channel_names(const char *separator) {
    return joined_names(kCameraChannelNames, kCameraCurveChannelCount, separator);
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
