#include "operators/ik_snapshot.h"

#include "core/gesture_override.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/ik_shown.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/view_write.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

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

//   The constraint one chain is solved by: a name the plan spells once, in the half its own PMX IK derives or in the
//   half this tool plans.
const IkConstraint *constraint_named(const IkChainPlan &plan, const std::string &name) {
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

//   Whether this frame is one the chain answers on: a bone's value stands on every frame, a controller's only while its
//   own track carries a key, and the chain's switch has to say on - the two facts ik_chains reports as driven.
bool the_chain_answers_here(const ModelAsset &asset, const MotionValue &motion, const IkChain &chain,
                            FrameIndex frame) {
    if (!read_ik_switch(asset, motion, chain.switch_bone, frame).enabled)
        return false;
    return chain.goal_home == IkGoalKind::kBone || find_controller_track(motion, chain.goal) != nullptr;
}

//   What one call wrote: the chain it named, the cell it landed the value in and the two halves of that value. A goal
//   whose home carries an orientation keeps the turn the cell already says when this frame is one the chain answers on,
//   and receives the turn the shown pose asks for otherwise.
struct IkSnapshotReading {
    std::string model;
    std::string model_name;
    std::string chain;
    std::string constraint;
    std::string end_bone;
    FrameIndex frame = 0;
    std::string goal;
    std::string goal_home;
    Vec3 goal_value;
    bool has_rotation = false;
    Vec4 rotation;
    bool kept_rotation = false;
    bool written = false;
};

void write_ik_snapshot_data(OperatorData &data, const IkSnapshotReading &reading) {
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("chain").text(reading.chain);
    data.key("constraint").text(reading.constraint);
    data.key("end_bone").text(reading.end_bone);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("goal").text(reading.goal);
    data.key("goal_home").text(reading.goal_home);
    data.key("goal_value").begin_array();
    data.number(reading.goal_value.x);
    data.number(reading.goal_value.y);
    data.number(reading.goal_value.z);
    data.end_array();
    if (reading.has_rotation) {
        data.key("rotation").begin_array();
        data.number(reading.rotation.x);
        data.number(reading.rotation.y);
        data.number(reading.rotation.z);
        data.number(reading.rotation.w);
        data.end_array();
    }
    if (reading.kept_rotation)
        data.key("kept_rotation").truth(true);
    if (reading.written)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   The pose this frame's picture shows, made the goal of one chain: the end bone's world position lands in the goal
//   cell's translation, and - for a goal whose home carries an orientation - the turn that keeps the end bone's
//   orientation lands in its rotation. The write goes through the one door a key is written through, so one call is one
//   key at one frame and one step of the history.
AnswerWith<EditData> ik_snapshot_written(const Params &params, OperatorData data, const EditData &edit,
                                         const session::View &view, const session::EditStack &) {
    const std::string op = "ik_snapshot";
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(
            edit,
            TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was written").take());
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the model this call names names no file this session parsed,"
                                            " so there is no chain whose goal this pose could become; nothing was"
                                            " written")
                                   .take());
    const long long frame_number = param_named(params, "frame")
                                       ? param_integer(params, "frame")
                                       : static_cast<long long>(frame_this_session_stands_on(edit, view));
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const std::string token{param_text(params, "chain")};
    if (token.empty())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: no chain was named: --chain wants the name a reading lists,"
                                            " or that chain's constraint when two chains share one name; nothing was"
                                            " written")
                                   .take());
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: this model's own PMX IK cannot be read as a chain: ")
                                   .literal(planned.problem)
                                   .literal("; nothing was written")
                                   .take());
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error))
        return a_refusal(
            edit,
            TextBuilder().literal(op).literal(": refusing: ").literal(error).literal("; nothing was written").take());
    const IkChain &chain = chains.chains[which];
    const BoneIndex end = asset->skeleton.find(chain.end_bone);
    if (end < 0)
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the end bone '")
                                   .literal(chain.end_bone)
                                   .literal("' of the chain '")
                                   .literal(chain.name)
                                   .literal("' is not in model '")
                                   .literal(asset->name)
                                   .literal("'; nothing was written")
                                   .take());
    //   The pose the picture shows is the document's own and not a gesture in flight: what a Return lands is a key of
    //   the motion, so a candidate the screen holds is not what this call reads.
    const session::View document_view = session::write_candidate(view, GestureOverride{});
    const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, document_view, frame);
    if (model >= poses.size())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: this frame's evaluation carries no row for the model this"
                                            " call names; nothing was written")
                                   .take());
    const ModelEvaluation &pose = poses[model];
    if (static_cast<std::size_t>(end) >= pose.bones.size())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the end bone '")
                                   .literal(chain.end_bone)
                                   .literal("' stands in no row of this frame's pose; nothing was written")
                                   .take());
    const Mat4 &end_world = pose.bones[static_cast<std::size_t>(end)].world;
    const Vec3 shown{end_world.m[3], end_world.m[7], end_world.m[11]};
    //   The space this frame's answers were solved in: a goal that hangs on another model's bone stands there, and the
    //   value written for it is the offset in that bone's space.
    const SkeletonEvaluator *machine = derived_store().rig_machine();
    const HangingControllerWorld hanging =
        machine == nullptr ? HangingControllerWorld{} : HangingControllerWorld::of(poses, *machine, model);
    Vec3 value;
    std::string problem;
    if (!ik_value_landing_at(*asset, pose, the_goals_place(chain), shown, &value, problem,
                             machine == nullptr ? nullptr : &hanging))
        return a_refusal(
            edit,
            TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was written").take());
    BoneKeyNumbers numbers;
    numbers.has_translation = true;
    numbers.translation = value;
    IkSnapshotReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.chain = chain.name;
    reading.constraint = chain.constraint;
    reading.end_bone = chain.end_bone;
    reading.frame = frame;
    reading.goal = chain.goal;
    reading.goal_home = ik_goal_kind_name(chain.goal_home);
    reading.goal_value = value;
    //   A goal that lives in a bone carries a translation and no orientation: a chain the model derives turns its links
    //   and leaves the target bone's own rotation alone, so the orientation the solve keeps is the one the picture shows.
    //   A controller's cell carries one too, and it is the turn the position solve does not already do.
    const bool answers_here =
        chain.goal_home == IkGoalKind::kController && the_chain_answers_here(*asset, held->motion(), chain, frame);
    reading.kept_rotation = answers_here;
    if (chain.goal_home == IkGoalKind::kController && !answers_here) {
        const IkConstraint *constraint = constraint_named(*planned.plan, chain.constraint);
        if (constraint == nullptr)
            return a_refusal(edit, TextBuilder()
                                       .literal(op)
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
                                       .literal(op)
                                       .literal(": refusing: ")
                                       .literal(problem)
                                       .literal("; nothing was written")
                                       .take());
        numbers.has_rotation = true;
        Mat4 space;
        const bool hangs = machine != nullptr && hanging.world_of(chain.goal, &space);
        numbers.rotation =
            vec4(ik_value_of_turn(turn, hangs ? space : capture_world_of(*asset, pose, chain.capture_bone)));
        reading.has_rotation = true;
        reading.rotation = numbers.rotation;
    }
    ModelCells cells;
    cells.index = model;
    cells.model = held;
    cells.motion = &held->motion();
    cells.asset = asset;
    BoneKeyOutcome outcome = motion_key_written(edit, cells, op, BoneKeyEditKind::Set, chain.goal, frame, numbers);
    if (!outcome.ok)
        return a_refusal(edit, outcome.refusal);
    reading.written = outcome.changed;
    write_ik_snapshot_data(data, reading);
    if (!outcome.changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(*outcome.value));
}

using SnapshotWrite = decltype(&ik_snapshot_written);

//   The face is read off the implementation and never written in a declaration: this call writes the edit data and
//   neither the view nor the history, and it touches no cell of this layer's state.
static_assert(writes_of_implementation<SnapshotWrite> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<SnapshotWrite>);

template <class Implementation> Operator a_snapshot_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

}

void register_ik_snapshot() {
    Operator snapshot = a_snapshot_write("ik_snapshot", ik_snapshot_written);
    snapshot.summary =
        "make the pose this frame shows the goal of one IK chain, so the chain starts from where the arm already stands"
        " instead of from the rest pose: the end bone's world position becomes the goal value's translation (a chain the"
        " model derives keeps it in that bone's own key, a generated chain in that controller's own track) and, for a"
        " chain whose goal is a controller, the turn that keeps the end bone's orientation becomes that key's rotation."
        " A frame the chain already answers on keeps the rotation its cell already says, because the pose shown there"
        " already is the chain's answer. The value goes through the door a motion key is written through, so one call is"
        " one key at one frame and one step of the undo stack; no_op means the cell already read exactly this value:"
        " ik_snapshot(chain, frame, model)";
    snapshot.params = {
        OperatorParam{"chain", true,
                      "which chain this call is about: the name ik_chains lists, or that chain's constraint when two"
                      " chains share one name",
                      "", ParamType::Text},
        OperatorParam{"frame", false,
                      "the frame whose pose becomes the goal; left out means the frame the session stands on, which is"
                      " the pose the picture shows",
                      "", ParamType::Integer},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    snapshot.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkSnapshotReading written;
        written.written = true;
        written.has_rotation = true;
        write_ik_snapshot_data(data, written);
        IkSnapshotReading kept;
        kept.kept_rotation = true;
        write_ik_snapshot_data(data, kept);
    };
    add_operator(snapshot);
}

}
}
