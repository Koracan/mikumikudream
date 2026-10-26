// 故意不判 pose.rotate != pose.anim_rotate（没有表示枠记录的骨默认 1=开）。

#pragma once

#include "core/scene.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <string>

namespace mmdm {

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
};

EditOutcome apply_bone_key_edit(InteractionContext &ctx, BoneKeyEditKind kind, const BoneKeyEdit &edit);

EditOutcome apply_bone_key_restore(InteractionContext &ctx, const BoneKeyRestore &restore);

enum class ControllerKind { Missing = 0, Bone, Controller };
const char *controller_kind_name(ControllerKind kind);

struct ControllerPlace {
    ControllerKind kind = ControllerKind::Missing;
    // Bone 时是那根骨的下标；其他时候是 -1。
    BoneIndex bone = -1;
    // Controller 时是它在 Motion::controller_tracks 里的那一格；其他时候是 -1。
    int track = -1;
};

// 「这个名字是不是一根骨」只有这一处判定：名字同时是一根形变骨时值住在骨键里，否则问动作里有没有
// 这一条控制器轨道。两处都问到就是 Missing（不在这份动作里，也不在这份骨架上）。
ControllerPlace locate_controller(const DeformSkeleton &skeleton, const Motion &motion, const std::string &name);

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

ControllerReading read_controller_value(const ModelInstance &model, const std::string &name, FrameIndex frame);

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
};

// 按名字写一帧的值：骨型走骨键（与 motion_set_key 同一份写入），非骨写它自己的轨道；
// 动作里没有这个名字时按名拒绝——这个写入者从不新建控制器轨道。
ControllerEditOutcome set_controller_value(InteractionContext &ctx, const std::string &name, FrameIndex frame,
                                           bool has_position, const Vec3 &position, bool has_rotation,
                                           const Vec4 &rotation);

struct ControllerTrackCreate {
    bool ok = false;
    bool refused = false;
    bool created = false;
    std::string message;
    ControllerTrack track;
};

// 造一条非骨控制器轨道（零键）：按名字寻址的写入永不创建控制器，创建只有这一条路，走的是生成器。
// 名字空、带换行或带 '=' 的按名拒绝；动作里已有同名轨道按名拒绝（不静默改写别人捕获的那一份）。
ControllerTrackCreate add_controller_track(Motion &motion, const std::string &name, const std::string &parent_bone,
                                           const Vec3 &rest);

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

// 把一笔控制器撤销项照着一个方向落下去（撤销读 before 那一头，重做读 after 那一头）。
bool apply_controller_key_restore(Scene &scene, const ControllerKeyRestore &restore, std::string &error);

constexpr const char *kMotionRestoreRecordOperatorName = "motion_restore_record";

const char *bone_key_edit_operator_name(BoneKeyEditKind kind);

constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4 &q);
std::string rotation_norm_warning(const Vec4 &q);

std::string stale_max_frame_warning(const Motion &motion, const Motion &camera_motion);

Operator make_motion_restore_record_operator();

}
