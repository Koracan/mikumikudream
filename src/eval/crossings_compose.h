#pragma once

#include "core/key_types.h"
#include "core/math.h"
#include "core/model_asset.h"
#include "eval/skeleton_evaluator.h"
#include "eval/world_walk.h"

#include <cstddef>
#include <span>
#include <vector>

namespace mmdm {

//   One candidate turn as the composition reads it: the bone, and the rotation that replaces that bone's own settled
//   animation. It is the same number the evaluation door reads out of a gesture candidate, so a turn is one thing on both
//   paths.
struct ComposedTurn {
    BoneIndex bone = -1;
    Quat rotation;
};

//   One enabled IK block of a skeleton, as the solve reads it: the bone whose own world is the goal the chain reaches for,
//   the target it reaches with, and the links it turns.
struct ComposedIkBlock {
    BoneIndex goal = -1;
    BoneIndex target = -1;
    std::vector<BoneIndex> links;
};

//   The three relations that turn one bone's numbers into another's, read off the skeleton, and the two things one frame
//   adds to them: the bones that frame's physics wrote back, and the bones that hang on a bone of another model. A bone in
//   none of them is a function of its own settled numbers and of the turn above it, and one in any of them is not.
struct ComposedReverse {
    std::vector<ComposedIkBlock> ik_blocks;
    //   This bone appends another's rotation or translation (the skeleton's own append source, not the parent link).
    std::vector<char> appends;
    //   An enabled IK block turns this bone as a link, which is what the append formulas read off their source.
    std::vector<char> driven;
    std::vector<char> written_back;
    std::vector<char> hangs;
};

//   One per bone, in bone order; the write-back rows are the whole table's and only this model's are read.
ComposedReverse the_reverse_dependencies_of(const DeformSkeleton &skeleton,
                                            std::span<const WorldWrittenRow> written_back, std::size_t model,
                                            std::span<const int> hanging_of_bone);

//   A candidate pose composed onto one frame: the world matrices, or the bones that have to come from the evaluation door
//   instead. The two are never mixed: a bone whose numbers this layer cannot reproduce makes its whole subtree, and every
//   bone that appends it, unreproducible too, so a non-zero from_the_door is a refusal to answer at all.
struct ComposedWorlds {
    std::vector<Mat4> world;
    std::size_t from_the_door = 0;
    //   One flag per bone, and the fact the lazy skin is read off: the bones a turn, an append or an IK solve touches,
    //   together with everything below them. A bone this leaves clear carries the settled world matrix bit for bit, so a
    //   vertex weighted to no flagged bone stands where the frame already left it.
    std::vector<char> moved;
};

void compose_the_candidate_pose(const DeformSkeleton &skeleton, std::span<const BonePose> settled,
                                std::span<const ComposedTurn> turns, const ComposedReverse &reverse,
                                ComposedWorlds *out);

}
