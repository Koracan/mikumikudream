#include "eval/ik_chains.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/door_internal.h"
#include "operators/gesture_writes.h"
#include "operators/operator.h"
#include "operators/param.h"
#include "operators/table_internal.h"
#include "operators/values.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   What one call wrote: the chain it named, the frame, the switch this frame now shows with the bone its record lives
//   on, whether this call took the frame's record out, and whether this call landed the record or the frame already
//   stood there.
void IkKeyReport::write(OperatorData data) const {
    data.key("model").text(model);
    data.key("model_name").text(model_name);
    data.key("chain").text(chain);
    data.key("constraint").text(constraint);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("driven").truth(driven);
    data.key("switch_bone").text(switch_bone);
    data.when(written).key("written").truth(true);
    data.when(!written).key("no_op").truth(true);
    data.when(cleared).key("cleared").truth(true);
}

//   One chain on one frame: a call that names driven writes this frame's switch record, and one that asks for the state
//   the frame already reads writes nothing; a call that names nothing takes the record out, so the chain reads on from
//   that frame the way a track with no record does. The record is the motion's own IK track for the bone the chain
//   reports as its switch bone.
AnswerWith<EditData> ik_key_written(const op::ik_set_key &params, ReportTo<IkKeyReport> output, const EditData &edit,
                                    const session::View &view, const session::EditStack &) {
    const std::string op = "ik_set_key";
    std::size_t model = 0;
    std::string why;
    const bool named_model = static_cast<bool>(params.model);
    const std::string_view model_text = named_model ? *params.model : std::string_view{};
    if (!model_a_call_names(edit, view, named_model, model_text, &model, &why))
        return a_refusal(
            edit,
            TextBuilder().literal(op).literal(": refusing: ").literal(why).literal("; nothing was written").take());
    const long long frame_number = *params.frame;
    if (const std::string outside = frame_refused(op, frame_number); !outside.empty())
        return a_refusal(edit, outside);
    const std::string token{*params.chain};
    if (token.empty())
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: no chain was named: chain wants the name a reading lists,"
                                            " or that chain's constraint when two chains share one name; nothing was"
                                            " written")
                                   .take());
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    const Model *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr)
        return a_refusal(edit, TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the model this call names names no file this session parsed,"
                                            " so there is no chain to write; nothing was written")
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
    const FrameIndex frame = static_cast<FrameIndex>(frame_number);
    const bool names_driven = static_cast<bool>(params.driven);
    const bool now = read_ik_switch(*asset, held->motion(), chain.switch_bone, frame).enabled;

    EditData next = edit;
    bool changed = false;
    IkKeyReport reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.chain = chain.name;
    reading.constraint = chain.constraint;
    reading.frame = frame;
    reading.switch_bone = chain.switch_bone;
    reading.driven = names_driven ? *params.driven : now;
    if (!names_driven) {
        IkSwitchWrite write;
        write.model = model;
        write.bone = chain.switch_bone;
        write.frame = frame;
        write.has_key = false;
        WrittenEdit written = an_ik_switch_written(next, write);
        if (!written.landed())
            return a_refusal(edit, TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: this frame's switch record on '")
                                       .literal(chain.switch_bone)
                                       .literal("' could not be cleared: ")
                                       .literal(written.problem)
                                       .literal("; nothing was written")
                                       .take());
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
            return a_refusal(edit, TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: the switch of '")
                                       .literal(chain.switch_bone)
                                       .literal("' at frame ")
                                       .integer(frame)
                                       .literal(" could not be written: ")
                                       .literal(written.problem)
                                       .literal("; nothing was written")
                                       .take());
        next = std::move(written.value);
        changed = true;
    }
    reading.written = changed;
    output(reading);
    if (!changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(next));
}

MMDM_BIND(
    ik_set_key, ik_key_written, nullptr, declare_report<Report>,
    "write this frame's switch of one IK chain: driven=true makes that frame IK driven, driven=false switches it off,"
    " and a call that names no driven takes this frame's switch record out, so the chain reads on from there the way"
    " a track with no record does. The switch is the motion's own IK track for the bone the chain reports as its"
    " switch_bone, so a record holds until the next one and a frame with no record for it is driven. Asking for the"
    " state the frame already has writes nothing (no_op); written says this call landed the record and cleared says"
    " it took the record out, with driven the state the frame reads after the call. A chain's goal and pole are not"
    " cells of this call: their native values are keys of the motion (motion_set_key, motion_delete_key) and the"
    " world point a chain should start from is ik_snapshot's.")
}
}
