#pragma once

#include "core/model_asset.h"
#include "eval/ik_generate.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

//   What one model's chains are, as the two halves that make them: the constraints its own PMX IK derives, and the arm
//   chains this tool plans for it. Both halves are a function of the skeleton alone, which is what lets one cell answer
//   every call about that asset.
struct IkChainPlan {
    std::vector<IkConstraint> derived;
    IkControllerPlan generated;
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
//   side the plan could not recognize.
struct IkChainList {
    std::vector<IkChain> chains;
    std::vector<std::string> refused;
};

//   The chains one skeleton carries. False when the model's own IK cannot be derived at all, with the reason; a model
//   that carries no IK of its own is an empty derived half and not a failure.
bool ik_plan_chains(const DeformSkeleton &skeleton, IkChainPlan &out, std::string &problem);

//   The two halves spelled as one list: the single place a chain is named, so the reading and every later call that
//   names one chain agree.
void ik_chains_of(const IkChainPlan &plan, IkChainList &out);

}
