#pragma once

#include "core/scene.h"
#include "physics/physics_profile.h"

namespace mmdm {

// 一次模拟的**世界输入**：有没有物理、子步数 N、时间基、**有效重力**，以及由它们算出来的那**一个** dt。
// 为什么要有这一个对象：dt 原来是各处自己算的（求值器按仓库的 30fps 算、探针按 profile.frame_rate 算），
// 于是 frame_rate != 30 的 profile 会在两条路上给出两个时间 —— 同一份输入两个世界。
// 所以「谁来解析」只有这一处：谁要 dt（或重力）就从这里拿。
struct ResolvedPhysicsInputs {
    bool physics = false;             // 这一次有没有物理世界（空步进器 = 没有）
    int substeps = 1;                 // N：每一帧几个子步
    double frame_rate = 0.0;          // 时间基（来自 profile；没有物理时是仓库的整数帧时间基）
    double step_seconds = 0.0;        // 1/(frame_rate * N)：**dt 只有这一个来源**
    // **有效重力**：这一次世界真的用的那一个。它是一件世界输入，不是求值的副产品 —— 所以它住在
    // 这个对象里，而不是"求值的时候顺手写回 Scene"（Scene 的那一格是**工程状态**，见 T07）。
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    std::string gravity_source;       // "profile" / "project"（谁提供了这一个值）
};

// profile != none：dt = 1/(profile.frame_rate * N)。重力默认取 profile 自己那一份；调用方有更权威的
// 来源（工程文件里那一格）时，把那个值交进来并把来源说清楚。
inline ResolvedPhysicsInputs resolve_physics_inputs(const PhysicsProfile& profile, int substeps,
                                                    const Vec3* gravity_override = nullptr,
                                                    const char* override_source = "project") {
    ResolvedPhysicsInputs inputs;
    inputs.physics = true;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(profile.frame_rate);
    inputs.step_seconds = profile.step_seconds(inputs.substeps);
    inputs.gravity = gravity_override != nullptr ? *gravity_override : profile.gravity;
    inputs.gravity_source = gravity_override != nullptr ? override_source : "profile";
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
