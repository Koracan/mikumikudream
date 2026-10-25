#include "eval/ik_takeover.h"

#include "eval/ik_cli_text.h"
#include "eval/ik_pose.h"
#include "mmd/names.h"

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string constraint_name_list(const IkConstraintGraph &graph, std::size_t cap = 8) {
    std::string text;
    const std::size_t shown = std::min(cap, graph.constraints.size());
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "[" + std::to_string(i) + "] '" + graph.constraints[i].name + "'";
    }
    if (graph.constraints.size() > shown) {
        text += ", ... (" + std::to_string(graph.constraints.size() - shown) + " more)";
    }
    return text;
}

}

IkTakeoverOutcome ik_takeover_mark_frames(IkConstraintGraph &graph, const std::vector<FrameIndex> &frames,
                                          bool has_goal, const Vec3 &goal) {
    IkTakeoverOutcome out;
    std::vector<FrameIndex> ordered = frames;
    std::sort(ordered.begin(), ordered.end());
    ordered.erase(std::unique(ordered.begin(), ordered.end()), ordered.end());
    for (FrameIndex frame : ordered) {
        IkTakeoverFrameState state;
        state.frame = frame;
        state.already_taken_over = graph.covered(frame);
        graph.mark(frame, has_goal, goal);
        if (!state.already_taken_over)
            out.newly_taken_over++;
        out.frames.push_back(state);
    }
    out.taken_over = graph.takeover.size();
    return out;
}

bool ik_takeover_resolve_subject(const IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                 const std::string &raw_token, std::size_t &out_constraint, BoneIndex &out_ik_bone,
                                 std::string &error) {
    out_constraint = 0;
    out_ik_bone = -1;
    const std::string token = ik_trim(raw_token);
    if (token.empty()) {
        error = std::string("no chain was named: --chain wants the IK bone's own name (e.g. the model's '") +
                mmd::names::kMmdBoneLeftLegIk + "'), a constraint name, or a constraint index";
        return false;
    }
    if (graph.constraints.empty()) {
        error = "the session's constraint graph has no constraint at all: there is no chain to take over";
        return false;
    }

    std::vector<std::size_t> matches;
    long long index = 0;
    if (ik_parse_int(token, index)) {
        if (index < 0 || static_cast<std::size_t>(index) >= graph.constraints.size()) {
            error = "constraint index " + std::to_string(index) + " is out of range: the graph has " +
                    std::to_string(graph.constraints.size()) + " constraint(s) [" + constraint_name_list(graph) + "]";
            return false;
        }
        matches.push_back(static_cast<std::size_t>(index));
    } else {
        for (std::size_t i = 0; i < graph.constraints.size(); i++) {
            if (graph.constraints[i].name == token)
                matches.push_back(i);
        }
        if (matches.empty()) {
            for (std::size_t i = 0; i < graph.constraints.size(); i++) {
                const BoneIndex goal = graph.constraints[i].goal_bone;
                if (goal < 0 || static_cast<std::size_t>(goal) >= skeleton.bones.size())
                    continue;
                if (skeleton.bones[static_cast<std::size_t>(goal)].name == token)
                    matches.push_back(i);
            }
        }
        if (matches.empty()) {
            error = "no chain in this constraint graph matches '" + token + "': the graph has " +
                    std::to_string(graph.constraints.size()) + " constraint(s) [" + constraint_name_list(graph) +
                    "] -- name the IK bone whose handle you grabbed";
            return false;
        }
        if (matches.size() > 1) {
            std::string indices;
            for (std::size_t i = 0; i < matches.size(); i++) {
                indices += (i == 0 ? "" : ", ") + std::to_string(matches[i]);
            }
            error = "'" + token + "' matches " + std::to_string(matches.size()) +
                    " constraints in this graph (indices " + indices +
                    "): refusing to pick one for you -- pass the constraint index";
            return false;
        }
    }

    const IkConstraint &constraint = graph.constraints[matches[0]];
    const BoneIndex goal = constraint.goal_bone;
    if (goal < 0) {
        error = "the constraint '" + constraint.name +
                "' has an explicit goal POINT (goal_bone == -1), so it is not "
                "attached to any IK bone: grabbing an IK bone's handle cannot be about it (key the IK bone and use "
                "the headless entry, or rebuild the graph with ik_graph_from_model)";
        return false;
    }
    if (static_cast<std::size_t>(goal) >= skeleton.bones.size()) {
        error = "the constraint '" + constraint.name + "' names goal bone " + std::to_string(goal) +
                ", which is not in this model (" + std::to_string(skeleton.bones.size()) + " bones)";
        return false;
    }
    if (!skeleton.bones[static_cast<std::size_t>(goal)].ik.enabled) {
        error = "the constraint '" + constraint.name + "' hangs off " + ik_bone_label(skeleton, goal) +
                ", which is not an IK bone of this model (BoneIk::enabled == false): the gesture 'grab the IK bone's "
                "translate handle' has nothing to drive here";
        return false;
    }
    out_constraint = matches[0];
    out_ik_bone = goal;
    return true;
}

std::string ik_takeover_ik_off_message(const DeformSkeleton &skeleton, const IkConstraintGraph &graph,
                                       std::size_t constraint, BoneIndex ik_bone, FrameIndex frame) {
    const BoneIk &ik = skeleton.bones[static_cast<std::size_t>(ik_bone)].ik;
    std::string joints;
    for (std::size_t i = 0; i < graph.constraints[constraint].links.size(); i++) {
        joints += (i == 0 ? "" : ", ") + ik_bone_label(skeleton, graph.constraints[constraint].links[i].bone);
    }
    std::string text = "ik_takeover: refusing to take frame " + std::to_string(frame) + " over through " +
                       ik_bone_label(skeleton, ik_bone) +
                       ": this motion has that IK SWITCHED OFF at this frame, and "
                       "a bone only drives its chain while its IK is enabled (skeleton_evaluator.cpp:432-434 skips "
                       "the solve and leaves the link's ik_rotate at identity). Taking the frame over would record a "
                       "goal nothing is driving -- the bone handle moves on screen and the picture does not change, "
                       "which is exactly the silent no-op ticket 19 forbids. That IK drives [" +
                       joints + "] toward " + ik_bone_label(skeleton, ik.target) +
                       "; the state comes from this motion's IK track (motion_sampler.h:60: a bone with no record "
                       "for it is ON). Key the frame where you want the pose, or switch this IK on at this frame "
                       "first -- NOTHING was written (the constraint graph is unchanged)";
    return text;
}

}
