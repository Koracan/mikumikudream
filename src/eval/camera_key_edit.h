#pragma once

#include "core/model_asset.h"
#include "eval/motion_edit.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

namespace mmdm {

constexpr const char *kCameraKeyDeleteOperatorName = "motion_delete_camera_key";

// 删掉场景镜头轨上的一帧：这一帧只有一条键时才删，一条键一条撤销项（撤销项由 ctx.journal 收下）。
EditOutcome apply_camera_key_delete(InteractionContext &ctx, FrameIndex frame);

Operator make_motion_delete_camera_key_operator();

}
