module;

#include <string>
#include <vector>

module mmdm.motion;

namespace mmdm {

IkSolveOutcome ik_trial_outcome(float residual, float requested_root_to_goal, float chain_length, bool settled) {
    if (requested_root_to_goal > chain_length + kIkSolvedDistance)
        return IkSolveOutcome::kUnreachable;
    if (residual <= kIkSolvedDistance)
        return IkSolveOutcome::kConverged;
    return settled ? IkSolveOutcome::kConverged : IkSolveOutcome::kStalled;
}

}
