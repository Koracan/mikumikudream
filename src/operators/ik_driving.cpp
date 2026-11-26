#include "operators/ik_driving.h"

#include "eval/ik_chains.h"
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

//   What one bone's local rotation is in this frame's hands: the chain that produces it, where that chain pulls to, and
//   the bone whose IK track carries the switch that would turn it off. A bone no chain drives carries empty names and
//   says so in driven.
struct IkDrivingReading {
    std::string model;
    std::string model_name;
    FrameIndex frame = 0;
    std::string name;
    IkDrivingChain chain;
};

void write_ik_driving_data(OperatorData data, const IkDrivingReading &reading) {
    data.key("model").text(reading.model);
    data.key("model_name").text(reading.model_name);
    data.key("frame").integer(static_cast<long long>(reading.frame));
    data.key("name").text(reading.name);
    data.key("driven").truth(reading.chain.driving);
    data.key("from_the_model").truth(reading.chain.from_the_model);
    data.key("chain").text(reading.chain.chain);
    data.key("constraint").text(reading.chain.constraint);
    data.key("goal").text(reading.chain.goal);
    data.key("switch_bone").text(reading.chain.switch_bone);
}

//   One bone of one model on one frame, read through the one judgement the write gate reads too: the chains are the
//   plan the evaluator solves with, so the answer this call gives and the refusal a rotation key would get are the same
//   sentence about the same chain.
Answer which_chain_drives_one_bone(const Params &params, OperatorData data, const EditData &edit,
                                   const session::View &view, const session::EditStack &) {
    const std::string op = "ik_driving";
    Answer answer;
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(io::TextBuilder()
                          .literal(op)
                          .literal(": refusing: ")
                          .literal(refusal)
                          .literal("; nothing was"
                                   " read"));
        return answer;
    }
    bind_assets(edit);
    const std::string name{param_text(params, "name")};
    const ModelAsset *asset = asset_of(edit, model);
    const ModelValue *held = edit.model_at(model);
    if (asset == nullptr || held == nullptr) {
        answer.refuse(io::TextBuilder().literal(op).literal(
            ": refusing: the model this call names names no file this session parsed, so there"
            " is no skeleton to read a chain from; nothing was read"));
        return answer;
    }
    if (const std::string outside = frame_refused(op, param_integer(params, "frame")); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const BoneIndex bone = asset->skeleton.find(name);
    if (bone < 0) {
        io::TextBuilder why;
        why.literal(op)
            .literal(": refusing: '")
            .literal(name)
            .literal("' is not a bone of model '")
            .literal(asset->name)
            .literal("' (")
            .integer(static_cast<long long>(asset->skeleton.bones.size()))
            .literal(" bones: ");
        write_bone_name_list(why, asset->skeleton);
        answer.refuse(why.literal("); a chain produces the local rotation of a bone, and this name names no bone;"
                                  " nothing was read"));
        return answer;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    IkDrivingReading reading;
    reading.model = model_identity_cell(edit, model);
    reading.model_name = asset->name;
    reading.frame = static_cast<FrameIndex>(param_integer(params, "frame"));
    reading.name = name;
    reading.chain = ik_chain_driving_at(*asset, planned.plan, held->motion(), reading.frame, bone);
    write_ik_driving_data(data, reading);
    return answer;
}

using IkDrivingRead = decltype(&which_chain_drives_one_bone);

//   The face and the purity are read off the implementation, never written in a declaration: this reading writes none of
//   the three values and touches no cell of this layer's state.
static_assert(writes_of_implementation<IkDrivingRead>.empty());
static_assert(!touches_state_of_implementation<IkDrivingRead>);

}

void register_ik_driving() {
    Operator driving{"ik_driving", OperatorVisibility::Internal};
    driving.set_implementation(which_chain_drives_one_bone);
    driving.summary =
        "the chain that produces one bone's local rotation on one frame, read through the one judgement the write gate"
        " reads: the model's own PMX IK, or an arm chain this tool planned, whichever is switched on there and carries a"
        " goal value. It says whether a chain drives that bone (driven), which of the two sources it comes from, the name"
        " a caller passes to ik_key (chain), the constraint behind it, the goal it pulls to, and the bone whose IK track"
        " carries its switch; a bone no chain drives answers driven=false and empty names. Nothing is written:"
        " ik_driving(name, frame, model)";
    driving.params = {
        OperatorParam{"name", true, "the bone whose local rotation this call is about", "", ParamType::Text},
        OperatorParam{"frame", true, "the frame this call is about", "", ParamType::Integer},
        OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text}};
    driving.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        IkDrivingReading one;
        one.chain.driving = true;
        write_ik_driving_data(data, one);
        write_ik_driving_data(data, IkDrivingReading{});
    };
    add_operator(driving);
}

}
}
