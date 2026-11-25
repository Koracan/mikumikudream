#include "eval/ik_chains.h"

#include "eval/ik_cli_text.h"
#include "eval/ik_derive.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace {

//   The names a caller can say, each with the constraint that picks it out when two chains share it.
std::string chain_name_list(const IkChainList &chains, std::size_t cap = 8) {
    std::string text;
    const std::size_t shown = chains.chains.size() < cap ? chains.chains.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "['" + chains.chains[i].name + "' (constraint '" + chains.chains[i].constraint + "')]";
    }
    if (chains.chains.size() > shown)
        text += ", ... (" + std::to_string(chains.chains.size() - shown) + " more)";
    return text;
}

}

std::string ik_constraint_controller_name(const IkConstraint &constraint) {
    switch (constraint.goal_kind) {
    case IkGoalKind::kBone:
        return constraint.goal_bone_name;
    case IkGoalKind::kController:
        return constraint.goal_controller;
    case IkGoalKind::kPoint:
        return std::string();
    }
    return std::string();
}

namespace {

//   One controller name said as a collision, empty when that name is no bone of this model.
std::string a_bone_takes_this_name(const DeformSkeleton &skeleton, const std::string &name, const char *cell) {
    if (name.empty() || skeleton.find(name) < 0)
        return std::string();
    return "'" + name + "' is a bone of this model and also where this chain's " + cell + " controller would stand";
}

//   A generated chain is addressed by its two controller names, and so is every bone of the model: one name cannot say
//   two subjects, so a side whose controller name is also a bone of this model is refused whole and by name. The
//   constraint goes with the chain - a chain no reader can name is not one the evaluator may solve behind their back,
//   and a bone's own key stays what it was.
void refuse_the_sides_named_like_a_bone(const DeformSkeleton &skeleton, IkControllerPlan &plan) {
    for (GeneratedArmChain &arm : plan.chains) {
        if (!arm.usable)
            continue;
        std::string taken = a_bone_takes_this_name(skeleton, arm.goal_controller, "goal");
        const std::string pole = a_bone_takes_this_name(skeleton, arm.pole_controller, "pole");
        if (!pole.empty())
            taken += (taken.empty() ? "" : ", ") + pole;
        if (taken.empty())
            continue;
        arm.usable = false;
        arm.refusal = taken + ": one name cannot be a bone and a controller at once, so this side was left alone";
        if (plan.usable != 0)
            --plan.usable;
        for (std::size_t at = 0; at < plan.constraints.size(); at++) {
            if (plan.constraints[at].name != arm.constraint_name)
                continue;
            plan.constraints.erase(plan.constraints.begin() + static_cast<std::ptrdiff_t>(at));
            break;
        }
    }
}

}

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
    refuse_the_sides_named_like_a_bone(skeleton, out.generated);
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
        chain.switch_bone = ik_switch_bone_name(constraint);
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
        //   The plan's constraint ends on this wrist, which is where a planned chain's switch lives.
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

void planned_controllers(const IkChainPlan &plan, PlannedControllers &out) {
    out.clear();
    const auto add = [&out](const std::string &name, const std::string &capture_bone, const Vec3 &rest) {
        if (name.empty() || named_controller(out, name) != nullptr)
            return;
        out.push_back(PlannedController{name, capture_bone, rest});
    };
    for (const GeneratedArmChain &arm : plan.generated.chains) {
        if (!arm.usable)
            continue;
        add(arm.goal_controller, arm.parent_bone, arm.goal_rest);
        add(arm.pole_controller, arm.parent_bone, arm.pole_rest);
    }
}

const PlannedController *named_controller(const PlannedControllers &planned, const std::string &name) {
    if (name.empty())
        return nullptr;
    for (const PlannedController &one : planned) {
        if (one.name == name)
            return &one;
    }
    return nullptr;
}

bool ik_resolve_chain(const IkChainList &chains, const std::string &raw_token, std::size_t &out, std::string &error) {
    out = 0;
    const std::string token = ik_trim(raw_token);
    if (token.empty()) {
        error = "no chain was named: --chain wants a chain's own name, the name a reading lists, or that chain's"
                " constraint when two chains share one name";
        return false;
    }
    if (chains.chains.empty()) {
        error = "this model carries no IK chain at all, so there is no chain to name";
        return false;
    }
    std::vector<std::size_t> by_name;
    std::vector<std::size_t> by_constraint;
    for (std::size_t i = 0; i < chains.chains.size(); i++) {
        if (chains.chains[i].name == token)
            by_name.push_back(i);
        if (chains.chains[i].constraint == token)
            by_constraint.push_back(i);
    }
    if (by_name.size() == 1) {
        out = by_name.front();
        return true;
    }
    if (by_constraint.size() == 1) {
        out = by_constraint.front();
        return true;
    }
    if (by_name.size() > 1) {
        error = "'" + token + "' names " + std::to_string(by_name.size()) +
                " chains at once, so it cannot pick one; pass a constraint's own name instead: [" +
                chain_name_list(chains) + "]";
        return false;
    }
    if (by_constraint.size() > 1) {
        error = "the constraint name '" + token + "' names " + std::to_string(by_constraint.size()) +
                " chains, which no plan should do; pass a chain's own name instead: [" + chain_name_list(chains) + "]";
        return false;
    }
    error = "no chain matches '" + token + "': this model carries " + std::to_string(chains.chains.size()) +
            " chain(s) [" + chain_name_list(chains) + "] -- name one of them";
    return false;
}

const IkChain *chain_naming_controller(const IkChainList &chains, const std::string &name, bool *pole) {
    if (name.empty())
        return nullptr;
    for (const IkChain &chain : chains.chains) {
        if (chain.goal != name)
            continue;
        if (pole != nullptr)
            *pole = false;
        return &chain;
    }
    for (const IkChain &chain : chains.chains) {
        if (chain.pole.empty() || chain.pole != name)
            continue;
        if (pole != nullptr)
            *pole = true;
        return &chain;
    }
    return nullptr;
}

const IkChain *chain_switched_by_bone(const IkChainList &chains, const std::string &bone) {
    if (bone.empty())
        return nullptr;
    for (const IkChain &chain : chains.chains) {
        if (chain.switch_bone == bone)
            return &chain;
    }
    return nullptr;
}

std::string ik_chain_token(const IkChainList &chains, const IkChain &chain) {
    std::size_t same_name = 0;
    for (const IkChain &one : chains.chains) {
        if (one.name == chain.name)
            ++same_name;
    }
    return same_name == 1 ? chain.name : chain.constraint;
}

const std::string &ik_switch_bone_name(const IkConstraint &constraint) {
    return constraint.source == IkConstraintSource::kModel ? constraint.goal_bone_name : constraint.end_name;
}

}
