#pragma once

import mmdm.types;
import mmdm.edit;
import mmdm.model;
#include "eval/ik_generate.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

//   One chain's subtree: the constraint it belongs to, and every bone that constraint moves, each bone before its own
//   children.
struct IkChainCovered {
    std::string constraint;
    std::vector<BoneIndex> bones;
};

//   What one model's chains are, as the two halves that make them: the constraints its own PMX IK derives, and the arm
//   chains this tool plans for it. Both halves are a function of the skeleton alone, which is what lets one cell answer
//   every call about that asset.
struct IkChainPlan {
    std::vector<IkConstraint> derived;
    IkControllerPlan generated;
    //   The overlaps this plan names instead of deciding: two chains that reach one bone, or one chain whose goal or
    //   end stands where another one moves it. Each line names the chains by the name a caller passes and the bone they
    //   meet on, because the reader of a plan is the one who has to choose which of them to switch off.
    std::vector<std::string> overlaps;
    //   The bones each constraint moves when it solves, in the order a pose below its links is walked in. It is the same
    //   kind of fact as the rest of this plan - a function of the skeleton alone - so a reader that has to walk those bones
    //   asks here instead of building a hierarchy of its own.
    std::vector<IkChainCovered> covered;
};

//   One chain as a caller names it: the model's own IK bone, or the goal controller of an arm chain this tool planned.
//   The value's home is named by the goal itself - a bone's own key or a controller's own track - so goal_home only
//   says which of the two it is.
struct IkChain {
    std::string name;
    std::string constraint;
    bool from_the_model = true;
    std::string end_bone;
    std::string goal;
    IkGoalKind goal_home = IkGoalKind::kBone;
    std::string pole;
    std::string switch_bone;
    std::vector<std::string> bones;
    std::vector<std::string> twists;
    std::string capture_bone;
    Vec3 goal_rest;
    Vec3 pole_rest;
};

//   The chains a plan carries in one list: the half the model brings, then the half this tool plans, and one line per
//   side the plan could not recognize or overlap it names.
struct IkChainList {
    std::vector<IkChain> chains;
    std::vector<std::string> refused;
};

//   The chains one skeleton carries. False when the model's own IK cannot be derived at all, with the reason; a model
//   that carries no IK of its own is an empty derived half and not a failure. An overlap between chains is not a
//   failure: the plan names it in overlaps and stays the plan every reader of that model uses.
bool ik_plan_chains(const Skeleton &skeleton, IkChainPlan &out, std::string &problem);

//   The chain that produces one bone's local rotation on one frame, whichever of the two sources it comes from: the
//   model's own PMX IK, answered by the one walk the write gate and the reading share, or an arm chain this tool planned,
//   answered by that chain's own switch and the goal value it solves towards. One judgement, because a rotation key
//   written over a driven link is the same lost edit either way. A bone no chain drives, and a frame every chain that
//   does is switched off on, are both not driving.
struct IkDrivingChain {
    bool driving = false;
    bool from_the_model = true;
    //   The name a caller passes: the model's own IK bone, or the goal controller of a planned chain.
    std::string chain;
    std::string constraint;
    //   Where that chain pulls to: the IK bone's target, or the controller the planned chain solves towards.
    std::string goal;
    //   The bone whose IK track carries this chain's switch, which is the record a caller clears with ik_set_key.
    std::string switch_bone;
};
//   The plan is the one the evaluator solves with; nullptr answers the model's own half alone, which is the whole answer
//   for a model whose chains this build cannot plan.
IkDrivingChain ik_chain_driving_at(const ModelAsset &asset, const IkChainPlan *plan, const MotionValue &motion,
                                   FrameIndex frame, BoneIndex bone);

//   Whether a chain's goal carries a value on this frame: a goal that lives on a bone always does, because a bone stands
//   somewhere on every frame; a goal that lives on a controller only while its own track carries a key, its two ends
//   extrapolated the way a PMX IK bone's position is. The controller half, the write gate and the reading ask this one
//   question, so all three agree on which frames a chain runs on.
bool an_ik_goal_carries_a_value(const MotionValue &motion, const std::string &goal, bool the_goal_is_a_bone);

//   The two halves spelled as one list: the single place a chain is named, so the reading and every later call that
//   names one chain agree.
void ik_chains_of(const IkChainPlan &plan, IkChainList &out);

//   One controller a plan names that is not a bone - a planned chain's goal or its pole - with the bone its capture
//   stands in and the point there. That point is where the controller stands until the motion writes an offset of its
//   own, so this pair is the whole answer to "which controllers this model carries, and where".
struct PlannedController {
    std::string name;
    std::string capture_bone;
    Vec3 rest;
};

using PlannedControllers = std::vector<PlannedController>;

//   The plan's non-bone controllers in plan order: each usable arm chain's goal, then its pole. A name the plan names
//   twice stands here once, because a controller is one thing whatever names it.
void planned_controllers(const IkChainPlan &plan, PlannedControllers &out);

//   The one controller of that list a name stands for; null when the plan names none, and then no other place answers
//   for it either.
const PlannedController *named_controller(const PlannedControllers &planned, const std::string &name);

//   The chain one caller's token names: a chain's own name, and when two chains share that name the constraint's name
//   picks one. False with the reason when the token names none of them or leaves a tie standing.
bool ik_resolve_chain(const IkChainList &chains, const std::string &token, std::size_t &out, std::string &error);

//   哪个控制器属于哪条链，以及它站在那条链的哪一格：目标是 false、极向量是 true。一个计划之外的控制器没有链。
const IkChain *chain_naming_controller(const IkChainList &chains, const std::string &name, bool *pole);

//   The subtree one constraint of this plan moves, walked root first; null when the plan names no such constraint.
const std::vector<BoneIndex> *ik_covered_bones(const IkChainPlan &plan, const std::string &constraint);

//   The constraint one name of this plan carries, in the half its own PMX IK derives or in the half this tool plans.
const IkConstraint *ik_constraint_named(const IkChainPlan &plan, const std::string &name);

//   一次调用点名一条链时说的那个名字：链自己的名字，两条链同名时说约束的名字。
std::string ik_chain_token(const IkChainList &chains, const IkChain &chain);

//   Whether this frame drives one chain: its switch says on and its goal stands here. The switch is the motion's own IK
//   track for the bone the chain reports, so a track with no key at all says on, and a goal that lives on a bone stands
//   on every frame. Every reader of "is this chain driven here" asks this one question.
bool ik_chain_driven_at(const IkChain &chain, const MotionValue &motion, FrameIndex frame);

//   The bone whose IK track carries one constraint's switch: the IK bone of a chain the model derives, the end bone of a
//   chain this tool planned. A chain's write and its solve read this one name, and a track with no key at all says on.
const std::string &ik_switch_bone_name(const IkConstraint &constraint);

//   The controller one constraint's goal stands on: the bone itself for a bone goal (a bone is its own controller), the
//   controller's name for a controller goal, and empty for a point goal, which has none.
std::string ik_constraint_controller_name(const IkConstraint &constraint);

}
