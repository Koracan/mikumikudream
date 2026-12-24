#pragma once

import mmdm.types;
import mmdm.math;
#include "core/model_asset.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

//   One link a trial turned, as the solver left it: the world matrix and the local that decomposes out of it are the pair
//   a key is written from. limited says this link's own limit box moved the answer on the way, so a residual read off a
//   pose like this one is a limit's doing and not a solver's.
struct IkTrialLink {
    BoneIndex bone = -1;
    Mat4 world;
    Mat4 local;
    bool limited = false;
};

//   One chain of a model's own PMX IK solved towards a world point of the caller's own instead of the one the action puts
//   there: what it came to, how many rounds it took, and the links it turned in the order the constraint lists them.
struct IkTrialSolve {
    bool ok = false;
    std::string problem;
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    int loops = 0;
    std::vector<IkTrialLink> links;
};

//   How a chain that was solved by turning its links reads as an outcome. The reach is read off the goal the caller asked
//   for rather than the point a clamp pulled the solve towards; a solve that settled on its own best round is converged
//   whatever its residual is, because how far it got is the residual's answer and a limit box that stopped it says so in
//   limited; only a solve that spent every round it had without settling reads stalled.
IkSolveOutcome ik_trial_outcome(float residual, float requested_root_to_goal, float chain_length, bool settled);

}
