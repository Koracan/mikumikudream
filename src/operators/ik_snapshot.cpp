module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/gesture_override.h"
#include <cstddef>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

//   Where a chain's goal lives: a bone's own key, or a controller's own track together with the space a track that is
//   not there yet is captured in. The chain is the one answer to which of the two it is.
IkValuePlace the_goals_place(const IkChain &chain) {
    IkValuePlace place;
    place.in_a_bone = chain.goal_home == IkGoalKind::kBone;
    place.name = chain.goal;
    place.capture_bone = chain.capture_bone;
    place.rest = chain.goal_rest;
    return place;
}

//   The space a controller's value lives in: the capture bone's world matrix on this frame, the identity when the plan
//   captures it in no bone at all, which is the space the reading of that value puts it in.
Mat4 capture_world_of(const ModelAsset &asset, const ModelEvaluation &pose, const std::string &capture_bone) {
    if (capture_bone.empty())
        return mat4_identity();
    const BoneIndex bone = asset.skeleton.find(capture_bone);
    if (bone < 0 || static_cast<std::size_t>(bone) >= pose.bones.size())
        return mat4_identity();
    return pose.bones[static_cast<std::size_t>(bone)].world;
}

//   The pose this frame's picture shows, made the goal of one chain: the end bone's world position lands in the goal
//   cell's translation, and - for a goal whose home carries an orientation - the turn that keeps the end bone's
//   orientation lands in its rotation. The write goes through the one door a key is written through, so one call is one
//   key at one frame and one step of the history.
VerdictWith<EditData> ik_snapshot_written(const op::ik_snapshot &args, const EditData &edit, const session::View &view,
                                          const session::EditStack &) {
    const OperatorId op = args.operator_id;
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, static_cast<bool>(args.model), args.model.value_or({}), &model, &why))
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: ")
                                   .literal(why)
                                   .literal("; nothing was written")
                                   .take());
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const Model *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: the model this call names names no file this session parsed,"
                                            " so there is no chain whose goal this pose could become; nothing was"
                                            " written")
                                   .take());
    const long long frame_number =
        args.frame.value_or(static_cast<long long>(frame_this_session_stands_on(edit, view)));
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const std::string token{*args.chain};
    if (token.empty())
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: no chain was named: chain wants the name a reading lists,"
                                            " or that chain's constraint when two chains share one name; nothing was"
                                            " written")
                                   .take());
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                                   .literal(planned.problem)
                                   .literal("; nothing was written")
                                   .take());
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error))
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: ")
                                   .literal(error)
                                   .literal("; nothing was written")
                                   .take());
    const IkChain &chain = chains.chains[which];
    const BoneIndex end = asset->skeleton.find(chain.end_bone);
    if (end < 0)
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: the end bone '")
                                   .literal(chain.end_bone)
                                   .literal("' of the chain '")
                                   .literal(chain.name)
                                   .literal("' is not in model '")
                                   .literal(asset->name)
                                   .literal("'; nothing was written")
                                   .take());
    //   The pose the picture shows is the edit data's own and not a gesture in flight: what a Return lands is a key of
    //   the motion, so a candidate the screen holds is not what this call reads.
    const session::View candidate_view = session::write_candidate(view, GestureOverride{});
    const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, candidate_view, frame);
    if (model >= poses.size())
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: this frame's evaluation carries no row for the model this"
                                            " call names; nothing was written")
                                   .take());
    const ModelEvaluation &pose = poses[model];
    if (static_cast<std::size_t>(end) >= pose.bones.size())
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: the end bone '")
                                   .literal(chain.end_bone)
                                   .literal("' stands in no row of this frame's pose; nothing was written")
                                   .take());
    const Mat4 &end_world = pose.bones[static_cast<std::size_t>(end)].world;
    const Vec3 shown{end_world.m[3], end_world.m[7], end_world.m[11]};
    //   The space this frame's answers were solved in: a goal that hangs on another model's bone stands there, and the
    //   value written for it is the offset in that bone's space.
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const HangingWorld hanging = machine == nullptr ? HangingWorld{} : HangingWorld::of(poses, *machine, model);
    Vec3 value;
    std::string problem;
    if (!ik_value_landing_at(*asset, pose, the_goals_place(chain), shown, &value, problem,
                             machine == nullptr ? nullptr : &hanging))
        return a_refusal(edit, TextBuilder()
                                   .literal(name_of(op))
                                   .literal(": refusing: ")
                                   .literal(problem)
                                   .literal("; nothing was written")
                                   .take());
    BoneKeyNumbers numbers;
    numbers.has_translation = true;
    numbers.translation = value;
    //   A goal that lives in a bone carries a translation and no orientation: a chain the model derives turns its links
    //   and leaves the target bone's own rotation alone, so the orientation the solve keeps is the one the picture shows.
    //   A controller's cell carries one too, and it is the turn the position solve does not already do.
    const bool answers_here =
        chain.goal_home == IkGoalKind::kController && ik_chain_driven_at(chain, held->motion(), frame);
    if (chain.goal_home == IkGoalKind::kController && !answers_here) {
        const IkConstraint *constraint = ik_constraint_named(*planned.plan, chain.constraint);
        if (constraint == nullptr)
            return a_refusal(edit, TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: the plan carries no constraint named '")
                                       .literal(chain.constraint)
                                       .literal("' for the chain '")
                                       .literal(chain.name)
                                       .literal("'; nothing was written")
                                       .take());
        PlannedControllers controllers;
        planned_controllers(*planned.plan, controllers);
        Quat turn;
        if (!ik_turn_keeping_the_shown_pose(held->model_identity(), *asset, held->motion(), controllers, *constraint,
                                            pose, frame, shown, &turn, problem,
                                            machine == nullptr ? nullptr : &hanging))
            return a_refusal(edit, TextBuilder()
                                       .literal(name_of(op))
                                       .literal(": refusing: ")
                                       .literal(problem)
                                       .literal("; nothing was written")
                                       .take());
        numbers.has_rotation = true;
        Mat4 space;
        const bool hangs = machine != nullptr && hanging.world_of_controller(chain.goal, &space);
        numbers.rotation =
            vec4(ik_value_of_turn(turn, hangs ? space : capture_world_of(*asset, pose, chain.capture_bone)));
    }
    ModelCells cells;
    cells.index = model;
    cells.model = held;
    cells.motion = &held->motion();
    cells.asset = asset;
    BoneKeyOutcome outcome = motion_key_written(edit, cells, op, BoneKeyEditKind::Set, chain.goal, frame, numbers);
    if (!outcome.ok)
        return a_refusal(edit, outcome.refusal);
    if (!outcome.changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(*outcome.value));
}

}

MMDM_BIND(ik_snapshot, ik_snapshot_written, nullptr, declare_nothing,
          "make the pose this frame shows the goal of one IK chain, so the chain starts from where the arm "
          "already stands instead of the rest pose: the end bone's world position becomes the goal value's "
          "translation (a derived chain keeps it in that bone's own key, a generated chain in that controller's "
          "own track) and, for a chain whose goal is a controller, the turn that keeps the end bone's orientation "
          "becomes that key's rotation. A frame the chain already answers on keeps the rotation its cell already "
          "says. The write is one key at one frame and one undo step; a cell that already reads exactly this "
          "value writes nothing")

}
}
