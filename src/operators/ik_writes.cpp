#include "operators/ik_writes.h"

#include "core/switch.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/edit_data_write.h"
#include "session/view_write.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The cells one ik_key call may write, as the table spells them. Every cell the call does not name keeps the value
//   this frame already shows, and a call that names no cell at all takes this frame's switch record out.
constexpr const char *kDrivenCell = "driven";
constexpr const char *kGoalCell = "goal";
constexpr const char *kPoleCell = "pole";

//   What one call wrote: the chain it named, the frame, the switch this frame now shows with the bone it lives on, the
//   goal and the pole this frame now names with the home each value lives in, whether this call took the frame's record
//   out, and whether this call landed a cell or the frame already stood there.
struct IkKeyReading {
    std::string model;
    std::string model_name;
    std::string chain;
    std::string constraint;
    FrameIndex frame = 0;
    bool driven = true;
    std::string switch_bone;
    std::string goal;
    std::string goal_home;
    Vec3 goal_value;
    std::string pole;
    std::string pole_home;
    Vec3 pole_value;
    bool cleared = false;
    bool written = false;
};

void write_ik_key_data(OperatorData &data, const IkKeyReading &reading) {
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("chain").text(reading.chain);
    data.key("constraint").text(reading.constraint);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("driven").truth(reading.driven);
    data.key("switch_bone").text(reading.switch_bone);
    data.key("goal").text(reading.goal);
    data.key("goal_home").text(reading.goal_home);
    data.key("goal_value").begin_array();
    data.number(reading.goal_value.x);
    data.number(reading.goal_value.y);
    data.number(reading.goal_value.z);
    data.end_array();
    data.key("pole").text(reading.pole);
    data.key("pole_home").text(reading.pole_home);
    data.key("pole_value").begin_array();
    data.number(reading.pole_value.x);
    data.number(reading.pole_value.y);
    data.number(reading.pole_value.z);
    data.end_array();
    if (reading.written)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
    if (reading.cleared)
        data.key("cleared").truth(true);
}

//   Where one of a chain's two values lives: a bone's own key, or a controller's own track together with the space a
//   track that is not there yet is captured in. The chain is the one answer to which of the two it is.
IkValuePlace value_place_of(const IkChain &chain, bool pole) {
    IkValuePlace place;
    place.in_a_bone = !pole && chain.goal_home == IkGoalKind::kBone;
    place.name = pole ? chain.pole : chain.goal;
    place.capture_bone = chain.capture_bone;
    place.rest = pole ? chain.pole_rest : chain.goal_rest;
    return place;
}

//   One value cell of one call: the world point it names is converted into the value that cell's home carries, the write
//   goes through the family's own door (a bone key keeps its curves, a controller track keeps its capture), and a home
//   that already carries that value writes nothing.
struct ValueLanded {
    bool ok = true;
    bool changed = false;
    //   The value that landed in the cell's home (a bone key's translation or a controller key's offset), which is what
    //   the answer hands on whether or not this call is the one that put it there.
    Vec3 landed;
    std::string problem;
    EditData value;
};

ValueLanded land_a_value(const ModelAsset &asset, const EditData &current, std::size_t model,
                         const ModelEvaluation &pose, FrameIndex frame, const IkValuePlace &place, const Vec3 &world) {
    ValueLanded out;
    out.value = current;
    const ModelValue *held = current.model_at(model);
    if (held == nullptr) {
        out.ok = false;
        out.problem = "ik_key: refusing: the model this call names names no model of this value; nothing was written";
        return out;
    }
    Vec3 value;
    std::string why;
    if (!ik_value_landing_at(asset, pose, place, world, &value, why)) {
        out.ok = false;
        out.problem = "ik_key: refusing: " + why + "; nothing was written";
        return out;
    }
    out.landed = value;
    if (place.in_a_bone) {
        ModelCells cells;
        cells.index = model;
        cells.model = held;
        cells.motion = &held->motion();
        cells.asset = &asset;
        BoneKeyNumbers numbers;
        numbers.has_translation = true;
        numbers.translation = value;
        const BoneKeyOutcome outcome =
            bone_key_written(current, cells, "ik_key", BoneKeyEditKind::Set, place.name, frame, numbers);
        if (!outcome.ok) {
            out.ok = false;
            out.problem = outcome.refusal;
            return out;
        }
        out.changed = outcome.changed;
        if (outcome.changed && outcome.value.has_value())
            out.value = std::move(*outcome.value);
        return out;
    }
    const ControllerTrackValue *track = find_controller_track(held->motion(), place.name);
    const std::size_t count = track != nullptr ? track->keyframes.count_at(frame) : 0;
    if (count >= 2) {
        out.ok = false;
        out.problem = "ik_key: refusing: the controller '" + place.name + "' has " + std::to_string(count) +
                      " keys at frame " + std::to_string(frame) +
                      ", so the value there is ambiguous and this call does not pick one for you; nothing was"
                      " written";
        return out;
    }
    BoneKeyframe key;
    if (count != 0) {
        key = *track->keyframes.find(frame);
        if (key.translation.x == value.x && key.translation.y == value.y && key.translation.z == value.z)
            return out;
        key.translation = value;
    } else {
        SampledController sampled;
        sample_controller_track(held->motion(), place.name, frame, &sampled);
        key.frame = frame;
        key.translation = value;
        key.rotation = sampled.rotation;
    }
    ControllerKeyWrite write;
    write.model = model;
    write.name = place.name;
    write.has_track = true;
    write.frame = frame;
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_controller_key_written(current, write);
    if (!written.landed()) {
        out.ok = false;
        out.problem = "ik_key: refusing: " + written.problem + "; nothing was written";
        return out;
    }
    out.changed = true;
    out.value = std::move(written.value);
    return out;
}

} // namespace

//   One chain on one frame: the cells this call names are written, the cells it leaves out keep what the frame shows,
//   and a call that asks for the state the frame already has moves nothing. The switch is the motion's own IK track for
//   the bone the chain reports as its switch bone; the goal and the pole are world points this layer converts into the
//   value their home carries, and a controller whose track is not there yet grows one from the plan's capture.
AnswerWith<EditData> ik_key_written(const Params &params, OperatorData data, const EditData &edit,
                                    const session::View &view, const session::EditStack &) {
    const std::string op = "ik_key";
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(edit, op + ": refusing: " + why + "; nothing was written");
    const long long frame_number = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const std::string token{param_text(params, "chain")};
    if (token.empty() || token == reserved_none_text())
        return a_refusal(edit, op + ": refusing: no chain was named: --chain wants the name a reading lists, or that"
                                    " chain's constraint when two chains share one name; nothing was written");
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return a_refusal(edit, op + ": refusing: the model this call names names no file this session parsed, so there"
                                    " is no chain to write; nothing was written");
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr)
        return a_refusal(edit, op + ": refusing: this model's own PMX IK cannot be read as a chain: " +
                                   planned.problem + "; nothing was written");
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    PlannedControllers controllers;
    planned_controllers(*planned.plan, controllers);
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error))
        return a_refusal(edit, op + ": refusing: " + error + "; nothing was written");
    const IkChain &chain = chains.chains[which];
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const MotionValue &motion = held->motion();
    const bool names_driven = param_named(params, kDrivenCell);
    const bool names_goal = param_named(params, kGoalCell);
    const bool names_pole = param_named(params, kPoleCell);
    //   一格也不点名就是清掉这一帧的开关记录：记录不在，链从这一帧起回到"没有记录就是开"。
    const bool clearing = !names_driven && !names_goal && !names_pole;
    if (names_pole && chain.pole.empty())
        return a_refusal(edit, op + ": refusing: the chain '" + chain.name +
                                   "' has no pole: a chain the model derives carries an IK target and no polar"
                                   " vector; nothing was written");
    const NumbersView goal_numbers = param_numbers(params, kGoalCell);
    const NumbersView pole_numbers = param_numbers(params, kPoleCell);
    if (names_goal && goal_numbers.size() != 3)
        return a_refusal(edit, op + ": refusing: --goal must be three world coordinates (x, y, z), got " +
                                   std::to_string(goal_numbers.size()) + "; nothing was written");
    if (names_pole && pole_numbers.size() != 3)
        return a_refusal(edit, op + ": refusing: --pole must be three world coordinates (x, y, z), got " +
                                   std::to_string(pole_numbers.size()) + "; nothing was written");
    //   值格的换算读的是文档这一帧的姿态（手势候选是屏幕上的那一份，不在文档里）：只有命名了值格才付这一次求值。
    const ModelEvaluation *pose = nullptr;
    if (names_goal || names_pole) {
        const session::View document_view = session::write_candidate(view, GestureOverride{});
        const std::vector<ModelEvaluation> &poses = derived_store().pose_at(edit, document_view, frame);
        if (model >= poses.size())
            return a_refusal(edit, op + ": refusing: this frame's evaluation carries no row for the model this call"
                                        " names; nothing was written");
        pose = &poses[model];
    }

    EditData next = edit;
    bool changed = false;
    Vec3 goal_value = read_controller_value(*asset, motion, controllers, chain.goal, frame).value;
    Vec3 pole_value =
        chain.pole.empty() ? Vec3{} : read_controller_value(*asset, motion, controllers, chain.pole, frame).value;
    if (names_goal) {
        ValueLanded landed = land_a_value(*asset, next, model, *pose, frame, value_place_of(chain, false),
                                          Vec3{static_cast<float>(goal_numbers[0]), static_cast<float>(goal_numbers[1]),
                                               static_cast<float>(goal_numbers[2])});
        if (!landed.ok)
            return a_refusal(edit, landed.problem);
        goal_value = landed.landed;
        changed = landed.changed;
        if (landed.changed)
            next = std::move(landed.value);
    }
    if (names_pole) {
        ValueLanded landed = land_a_value(*asset, next, model, *pose, frame, value_place_of(chain, true),
                                          Vec3{static_cast<float>(pole_numbers[0]), static_cast<float>(pole_numbers[1]),
                                               static_cast<float>(pole_numbers[2])});
        if (!landed.ok)
            return a_refusal(edit, landed.problem);
        pole_value = landed.landed;
        changed = changed || landed.changed;
        if (landed.changed)
            next = std::move(landed.value);
    }

    const bool now = read_ik_switch(*asset, held->motion(), chain.switch_bone, frame).enabled;
    IkKeyReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.chain = chain.name;
    reading.constraint = chain.constraint;
    reading.frame = frame;
    reading.switch_bone = chain.switch_bone;
    reading.goal = chain.goal;
    reading.goal_home = ik_goal_kind_name(chain.goal_home);
    reading.goal_value = goal_value;
    reading.pole = chain.pole;
    reading.pole_home = chain.pole.empty() ? std::string() : ik_goal_kind_name(IkGoalKind::kController);
    reading.pole_value = pole_value;
    reading.driven = names_driven ? param_switch(params, kDrivenCell) : now;
    if (clearing) {
        IkSwitchWrite write;
        write.model = model;
        write.bone = chain.switch_bone;
        write.frame = frame;
        write.has_key = false;
        WrittenEdit written = an_ik_switch_written(next, write);
        if (!written.landed())
            return a_refusal(edit, op + ": refusing: this frame's switch record on '" + chain.switch_bone +
                                       "' could not be cleared: " + written.problem + "; nothing was written");
        next = std::move(written.value);
        changed = true;
        reading.cleared = true;
        //   清掉之后这一帧读的是剩下那些记录说的值：这一格答的是这一帧的样子，不是这次请求的样子。
        const MotionValue *left = next.motion_of(model);
        reading.driven = left != nullptr ? read_ik_switch(*asset, *left, chain.switch_bone, frame).enabled : now;
    } else if (names_driven && reading.driven != now) {
        IkSwitchWrite write;
        write.model = model;
        write.bone = chain.switch_bone;
        write.frame = frame;
        write.has_key = true;
        write.key.frame = frame;
        write.key.enabled = reading.driven;
        WrittenEdit written = an_ik_switch_written(next, write);
        if (!written.landed())
            return a_refusal(edit, op + ": refusing: the switch of '" + chain.switch_bone + "' at frame " +
                                       std::to_string(frame) + " could not be written: " + written.problem +
                                       "; nothing was written");
        next = std::move(written.value);
        changed = true;
    }
    reading.written = changed;
    write_ik_key_data(data, reading);
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(next));
}

namespace {

//   The switch of the chain one selection carries the cell of, on one frame: the selected bone or goal controller says
//   which chain (the plan's own answer, so no caller names a chain), and the write goes through the one door that owns a
//   switch record. A selection that is no chain's goal, or a frame the caller puts outside the timeline, is refused by
//   name; nothing else is written.
AnswerWith<EditData> switch_set_by_the_selection(const Params &params, OperatorData data, const EditData &edit,
                                                 const session::View &view, const session::EditStack &history) {
    const std::string op = "ik_switch_set";
    if (edit.models() == 0)
        return a_refusal(edit, op + ": refusing: this scene holds no model, so no bone of it switches a chain; nothing"
                                    " was written");
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present || standing.index >= edit.models())
        return a_refusal(edit, op + ": refusing: the selection stands on no model of this scene, so there is no chain"
                                    " its bone could switch; nothing was written");
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, standing.index);
    if (asset == nullptr)
        return a_refusal(edit, op + ": refusing: the model this session stands on names no file this session parsed, so"
                                    " there is no chain to switch; nothing was written");
    const BoneIndex bone = view.selection().main_bone();
    const bool a_bone_stands = bone >= 0 && static_cast<std::size_t>(bone) < asset->skeleton.bones.size();
    if (!a_bone_stands && view.selection().controller.empty())
        return a_refusal(edit, op + ": refusing: NO BONE IS SELECTED - a switch belongs to the chain whose goal is the"
                                    " selected bone, or whose goal is the selected controller; nothing was written");
    const std::string bone_name =
        a_bone_stands ? asset->skeleton.bones[static_cast<std::size_t>(bone)].name : std::string();
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr)
        return a_refusal(edit, op + ": refusing: this model's own IK cannot be read as chains: " + planned.problem +
                                   "; nothing was written");
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    const IkChain *chain = chain_of_the_switch_cell(view, *asset, chains);
    if (chain == nullptr)
        return a_refusal(edit, op + ": refusing: " +
                                   (a_bone_stands ? "the selected bone '" + bone_name +
                                                        "' is no chain's goal of this model, so its switch cell"
                                                        " stands nowhere"
                                                  : "the selected controller '" + view.selection().controller +
                                                        "' is no chain's goal of this model") +
                                   ", so there is no record to write; nothing was written");
    const FrameIndex frame = param_named(params, "frame") ? static_cast<FrameIndex>(param_integer(params, "frame"))
                                                          : frame_this_session_stands_on(edit, view);
    if (const std::string outside = frame_refused(op, static_cast<long long>(frame)); !outside.empty())
        return a_refusal(edit, outside);
    const Operator &key_op = operator_named("ik_key");
    const std::string token = ik_chain_token(chains, *chain);
    Params key;
    put_param(key, key_op, "chain", token);
    put_param(key, key_op, "frame", static_cast<long long>(frame));
    put_param(key, key_op, "driven", param_switch(params, "driven"));
    return ik_key_written(key, data, edit, view, history);
}

using IkKeyWrite = decltype(&ik_key_written);
using SwitchWrite = decltype(&switch_set_by_the_selection);

//   The face and the form are read off the implementations and never written in a declaration: either of these two may
//   write the edit data, and neither writes the view or the history nor touches a cell of this layer's state.
static_assert(writes_of_implementation<IkKeyWrite> == Writes{true, false, false});
static_assert(writes_of_implementation<SwitchWrite> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<IkKeyWrite>);
static_assert(!touches_state_of_implementation<SwitchWrite>);

template <class Implementation> Operator a_rule_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

}

void register_ik_writes() {
    Operator key = a_rule_write("ik_key", ik_key_written);
    key.summary =
        "write the cells of one IK chain on one frame that this call names: driven=true makes that frame IK driven,"
        " driven=false switches it off (the switch is the motion's own IK track for the bone the chain reports as its"
        " switch_bone, so a frame with no record for it is driven); goal and pole are world points, put into the value"
        " each one's home carries - a chain the model derives keeps its goal in that bone's own key, a generated chain"
        " keeps both in their own controller tracks, and the first write brings a track that is not there yet. A cell"
        " this call does not name keeps the value this frame already shows, and asking for the state the frame already"
        " has writes nothing (no_op); written says this call landed a cell. A call that names no cell at all takes this"
        " frame's switch record out (cleared), so the chain reads on from that frame the way a track with no record"
        " does, and driven is the state the frame reads after the call."
        " ik_key(chain, frame, driven=true|false, goal=x,y,z, pole=x,y,z)";
    key.params = {
        OperatorParam{"chain", true,
                      "which chain this call is about: the name ik_chains lists, or that chain's constraint when two"
                      " chains share one name",
                      "", ParamType::Text},
        OperatorParam{"frame", true, "the frame whose cells this call writes", "", ParamType::Integer},
        OperatorParam{"driven", false,
                      "true = this frame is driven by that chain's IK, false = it is not; left out means keep what the"
                      " frame shows, and a call that names no cell at all clears this frame's record instead",
                      "true,false", ParamType::Switch},
        OperatorParam{
            "goal", false,
            "the world point (x, y, z) this frame's goal is put on: a chain the model derives keeps it in that"
            " bone's own key, a generated chain in that controller's own track (created by this write when it"
            " is not there yet); left out means keep the point this frame already shows",
            "", ParamType::Numbers, 3},
        OperatorParam{"pole", false,
                      "the world point (x, y, z) this frame's pole is put on (a generated chain only, in that"
                      " controller's own track); left out means keep the point this frame already shows",
                      "", ParamType::Numbers, 3},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    key.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkKeyReading written;
        written.written = true;
        write_ik_key_data(data, written);
        IkKeyReading left_alone;
        write_ik_key_data(data, left_alone);
        IkKeyReading cleared;
        cleared.cleared = true;
        write_ik_key_data(data, cleared);
    };
    add_operator(key);

    Operator switch_set{"ik_switch_set", OperatorVisibility::Internal};
    switch_set.set_implementation(switch_set_by_the_selection);
    switch_set.summary =
        "set the IK switch of the chain whose goal the selection is, on the frame this call names (the session's own"
        " frame when it names none): the selected bone or goal controller says which chain, so no caller names one, and"
        " the record is the motion's own IK track for that chain's switch bone - the one ik_key writes. Asking for the"
        " state the frame already has writes nothing"
        " (no_op); written says this call landed the record. ik_switch_set(driven=true|false, frame=)";
    switch_set.params = {
        OperatorParam{"driven", true, "true = this frame is driven by that chain's IK, false = it is not", "true,false",
                      ParamType::Switch},
        OperatorParam{"frame", false,
                      "the frame this switch is written on; left out means the frame the session stands on", "",
                      ParamType::Integer}};
    switch_set.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkKeyReading written;
        written.written = true;
        write_ik_key_data(data, written);
        IkKeyReading left_alone;
        write_ik_key_data(data, left_alone);
    };
    add_operator(switch_set);
}

}
}
