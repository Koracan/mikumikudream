#pragma once

#include "core/model_asset.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

// 认出来的一条手臂链：链根是腕、末端是手首，肩在链之外；名字含捩的骨留在层级里，但不进链。
struct GeneratedArmChain {
    std::string side;
    std::string arm_name, elbow_name, wrist_name, parent_bone;
    BoneIndex arm = -1, elbow = -1, wrist = -1;
    std::vector<std::string> twist_names;
    std::string constraint_name, goal_controller, pole_controller;
    // 两个控制器捕获在链根骨的父骨空间里的位置。
    Vec3 goal_rest, pole_rest;
    bool usable = false;
    // usable=false 时这一侧点名的理由：认不出什么、或者模型自带的东西挡住了哪一根骨。
    std::string refusal;
};

struct IkControllerPlan {
    // 看过的每一侧都在里面（可用的与点名拒绝的），所以「认不出的部位点名」有话说。
    std::vector<GeneratedArmChain> chains;
    std::vector<IkConstraint> constraints;
    std::size_t usable = 0;
};

//   Every bone one set of constraints moves by solving: the subtree below each of its links, the links themselves
//   included, ascending. Two plans that reach one bone are two writers of it, so both the refusal of a side and the
//   reading of an overlap ask this one walk.
std::vector<BoneIndex> ik_bones_under(const DeformSkeleton &skeleton, const std::vector<IkConstraint> &constraints);

// 只读模型：按标准骨名与层级认链、算极向量那一侧、拼约束与控制器（都不带键）。
// derived 是模型自己那一条派生：已经由它覆盖的骨一根都不碰。
void ik_plan_controllers(const DeformSkeleton &skeleton, const std::vector<IkConstraint> &derived,
                         IkControllerPlan &plan);

}
