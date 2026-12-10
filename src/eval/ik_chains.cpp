#include "eval/ik_chains.h"

#include "core/text_builder.h"
#include "eval/ik_cli_text.h"
#include "eval/ik_derive.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace {

//   The names a caller can say, each with the constraint that picks it out when two chains share it.
void chain_name_list(TextBuilder &line, const IkChainList &chains, std::size_t cap = 8) {
    const std::size_t shown = chains.chains.size() < cap ? chains.chains.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            line.literal(", ");
        line.literal("['")
            .literal(chains.chains[i].name)
            .literal("' (constraint '")
            .literal(chains.chains[i].constraint)
            .literal("')]");
    }
    if (chains.chains.size() > shown)
        line.literal(", ... (").integer(static_cast<long long>(chains.chains.size() - shown)).literal(" more)");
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

//   One controller name said as a collision, appended only when that name is a bone of this model.
bool a_bone_takes_this_name(TextBuilder &line, const DeformSkeleton &skeleton, const std::string &name,
                            const char *cell) {
    if (name.empty() || skeleton.find(name) < 0)
        return false;
    line.literal("'")
        .literal(name)
        .literal("' is a bone of this model and also where this chain's ")
        .literal(cell)
        .literal(" controller would stand");
    return true;
}

//   A chain as a sentence names it: the name a caller passes to ik_set_key, and the constraint that carries it.
void named_chain(TextBuilder &line, const IkConstraint &constraint) {
    line.literal("'")
        .literal(ik_constraint_controller_name(constraint))
        .literal("' (the constraint '")
        .literal(constraint.name)
        .literal("')");
}

//   The links of a planned chain, root first: the first of them is where its subtree begins.
void link_line(TextBuilder &line, const IkConstraint &constraint) {
    bool first = true;
    for (const IkConstraintLink &link : constraint.links) {
        if (!first)
            line.literal(" -> ");
        line.literal("'").literal(link.bone_name).literal("'");
        first = false;
    }
}

//   The first bone both subtrees hold, which is the outermost one because each of them is in skeleton order; -1 when
//   they meet nowhere.
BoneIndex a_shared_bone(const std::vector<BoneIndex> &one, const std::vector<BoneIndex> &other) {
    for (std::size_t i = 0, j = 0; i < one.size() && j < other.size();) {
        if (one[i] < other[j]) {
            ++i;
        } else if (other[j] < one[i]) {
            ++j;
        } else {
            return one[i];
        }
    }
    return -1;
}

//   The overlaps of this plan, named rather than resolved: two chains that solve one bone leave whichever ran last as
//   the pose, and a chain whose own goal or end stands inside another chain's subtree is moved by it on every frame.
//   Naming them is what this layer can honestly do; deciding which of the two a model means is not a reading's call.
void name_the_overlaps(const DeformSkeleton &skeleton, IkChainPlan &plan) {
    plan.overlaps.clear();
    std::vector<std::vector<BoneIndex>> subtrees;
    subtrees.reserve(plan.derived.size());
    for (const IkConstraint &constraint : plan.derived)
        subtrees.push_back(ik_bones_under(skeleton, std::vector<IkConstraint>{constraint}));
    for (std::size_t one = 0; one < plan.derived.size(); one++) {
        for (std::size_t other = one + 1; other < plan.derived.size(); other++) {
            const BoneIndex shared = a_shared_bone(subtrees[one], subtrees[other]);
            if (shared < 0)
                continue;
            TextBuilder line;
            line.literal("the chains ");
            named_chain(line, plan.derived[one]);
            line.literal(" and ");
            named_chain(line, plan.derived[other]);
            line.literal(" both reach '")
                .literal(skeleton.bones[static_cast<std::size_t>(shared)].name)
                .literal("': both write it, so the one that solves last is the one seen");
            plan.overlaps.push_back(line.take());
        }
    }
    for (const IkConstraint &generated : plan.generated.constraints) {
        const std::vector<BoneIndex> under = ik_bones_under(skeleton, std::vector<IkConstraint>{generated});
        for (const IkConstraint &derived : plan.derived) {
            for (const std::pair<BoneIndex, const char *> cell :
                 {std::pair<BoneIndex, const char *>{derived.goal_bone, "goal"},
                  std::pair<BoneIndex, const char *>{derived.end_bone, "end"}}) {
                if (cell.first < 0 || std::find(under.begin(), under.end(), cell.first) == under.end())
                    continue;
                TextBuilder line;
                line.literal("the chain ");
                named_chain(line, derived);
                line.literal(" keeps its ").literal(cell.second).literal(" '");
                line.literal(skeleton.bones[static_cast<std::size_t>(cell.first)].name).literal("' inside the chain ");
                named_chain(line, generated);
                line.literal(" (");
                link_line(line, generated);
                line.literal("): that chain moves this bone on every frame it solves");
                plan.overlaps.push_back(line.take());
            }
        }
    }
}

//   A generated chain is addressed by its two controller names, and so is every bone of the model: one name cannot say
//   two subjects, so a side whose controller name is also a bone of this model is refused whole and by name. The
//   constraint goes with the chain - a chain no reader can name is not one the evaluator may solve behind their back,
//   and a bone's own key stays what it was.
void refuse_the_sides_named_like_a_bone(const DeformSkeleton &skeleton, IkControllerPlan &plan) {
    for (GeneratedArmChain &arm : plan.chains) {
        if (!arm.usable)
            continue;
        TextBuilder taken;
        std::size_t named = a_bone_takes_this_name(taken, skeleton, arm.goal_controller, "goal") ? 1 : 0;
        TextBuilder pole;
        if (a_bone_takes_this_name(pole, skeleton, arm.pole_controller, "pole")) {
            if (named != 0)
                taken.literal(", ");
            taken.literal(pole.value());
            ++named;
        }
        if (named == 0)
            continue;
        arm.usable = false;
        arm.refusal =
            taken.literal(": one name cannot be a bone and a controller at once, so this side was left alone").take();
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
    for (const IkConstraint &constraint : out.derived)
        out.covered.push_back(
            IkChainCovered{constraint.name, ik_subtree_of(skeleton, std::vector<IkConstraint>{constraint})});
    for (const IkConstraint &constraint : out.generated.constraints)
        out.covered.push_back(
            IkChainCovered{constraint.name, ik_subtree_of(skeleton, std::vector<IkConstraint>{constraint})});
    name_the_overlaps(skeleton, out);
    return true;
}

const std::vector<BoneIndex> *ik_covered_bones(const IkChainPlan &plan, const std::string &constraint) {
    for (const IkChainCovered &row : plan.covered) {
        if (row.constraint == constraint)
            return &row.bones;
    }
    return nullptr;
}

const IkConstraint *ik_constraint_named(const IkChainPlan &plan, const std::string &name) {
    for (const IkConstraint &derived : plan.derived) {
        if (derived.name == name)
            return &derived;
    }
    for (const IkConstraint &generated : plan.generated.constraints) {
        if (generated.name == name)
            return &generated;
    }
    return nullptr;
}

void ik_chains_of(const IkChainPlan &plan, IkChainList &out) {
    out = IkChainList{};
    out.refused = plan.overlaps;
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
            out.refused.push_back(
                TextBuilder().literal(arm_side_name(arm.side)).literal(": ").literal(arm.refusal).take());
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
        TextBuilder why;
        why.literal("'")
            .literal(token)
            .literal("' names ")
            .integer(static_cast<long long>(by_name.size()))
            .literal(" chains at once, so it cannot pick one; pass a constraint's own name instead: [");
        chain_name_list(why, chains);
        return refuse(&error, why.literal("]"));
    }
    if (by_constraint.size() > 1) {
        TextBuilder why;
        why.literal("the constraint name '")
            .literal(token)
            .literal("' names ")
            .integer(static_cast<long long>(by_constraint.size()))
            .literal(" chains, which no plan should do; pass a chain's own name instead: [");
        chain_name_list(why, chains);
        return refuse(&error, why.literal("]"));
    }
    TextBuilder why;
    why.literal("no chain matches '")
        .literal(token)
        .literal("': this model carries ")
        .integer(static_cast<long long>(chains.chains.size()))
        .literal(" chain(s) [");
    chain_name_list(why, chains);
    return refuse(&error, why.literal("] -- name one of them"));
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

std::string ik_chain_token(const IkChainList &chains, const IkChain &chain) {
    std::size_t same_name = 0;
    for (const IkChain &one : chains.chains) {
        if (one.name == chain.name)
            ++same_name;
    }
    return same_name == 1 ? chain.name : chain.constraint;
}

namespace {

//   Whether the constraint's own switch says it drives this frame: the one record ik_set_key writes, and a track with no key
//   at all says on.
bool switched_on(const ModelAsset &asset, const IkConstraint &constraint, const SampledIk &switches) {
    const BoneIndex bone = asset.skeleton.find(ik_switch_bone_name(constraint));
    return bone < 0 || ik_switch_on(switches, bone);
}

}

IkDrivingChain ik_chain_driving_at(const ModelAsset &asset, const IkChainPlan *plan, const MotionValue &motion,
                                   FrameIndex frame, BoneIndex bone) {
    IkDrivingChain out;
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset.skeleton.bones.size())
        return out;
    //   The model's own IK first: one walk answers which of its chains produces this bone's local rotation at this frame,
    //   append transforms included, and that walk is the one the gate has always read.
    const BoneIndex ik_bone = ik_bone_driving_at(asset, motion, frame, bone);
    if (ik_bone >= 0) {
        const Bone &host = asset.skeleton.bones[static_cast<std::size_t>(ik_bone)];
        out.driving = true;
        out.from_the_model = true;
        out.chain = host.name;
        out.switch_bone = host.name;
        out.goal = host.ik.target >= 0 && static_cast<std::size_t>(host.ik.target) < asset.skeleton.bones.size()
                       ? asset.skeleton.bones[static_cast<std::size_t>(host.ik.target)].name
                       : std::string();
        if (plan != nullptr) {
            for (const IkConstraint &constraint : plan->derived) {
                if (constraint.goal_bone == ik_bone)
                    out.constraint = constraint.name;
            }
        }
        return out;
    }
    if (plan == nullptr)
        return out;
    SampledIk switches;
    bool switches_read = false;
    for (const IkConstraint &constraint : plan->generated.constraints) {
        const bool a_link = std::any_of(constraint.links.begin(), constraint.links.end(),
                                        [bone](const IkConstraintLink &link) { return link.bone == bone; });
        if (!a_link)
            continue;
        if (!switches_read) {
            ik_switches_at(asset, motion, frame, switches);
            switches_read = true;
        }
        if (!switched_on(asset, constraint, switches) ||
            !an_ik_goal_carries_a_value(motion, constraint.goal_controller, constraint.goal_kind == IkGoalKind::kBone))
            continue;
        out.driving = true;
        out.from_the_model = false;
        out.chain = ik_constraint_controller_name(constraint);
        out.constraint = constraint.name;
        out.goal = out.chain;
        out.switch_bone = ik_switch_bone_name(constraint);
        return out;
    }
    return out;
}

bool an_ik_goal_carries_a_value(const MotionValue &motion, const std::string &goal, bool the_goal_is_a_bone) {
    if (the_goal_is_a_bone)
        return true;
    const ControllerTrackValue *track = find_controller_track(motion, goal);
    return track != nullptr && track->keyframes.last_frame().has_value();
}

const std::string &ik_switch_bone_name(const IkConstraint &constraint) {
    return constraint.source == IkConstraintSource::kModel ? constraint.goal_bone_name : constraint.end_name;
}

bool ik_chain_driven_at(const IkChain &chain, const MotionValue &motion, FrameIndex frame) {
    if (const IkTrackValue *switches = ik_track_named(motion, chain.switch_bone))
        if (!ik_switch_at(*switches, frame))
            return false;
    return an_ik_goal_carries_a_value(motion, chain.goal, chain.goal_home == IkGoalKind::kBone);
}

}
