#include "operators/ik_writes.h"

#include "core/switch.h"
#include "eval/ik_chains.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"

#include <cstddef>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

//   The one cell an ik_key call writes, as the table spells it. A call that names no cell at all takes this frame's
//   switch record out.
constexpr const char *kDrivenCell = "driven";

//   What one call wrote: the chain it named, the frame, the switch this frame now shows with the bone its record lives
//   on, whether this call took the frame's record out, and whether this call landed the record or the frame already
//   stood there.
struct IkKeyReading {
    std::string model;
    std::string model_name;
    std::string chain;
    std::string constraint;
    FrameIndex frame = 0;
    bool driven = true;
    std::string switch_bone;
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
    if (reading.written)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
    if (reading.cleared)
        data.key("cleared").truth(true);
}

} // namespace

//   One chain on one frame: a call that names driven writes this frame's switch record, and one that asks for the state
//   the frame already reads writes nothing; a call that names nothing takes the record out, so the chain reads on from
//   that frame the way a track with no record does. The record is the motion's own IK track for the bone the chain
//   reports as its switch bone.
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
    std::size_t which = 0;
    std::string error;
    if (!ik_resolve_chain(chains, token, which, error))
        return a_refusal(edit, op + ": refusing: " + error + "; nothing was written");
    const IkChain &chain = chains.chains[which];
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const bool names_driven = param_named(params, kDrivenCell);
    const bool now = read_ik_switch(*asset, held->motion(), chain.switch_bone, frame).enabled;

    EditData next = edit;
    bool changed = false;
    IkKeyReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.chain = chain.name;
    reading.constraint = chain.constraint;
    reading.frame = frame;
    reading.switch_bone = chain.switch_bone;
    reading.driven = names_driven ? param_switch(params, kDrivenCell) : now;
    if (!names_driven) {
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
        //   What the frame reads after the clear is what the records left in the track say, not what this call asked for.
        const MotionValue *left = next.motion_of(model);
        reading.driven = left != nullptr ? read_ik_switch(*asset, *left, chain.switch_bone, frame).enabled : now;
    } else if (reading.driven != now) {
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
        "write this frame's switch of one IK chain: driven=true makes that frame IK driven, driven=false switches it off,"
        " and a call that names no driven takes this frame's switch record out, so the chain reads on from there the way"
        " a track with no record does. The switch is the motion's own IK track for the bone the chain reports as its"
        " switch_bone, so a record holds until the next one and a frame with no record for it is driven. Asking for the"
        " state the frame already has writes nothing (no_op); written says this call landed the record and cleared says"
        " it took the record out, with driven the state the frame reads after the call. A chain's goal and pole are not"
        " cells of this call: their native values are keys of the motion (motion_set_key, motion_delete_key) and the"
        " world point a chain should start from is ik_snapshot's."
        " ik_key(chain, frame, driven=true|false)";
    key.params = {
        OperatorParam{"chain", true,
                      "which chain this call is about: the name ik_chains lists, or that chain's constraint when two"
                      " chains share one name",
                      "", ParamType::Text},
        OperatorParam{"frame", true, "the frame whose switch this call writes", "", ParamType::Integer},
        OperatorParam{
            "driven", false,
            "true = this frame is driven by that chain's IK, false = it is not; left out means this call takes"
            " this frame's switch record out instead",
            "true,false", ParamType::Switch},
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
