//     BoneKeyframe::file_record）一个字节都不动 —— 核心只碰一个 BoneKeyframe 对象。
//   * 插入：没给的分量取**该帧的采样值**（否则「只写旋转」会把平移清零）；4 条曲线按
//     而且**不调 journal**（真的没改）。Delete 第二次是点名拒绝（没有键可删，而不是静默 rc=0）。
//     （motion_sampler.h:60：没有表示枠记录的骨默认 1 = 开）。**故意不判** pose.rotate != pose.anim_rotate：
#pragma once

#include "core/scene.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"   // Operator（恢复算子的工厂声明；见文件末尾）

#include <string>

namespace mmdm {

struct EditOutcome {
    bool ok = false;
    bool refused = false;
    std::string message;        // 拒绝时非空（点名：谁、期望什么、实际拿到什么）
    EditDelta delta;            // changed=true 时有效
    bool changed = false;
    // 三个**派生**读法（唯一的来源是 delta 里那两格 bool —— 不许在别处再判一次）：
    bool inserted() const { return !delta.bone.had_key && delta.bone.has_key; }
    bool removed() const { return delta.bone.had_key && !delta.bone.has_key; }
    bool replaced() const { return delta.bone.had_key && delta.bone.has_key; }
    std::string note;
};

// ★ 唯一的编辑核心 ★（execute 与 invoke 都只调它，没有第二条写路径）
EditOutcome apply_bone_key_edit(InteractionContext& ctx, BoneKeyEditKind kind, const BoneKeyEdit& edit);

EditOutcome apply_bone_key_restore(InteractionContext& ctx, const BoneKeyRestore& restore);

constexpr const char* kMotionRestoreRecordOperatorName = "motion_restore_record";

const char* bone_key_edit_operator_name(BoneKeyEditKind kind);


//   * ||q| - 1| > 1e-3 ⇒ **照写**，但打一条点名 WARN（说清模长与后果）；
//   * 永不静默归一化 —— 算子是「按你给的数字写」，不是「猜你想要什么」。
constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4& q);
std::string rotation_norm_warning(const Vec4& q);

// 是第二件事），但必须**响亮**地报出来并说清该谁重算。返回空串 = 一致。
std::string stale_max_frame_warning(const Motion& motion, const Motion& camera_motion);

Operator make_motion_restore_record_operator();

}  // namespace mmdm
