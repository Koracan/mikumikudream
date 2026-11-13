// 故意不判 pose.rotate != pose.anim_rotate（没有表示枠记录的骨默认 1=开）。

#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/model_asset.h"
#include "core/operator_call_ticket.h"
#include "eval/ik_takeover.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct SampledMotion;
class MotionSampler;
struct MorphKeyEdit;
struct MorphKeyRestore;

//  这一笔造出来的那一份新值与它这一笔的账：造它的这一处只把它交出来，落在哪儿由落地点说。
struct TheEditsThisCall {
    std::vector<std::pair<EditData, EditDelta>> edits;

    void hand_over(EditData edit, const EditDelta &the_delta) { edits.emplace_back(std::move(edit), the_delta); }

    void land(LandTheEdit &landing) {
        for (std::pair<EditData, EditDelta> &one : edits)
            landing.take_the_edit(std::move(one.first), one.second);
        edits.clear();
    }

    //  这一串交给答案：造它的那一处把它们搬上去，不多造一份。答案的元素型是它的，于是这里只认构造：收的
    //  那一方用这一份新值与这一笔的账构成它自己的元素。
    template <class Edit> void take_all_into(std::vector<Edit> &target) {
        for (std::pair<EditData, EditDelta> &one : edits)
            target.push_back(Edit{std::move(one.first), one.second});
        edits.clear();
    }
};

struct EditOutcome {
    bool ok = false;
    bool refused = false;
    std::string message;
    EditDelta delta;
    bool changed = false;
    bool inserted() const { return !delta.bone.had_key && delta.bone.has_key; }
    bool removed() const { return delta.bone.had_key && !delta.bone.has_key; }
    bool replaced() const { return delta.bone.had_key && delta.bone.has_key; }
    std::string note;
    TheEditsThisCall the_edit;
};

EditOutcome apply_bone_key_edit(WritingContext &ctx, BoneKeyEditKind kind, const BoneKeyEdit &edit);

EditOutcome apply_bone_key_restore(WritingContext &ctx, const BoneKeyRestore &restore);

// 写一个形态键的唯一入口：按名字（这个名字必须是这个模型自己的形态）、按帧、按权重落下去；
// 不新建形态（形态的创作是另一件事）。帧只拒负帧与超过荒唐值上界的帧：末尾是派生量，写回之后由会话重算。
EditOutcome apply_morph_key_edit(WritingContext &ctx, const MorphKeyEdit &edit);

EditOutcome apply_morph_key_restore(WritingContext &ctx, const MorphKeyRestore &restore);

constexpr const char *kMorphSetKeyOperatorName = "motion_set_morph_key";
constexpr const char *kMorphRestoreRecordOperatorName = "motion_restore_morph_record";
constexpr const char *kEditOperatorSetName = "motion_set_key";
constexpr const char *kEditOperatorDeleteName = "motion_delete_key";
constexpr const char *kEditOperatorName = kEditOperatorSetName;
constexpr const char *kTakeoverOperatorName = "ik_takeover";

// 一条通道一条曲线：骨骼键的四条（平移 x/y/z、旋转），一次写一条。形态键本来没有插值，不在这一批；
// 相机键的六条也不在这一批。
enum class BoneCurveChannel { TranslationX, TranslationY, TranslationZ, Rotation };

// 通道名的闭集：参数表与写入点读同一份（"写进去的是哪一条"只有这一个来源）。
constexpr const char *kBoneCurveChannelNames = "translation_x,translation_y,translation_z,rotation";
const char *bone_curve_channel_name(BoneCurveChannel channel);
bool bone_curve_channel_from_name(const std::string &name, BoneCurveChannel *out);

struct BoneKeyCurveEdit {
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
    BoneCurveChannel channel = BoneCurveChannel::TranslationX;
    InterpolationCurve curve;
};

// 写一条已经存在的键的一条曲线：这个写入者从不新建键（曲线没有键就无处可放）。
// 四条数与这条键原来那一条逐格相同 → 整条拒绝并点名，不写、不涨撤销（"一次不改动什么的那一下不算一次"）。
// 写下去就清掉这份键的 VMD 原块：判"这条键被改过没有"只有"原块还在不在"这一个来源，导出于是退回规范编码。
EditOutcome apply_bone_key_curve(WritingContext &ctx, const BoneKeyCurveEdit &edit);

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

struct ControllerEditOutcome {
    bool ok = false;
    bool refused = false;
    bool changed = false;
    std::string message;
    std::string note;
    ControllerPlace place;
    // 骨型名字写键之后丢掉的那条同名控制器轨道（两处来源不许同时存在）。
    bool shadowed_dropped = false;
    bool had_key = false;
    bool has_key = false;
    TheEditsThisCall the_edit;
};

// 按名字写一帧的值：骨型走骨键（与 motion_set_key 同一份写入），非骨写它自己的轨道；
// 动作里没有这个名字时按名拒绝——这个写入者从不新建控制器轨道。
ControllerEditOutcome set_controller_value(WritingContext &ctx, const std::string &name, FrameIndex frame,
                                           bool has_position, const Vec3 &position, bool has_rotation,
                                           const Vec4 &rotation);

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

struct IkSwitchEditOutcome {
    bool ok = false;
    bool refused = false;
    bool changed = false;
    std::string message;
    std::string note;
    EditDelta delta;
    bool had_key = false;
    bool has_key = false;
    bool track_created = false;
    FrameIndex frame = 0;
    TheEditsThisCall the_edit;
};

// 写 Motion::ik_tracks 的唯一入口：值按「帧 + 骨 + 开关」落下去。不新建不是 IK 的骨的轨道。
// 帧只拒负帧与超过荒唐值上界的帧：末尾是派生量，写回之后由会话重算。
IkSwitchEditOutcome set_ik_switch(WritingContext &ctx, const std::string &bone, FrameIndex frame, bool enabled);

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

constexpr const char *kMotionRestoreRecordOperatorName = "motion_restore_record";

const char *bone_key_edit_operator_name(BoneKeyEditKind kind);

constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4 &q);
std::string rotation_norm_warning(const Vec4 &q);

}
