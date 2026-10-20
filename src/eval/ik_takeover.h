#pragma once

#include "core/scene.h"
#include "eval/ik_constraint_graph.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct IkTakeoverFrameState {
    FrameIndex frame = 0;
    bool already_taken_over = false;
};

struct IkTakeoverOutcome {
    bool ok = true;
    bool refused = false;
    std::string message;
    std::vector<IkTakeoverFrameState> frames;
    std::size_t newly_taken_over = 0;
    std::size_t taken_over = 0;
};

IkTakeoverOutcome ik_takeover_mark_frames(IkConstraintGraph &graph, const std::vector<FrameIndex> &frames,
                                          bool has_goal, const Vec3 &goal);

bool ik_takeover_resolve_subject(const IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                 const std::string &token, std::size_t &out_constraint, BoneIndex &out_ik_bone,
                                 std::string &error);

std::string ik_takeover_ik_off_message(const DeformSkeleton &skeleton, const IkConstraintGraph &graph,
                                       std::size_t constraint, BoneIndex ik_bone, FrameIndex frame);

}
