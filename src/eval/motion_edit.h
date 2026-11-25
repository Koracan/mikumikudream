// 故意不判 pose.rotate != pose.anim_rotate（没有表示枠记录的骨默认 1=开）。

#pragma once

#include "core/model_asset.h"
#include "eval/ik_chains.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct SampledIk;
struct SampledMotion;
class MotionSampler;
struct MorphKeyEdit;
struct MorphKeyRestore;

// 一条通道一条曲线。骨骼键四条（平移 x/y/z、旋转），相机键六条（注视点 x/y/z、旋转、距离、视场）；
// 形态键没有插值，不在这里。两条闭集各一份，参数表、写入点与拒绝都读同一份。
enum class BoneCurveChannel { TranslationX, TranslationY, TranslationZ, Rotation };
enum class CameraCurveChannel { LookAtX, LookAtY, LookAtZ, Rotation, Distance, Fov };

constexpr std::size_t kBoneCurveChannelCount = 4;
constexpr std::size_t kCameraCurveChannelCount = 6;

const char *bone_curve_channel_name(BoneCurveChannel channel);
const char *camera_curve_channel_name(CameraCurveChannel channel);
bool camera_curve_channel_from_name(const std::string &name, CameraCurveChannel *out);
std::string bone_curve_channel_names(const char *separator = ",");
std::string camera_curve_channel_names(const char *separator = ",");

// 通道与它那条曲线的那一格只有这一处映射：读键、写键与 data 声明都从这里取。
InterpolationCurve &bone_curve_of(BoneKeyframe &key, BoneCurveChannel channel);
const InterpolationCurve &bone_curve_of(const BoneKeyframe &key, BoneCurveChannel channel);
InterpolationCurve &camera_curve_of(CameraKeyframe &key, CameraCurveChannel channel);
const InterpolationCurve &camera_curve_of(const CameraKeyframe &key, CameraCurveChannel channel);

enum class ControllerKind { Missing = 0, Bone, Controller };
const char *controller_kind_name(ControllerKind kind);

struct ControllerPlace {
    ControllerKind kind = ControllerKind::Missing;
    // Bone 时是那根骨的下标；其他时候是 -1。
    BoneIndex bone = -1;
};

//   「这个名字是不是一根骨」只有这一处判定：名字同时是一根形变骨时值住在骨键里；否则它是计划认得的那个
//   非骨控制器（值住在它自己那份控制器轨道里，没写过就是零偏移），两处都问到就是 Missing。每一个按名字读写
//   一根键的地方都从这里问，因为「这个名字说的是哪一种主语」不能有第二份答案。
ControllerPlace locate_controller(const DeformSkeleton &skeleton, const PlannedControllers &planned,
                                  const std::string &name);

struct ControllerReading {
    ControllerPlace place;
    // 这一帧有没有这个控制器自己的键（「这一帧由控制器驱动」就是它）。
    bool has_key = false;
    // 住处的值：骨型是那根骨键的平移（VMD 同义，相对静置），非骨是相对 rest 的偏移（父骨空间）。
    Vec3 value;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    // 名字是骨、动作里又有一条同名的控制器轨道：两处来源。读的是骨键那一份，这里把它说出来。
    bool shadowed = false;
    std::string parent_bone;
    Vec3 rest;
};

//   Where this name stands, and the value it holds there. A caller that already samples this model hands that
//   sampler over instead of paying for a second one; the sample is the same bytes either way.
ControllerReading read_controller_value(const ModelAsset &asset, const MotionValue &motion,
                                        const PlannedControllers &planned, const std::string &name, FrameIndex frame,
                                        const MotionSampler *sampler = nullptr);

// 撤销那一笔落成的对象：一条控制器轨道在不在，以及这一帧有没有键。
struct ControllerKeyRestore {
    std::size_t model = 0;
    std::string name;
    bool track_present = false;
    // < 0 = 这一笔只说了轨道的存在，不碰任何键。
    FrameIndex frame = -1;
    bool record_present = false;
    BoneKeyframe record;
    // 轨道要重新出现时它带着的那一份键（丢掉一整条轨道的那一笔用它）。
    std::vector<BoneKeyframe> keys;
};

//   One action in, one action out: the restore of a controller track landed on the motion it names.
//   A refusal hands the same motion back and says why in ok/error.
MotionValue motion_with_controller_restore(const MotionValue &motion, const ControllerKeyRestore &restore, bool *ok,
                                           std::string &error);

//   \u6a21\u578b\u81ea\u5e26 IK \u7684\u5f00\u5173\uff08Motion::ik_tracks\uff09\uff1a\u4e00\u6b21\u8bfb\u3001\u4e00\u6b21\u5199\uff0c\u90fd\u662f\u8fd9\u4e00\u4efd\u3002
struct IkSwitchReading {
    bool bone_found = false;
    bool is_ik_bone = false;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = false;
    bool enabled = true;
};

IkSwitchReading read_ik_switch(const ModelAsset &asset, const MotionValue &motion, const std::string &bone,
                               FrameIndex frame);

// 这一帧这条骨上的旋转键会被哪一条模型自带 IK 盖掉（写入者守门用的是同一处判定）；-1 = 没有。
BoneIndex ik_bone_driving(const DeformSkeleton &skeleton, const SampledIk &switches, BoneIndex bone);

//   The same answer for one bone of one motion at one frame, read off the skeleton's own link index and that motion's
//   switches: a call about a single bone asks about that bone's links instead of filling a switch table for every bone.
BoneIndex ik_bone_driving_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, BoneIndex bone);

constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4 &q);

}
