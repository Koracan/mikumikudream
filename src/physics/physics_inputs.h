#pragma once

#include "core/scene.h"
#include "physics/physics_profile.h"

namespace mmdm {

// 一次模拟的**世界输入**：有没有物理、子步数 N、时间基，以及由它们算出来的那**一个** dt。
// 为什么要有这一个对象：dt 原来是各处自己算的（求值器按仓库的 30fps 算、探针按 profile.frame_rate 算），
// 于是 frame_rate != 30 的 profile 会在两条路上给出两个时间 —— 同一份输入两个世界。
// 所以「谁来解析」只有这一处：谁要 dt 就从这里拿。
struct ResolvedPhysicsInputs {
    bool physics = false;             // 这一次有没有物理世界（空步进器 = 没有）
    int substeps = 1;                 // N：每一帧几个子步
    double frame_rate = 0.0;          // 时间基（来自 profile；没有物理时是仓库的整数帧时间基）
    double step_seconds = 0.0;        // 1/(frame_rate * N)：**dt 只有这一个来源**
};

// profile != none：dt = 1/(profile.frame_rate * N)。
inline ResolvedPhysicsInputs resolve_physics_inputs(const PhysicsProfile& profile, int substeps) {
    ResolvedPhysicsInputs inputs;
    inputs.physics = true;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(profile.frame_rate);
    inputs.step_seconds = profile.step_seconds(inputs.substeps);
    return inputs;
}

// profile == none（空步进器）：没有物理世界，dt 只是记账 —— 用仓库的整数帧时间基（kTimelineFPS）。
inline ResolvedPhysicsInputs resolve_physics_inputs_without_physics(int substeps) {
    ResolvedPhysicsInputs inputs;
    inputs.physics = false;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(kTimelineFPS);
    inputs.step_seconds = 1.0 / (inputs.frame_rate * static_cast<double>(inputs.substeps));
    return inputs;
}

}  // namespace mmdm
