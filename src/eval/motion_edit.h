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

EditOutcome apply_bone_key_edit(InteractionContext& ctx, BoneKeyEditKind kind, const BoneKeyEdit& edit);

EditOutcome apply_bone_key_restore(InteractionContext& ctx, const BoneKeyRestore& restore);

constexpr const char* kMotionRestoreRecordOperatorName = "motion_restore_record";

const char* bone_key_edit_operator_name(BoneKeyEditKind kind);

constexpr double kRotationDegenerateNorm = 1.0e-6;
constexpr double kRotationNormWarningDelta = 1.0e-3;
bool rotation_is_degenerate(const Vec4& q);
std::string rotation_norm_warning(const Vec4& q);

std::string stale_max_frame_warning(const Motion& motion, const Motion& camera_motion);

Operator make_motion_restore_record_operator();

}
