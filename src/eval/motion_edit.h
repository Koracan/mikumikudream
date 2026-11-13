// 故意不判 pose.rotate != pose.anim_rotate（没有表示枠记录的骨默认 1=开）。

#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/model_asset.h"
#include "eval/ik_takeover.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct SampledMotion;
class MotionSampler;
struct MorphKeyEdit;
struct MorphKeyRestore;

// 一条通道一条曲线：骨骼键的四条（平移 x/y/z、旋转），一次写一条。形态键本来没有插值，不在这一批；
// 相机键的六条也不在这一批。
enum class BoneCurveChannel { TranslationX, TranslationY, TranslationZ, Rotation };

// 通道名的闭集：参数表与写入点读同一份（"写进去的是哪一条"只有这一个来源）。
constexpr const char *kBoneCurveChannelNames = "translation_x,translation_y,translation_z,rotation";
const char *bone_curve_channel_name(BoneCurveChannel channel);
bool bone_curve_channel_from_name(const std::string &name, BoneCurveChannel *out);

enum class ControllerKind { Missing = 0, Bone, Controller };
const char *controller_kind_name(ControllerKind kind);

struct ControllerPlace {
    ControllerKind kind = ControllerKind::Missing;
    // Bone 时是那根骨的下标；其他时候是 -1。
    BoneIndex bone = -1;
    // Controller 时是它在动作的控制器轨列表里的那一格；其他时候是 -1。
    int track = -1;
};

// 「这个名字是不是一根骨」只有这一处判定：名字同时是一根形变骨时值住在骨键里，否则问动作里有没有
// 这一条控制器轨道。两处都问到就是 Missing（不在这份动作里，也不在这份骨架上）。
ControllerPlace locate_controller(const DeformSkeleton &skeleton, const MotionValue &motion, const std::string &name);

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

//   A caller that already samples this model hands that sampler over instead of paying for a second one; the
//   sample is the same bytes either way.
ControllerReading read_controller_value(const ModelAsset &asset, const MotionValue &motion, const std::string &name,
                                        FrameIndex frame, const MotionSampler *sampler = nullptr);

struct ControllerTrackCreate {
    bool ok = false;
    bool refused = false;
    bool created = false;
    std::string message;
    MotionValue motion;
};

// 造一条非骨控制器轨道（零键）：按名字寻址的写入永不创建控制器，创建只有这一条路，走的是生成器。
// 名字空、带换行或带 '=' 的按名拒绝；动作里已有同名轨道按名拒绝（不静默改写别人捕获的那一份）。
ControllerTrackCreate add_controller_track(const MotionValue &motion, const std::string &name,
                                           const std::string &parent_bone, const Vec3 &rest);

// 撤销那一笔落成的对象：一条控制器轨道在不在、捕获在哪个父骨空间里，以及这一帧有没有键。
struct ControllerKeyRestore {
    std::size_t model = 0;
    std::string name;
    bool track_present = false;
    std::string parent_bone;
    Vec3 rest;
    // < 0 = 这一笔只说了轨道的存在与形状，不碰任何键。
    FrameIndex frame = -1;
    bool record_present = false;
    ControllerKeyframe record;
    // 轨道要重新出现时它带着的那一份键（丢掉一整条轨道的那一笔用它）。
    std::vector<ControllerKeyframe> keys;
};

//   One action in, one action out: the restore of a controller track landed on the motion it names.
//   A refusal hands the same motion back and says why in ok/error.
MotionValue the_motion_with_the_controller_restore(const MotionValue &motion, const ControllerKeyRestore &restore,
                                                   bool *ok, std::string &error);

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

// 折叠折掉一条 IK 时写哪几笔，只有这一份：折叠那一帧关掉、区间之后（下一帧）那一帧按源动作恢复。
// 源动作在折叠帧上已经关着时什么也不写（消费者本来就不在那里解这条链）。
struct IkSwitchConcession {
    bool writes = false;
    FrameIndex off_frame = 0;
    FrameIndex restore_frame = 0;
    bool restore_enabled = true;
};

IkSwitchConcession ik_switch_concession(FrameIndex frame, bool on_at_frame, bool on_at_restore);

// 这一帧这条骨上的旋转键会被哪一条模型自带 IK 盖掉（写入者守门用的是同一处判定）；-1 = 没有。
BoneIndex ik_bone_driving(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneIndex bone);

// 一笔 IK 开关的撤销项：这一帧那条骨原来有没有记录、值是什么。
struct IkSwitchRestore {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    bool record_present = false;
    IkKeyframe record;
    bool drop_track_if_empty = false;
};

MotionValue the_motion_with_the_ik_switch_restore(const MotionValue &motion, const IkSwitchRestore &restore, bool *ok,
                                                  std::string &error);

constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4 &q);
std::string rotation_norm_warning(const Vec4 &q);

}
