#include "eval/ik_chains.h"

#include "eval/ik_derive.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {

bool ik_plan_chains(const DeformSkeleton &skeleton, IkChainPlan &out, std::string &problem) {
    out = IkChainPlan{};
    problem.clear();
    bool carries_ik = false;
    for (const Bone &bone : skeleton.bones) {
        if (!bone.ik.enabled)
            continue;
        carries_ik = true;
        break;
    }
    if (carries_ik) {
        IkDeriveReport report;
        if (!ik_derive_constraints(skeleton, out.derived, report, problem))
            return false;
    }
    ik_plan_controllers(skeleton, out.derived, out.generated);
    return true;
}

void ik_chains_of(const IkChainPlan &plan, IkChainList &out) {
    out = IkChainList{};
    for (const IkConstraint &constraint : plan.derived) {
        IkChain chain;
        chain.name = constraint.goal_bone_name;
        chain.constraint = constraint.name;
        chain.from_the_model = true;
        chain.end_bone = constraint.end_name;
        chain.goal = constraint.goal_bone_name;
        chain.goal_home = IkGoalKind::kBone;
        chain.switch_bone = constraint.goal_bone_name;
        for (const IkConstraintLink &link : constraint.links)
            chain.bones.push_back(link.bone_name);
        out.chains.push_back(std::move(chain));
    }
    for (const GeneratedArmChain &arm : plan.generated.chains) {
        if (!arm.usable) {
            out.refused.push_back(arm.side + ": " + arm.refusal);
            continue;
        }
        IkChain chain;
        chain.name = arm.goal_controller;
        chain.constraint = arm.constraint_name;
        chain.from_the_model = false;
        chain.end_bone = arm.wrist_name;
        chain.goal = arm.goal_controller;
        chain.goal_home = IkGoalKind::kController;
        chain.pole = arm.pole_controller;
        chain.switch_bone = arm.wrist_name;
        chain.bones.push_back(arm.arm_name);
        chain.bones.push_back(arm.elbow_name);
        chain.twists = arm.twist_names;
        chain.capture_bone = arm.parent_bone;
        chain.goal_rest = arm.goal_rest;
        chain.pole_rest = arm.pole_rest;
        out.chains.push_back(std::move(chain));
    }
}

}
