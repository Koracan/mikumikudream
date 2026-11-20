#include "operators/gesture_writes.h"

#include "core/switch.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/edit_writes_internal.h"
#include "operators/gizmo_machine.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   What a takeover wrote: the controller whose own key is the record of "this frame is IK driven", the frame, and whether
//   that key was written (a frame that already carried it wrote nothing).
void write_the_takeover_data(OperatorData &data, const std::string &controller, FrameIndex frame, bool written) {
    data.key("controller").text(controller);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("written").truth(written);
    if (!written)
        data.key("no_op").truth(true);
}

//   What a fold wrote: the frames it read and the frames it folded, the solver's own readings, the bones it keyed, the
//   controller keys it dropped, every IK switch it conceded, and how far the keys it wrote land from the pose it solved.
void write_the_fold_data(OperatorData &data, const ControllerFold &fold) {
    data.key("constraints").integer(static_cast<long long>(fold.constraints));
    data.key("folded_frames").integer(static_cast<long long>(fold.folded_frames));
    data.key("driven_frames").integer(static_cast<long long>(fold.driven_frames));
    data.key("frames_left_alone").integer(static_cast<long long>(fold.driven_frames - fold.folded_frames));
    data.key("solves").integer(static_cast<long long>(fold.solves));
    data.key("link_keys").integer(static_cast<long long>(fold.bone_keys));
    data.key("bones").begin_array();
    for (const std::string &bone : fold.bones)
        data.text(bone);
    data.end_array();
    data.key("worst_residual").number(fold.worst_residual);
    data.key("requested_goal").begin_array();
    data.number(fold.requested_goal.x);
    data.number(fold.requested_goal.y);
    data.number(fold.requested_goal.z);
    data.end_array();
    data.key("requested_distance").number(fold.worst_requested_distance);
    data.key("controller_keys_dropped").integer(static_cast<long long>(fold.controller_keys));
    data.key("controllers").begin_array();
    for (const std::string &controller : fold.controllers)
        data.text(controller);
    data.end_array();
    data.key("skipped").integer(static_cast<long long>(fold.skipped.size()));
    data.key("ik_switches").begin_array();
    for (const std::string &bone : fold.ik_bones)
        data.text(bone);
    data.end_array();
    data.key("replay_samples").integer(static_cast<long long>(fold.replay_samples));
    data.key("worst_replay").number(fold.worst_replay);
    if (fold.changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
    //   The frame-level reasons the machine left a driven frame alone are the machine's own lines: this layer can neither
    //   re-derive them nor say them as numbers, so they travel as they are.
    if (!fold.skipped.empty()) {
        data.key("notes").begin_array();
        for (const std::string &line : fold.skipped)
            data.text(line);
        data.end_array();
    }
}

//   One grabbed IK bone on one frame: the controller's own key is the whole record of "this frame is IK driven" (MMD's
//   own semantics), so the call writes that key and touches nothing else. Which chain the grab is about, whether this
//   frame can be taken over at all, and the words each refusal uses are the machine's: the gesture asks it the same
//   questions, and two answers to them would part company.
AnswerWith<EditData> frame_taken_over(const Params &params, OperatorData data, const EditData &edit,
                                      const session::View &view, const session::EditStack &) {
    const std::string op = "ik_takeover";
    const std::string chain = param_text(params, "chain");
    if (chain.empty() || chain == reserved_none_text())
        return a_refusal(edit, op + ": refusing: the interactive entry needs --chain <the controller you grabbed>: name"
                                    " the IK bone itself (or the constraint's name / index). Without it there is no way"
                                    " to tell which chain this gesture is about");
    if (param_text(params, "frame").empty())
        return a_refusal(edit, op + ": refusing: the interactive entry needs --frame <N> (the frame the user is on)");
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: --frame must be an integer in [0, 2147483647], got '" +
                                   param_text(params, "frame") + "'");
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(edit, op + ": refusing: " + why + "; nothing was written");
    TakeoverRequest request;
    request.model = model;
    request.chain = chain;
    request.frame = static_cast<FrameIndex>(frame);
    TakeoverStep step = gizmo_machine().frame_is_taken_over(request, edit, view);
    if (!step.ok)
        return a_refusal(edit, step.problem);
    write_the_takeover_data(data, step.controller, static_cast<FrameIndex>(frame), step.wrote_key);
    if (!step.wrote_key)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(step.edit));
}

//   Every controller the document's own graph drives, folded into plain FK on one value: the bone keys the solver
//   answers, the model's own IK switches the fold has to concede, and the controller keys it drops go together, so one
//   landing is one step. The fold itself - which frames are driven, whether the frame's own IK leaves the chain alone,
//   whether the written keys replay - is the machine's, and the gesture asks it the same question.
AnswerWith<EditData> controllers_folded(const Params &params, OperatorData data, const EditData &edit,
                                        const session::View &view, const session::EditStack &) {
    const std::string op = "collapse_controllers";
    std::size_t model = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(edit, op + ": refusing: " + why + "; nothing was done");
    ControllerFold fold = gizmo_machine().controllers_are_collapsed(model, edit);
    if (!fold.ok)
        return a_refusal(edit, fold.problem);
    write_the_fold_data(data, fold);
    if (!fold.changed)
        return an_answer_that_moved_nothing(edit);
    return an_answer(std::move(fold.edit));
}

using TakeoverWrite = decltype(&frame_taken_over);
using FoldWrite = decltype(&controllers_folded);

//   The face and the form are read off the implementations and never written in a declaration: either of these two may
//   write the edit data, and neither writes the view or the history nor touches a cell of this layer's state.
static_assert(writes_of_the_implementation<TakeoverWrite> == Writes{true, false, false});
static_assert(writes_of_the_implementation<FoldWrite> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<TakeoverWrite>);
static_assert(!touches_the_state_of_the_implementation<FoldWrite>);

template <class Implementation> Operator a_rule_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_takeover_writes() {
    Operator takeover = a_rule_write("ik_takeover", frame_taken_over);
    takeover.summary = "make sure the graph's controllers carry their own key on the frames you name: that key IS 'this"
                       " frame is IK driven'; written says this call landed that key, and no_op says the frame already"
                       " carried it, so nothing was written";
    takeover.params = {
        OperatorParam{"frame", false, "one frame to key, e.g. 12: a grab is one frame", "", ParamType::Integer, false},
        OperatorParam{"chain", false,
                      "which chain this takeover is about (the window's grab-the-controller handle gesture): the"
                      " controller's own name, a constraint name, or a constraint index",
                      "", ParamType::Text, false}};
    takeover.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_takeover_data(data, std::string(), 0, true);
        write_the_takeover_data(data, std::string(), 0, false);
    };
    add_operator(takeover);

    Operator fold = a_rule_write("collapse_controllers", controllers_folded);
    fold.summary =
        "collapse every controller this session's constraint graph drives into plain FK, in ONE transaction: at each"
        " frame where one of the graph's controllers carries a key, the goal is read from the controller's own value (a"
        " controller goal: the value and the place it was captured in, resolved to the world; a bone goal: that bone's"
        " world position; a point goal: its own point), a pole controller becomes the solver's pole, the chain links get"
        " the rotation the solver answers for, and the controller keys of the folded frames are dropped. A frame where"
        " the model's own IK is switched off is left alone (that IK drives nothing there). Idempotent: collapsing twice"
        " is collapsing once, byte for byte, which is what no_op says; written says the value the fold lands is a new"
        " one. One undo step puts the bone keys and the controller keys back together: collapse_controllers(model)";
    fold.params = {OperatorParam{"model", false, kModelNamedHelp, "", ParamType::Text, false}};
    fold.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        ControllerFold folded;
        folded.changed = true;
        write_the_fold_data(data, folded);
        ControllerFold left_alone;
        left_alone.skipped.assign(1, std::string());
        write_the_fold_data(data, left_alone);
    };
    add_operator(fold);
}

}
}
