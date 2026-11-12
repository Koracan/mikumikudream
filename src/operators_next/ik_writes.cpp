#include "operators_next/ik_writes.h"

#include "core/log_line.h"
#include "core/switch.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/edit_writes_internal.h"
#include "operators_next/gizmo_machine.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "session/the_answer.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

std::string the_names(const std::vector<std::string> &names) {
    std::string text;
    for (const std::string &name : names)
        text += (text.empty() ? "" : ", ") + name;
    return text.empty() ? std::string("(none)") : text;
}

//   One grabbed IK bone on one frame: the controller's own key is the whole record of "this frame is IK driven" (MMD's
//   own semantics), so the call writes that key and touches nothing else. Which chain the grab is about, whether this
//   frame can be taken over at all, and the words each refusal uses are the machine's: the gesture asks it the same
//   questions, and two answers to them would part company.
AnswerWith<EditData> the_frame_taken_over(const Params &params, const EditData &edit, const session::View &view,
                                          const session::EditStack &) {
    const std::string op = "ik_takeover";
    const std::string chain = param_text(params, "chain");
    if (chain.empty() || chain == reserved_none_text())
        return a_refusal(edit, op +
                                   ": the interactive entry needs --chain <the controller you grabbed>: name the IK"
                                   " bone itself (or the constraint's name / index). Without it there is no way to tell"
                                   " which chain this gesture is about");
    if (param_text(params, "frame").empty())
        return a_refusal(edit, op + ": the interactive entry needs --frame <N> (the frame the user is on)");
    int frame = 0;
    (void)param_integer(params, op, "frame", &frame);
    if (frame < 0)
        return a_refusal(edit, op + ": --frame must be an integer in [0, 2147483647], got '" +
                                   param_text(params, "frame") + "'");
    std::size_t model = 0;
    std::string why;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(edit, op + ": " + why + "; nothing was written");
    TakeoverRequest request;
    request.model = model;
    request.chain = chain;
    request.frame = static_cast<FrameIndex>(frame);
    const TakeoverStep step = the_gizmo_machine().the_frame_is_taken_over(request, edit, view);
    if (!step.ok)
        return a_refusal(edit, step.problem);
    const std::string text =
        op + ": frame " + std::to_string(frame) + " is driven by the controller '" + step.controller + "' on " +
        the_model_cell(edit, the_asset_of(edit, model), model) +
        "; that controller's own key is the whole record -- the constraint graph was not touched, and neither was any"
        " file on disk; " +
        (step.wrote_key ? std::string("that key was written on this frame, and one key is one step,")
                        : std::string("that frame already carried the key that drives it, so nothing was written and no"
                                      " step was made,")) +
        " and the view and the undo history are the ones this session already had";
    if (!step.wrote_key)
        return an_answer_that_moved_nothing(edit, text);
    return an_answer(step.edit, text);
}

//   Every controller the document's own graph drives, folded into plain FK on one value: the bone keys the solver
//   answers, the model's own IK switches the fold has to concede, and the controller keys it drops go together, so one
//   landing is one step. The fold itself - which frames are driven, whether the frame's own IK leaves the chain alone,
//   whether the written keys replay - is the machine's, and the gesture asks it the same question.
AnswerWith<EditData> the_controllers_folded(const Params &params, const EditData &edit, const session::View &view,
                                            const session::EditStack &) {
    const std::string op = "collapse_controllers";
    std::size_t model = 0;
    std::string why;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &why))
        return a_refusal(edit, op + ": " + why + "; nothing was done");
    const ControllerFold fold = the_gizmo_machine().the_controllers_are_collapsed(model, edit);
    if (!fold.ok)
        return a_refusal(edit, fold.problem);
    std::string skipped;
    for (const std::string &line : fold.skipped)
        skipped += (skipped.empty() ? "" : "; ") + line;
    const std::string text =
        op + ": " + std::to_string(fold.folded_frames) + " of " + std::to_string(fold.driven_frames) +
        " frame(s) the graph's controllers drove were folded into plain FK (" + std::to_string(fold.solves) +
        " solve(s), " + std::to_string(fold.bone_keys) + " link key(s) on [" + the_names(fold.bones) +
        "], worst residual " + session::number_text(fold.worst_residual) + ", requested_goal=(" +
        session::number_text(fold.requested_goal.x) + "," + session::number_text(fold.requested_goal.y) + "," +
        session::number_text(fold.requested_goal.z) +
        ") requested_distance=" + session::number_text(fold.worst_requested_distance) +
        "), and in the SAME transaction " + std::to_string(fold.controller_keys) + " controller key(s) of [" +
        the_names(fold.controllers) +
        "] were dropped, so no controller of this graph says anything about the folded frames any more; " +
        std::to_string(fold.constraints) + " constraint(s) were read, " +
        std::to_string(fold.driven_frames - fold.folded_frames) + " driven frame(s) were left alone" +
        (skipped.empty() ? std::string() : " (" + skipped + ")") +
        "; the model's own IK switches this fold conceded are on [" + the_names(fold.ik_bones) + "], and the " +
        std::to_string(fold.replay_samples) + " frame(s) it replayed land " + session::number_text(fold.worst_replay) +
        " MMD units from the pose it solved. Collapsing again changes no byte (the folded frames are no longer driven);"
        " one undo step puts the bone keys, the switches and the controller keys back together, and the view and the undo"
        " history are otherwise the ones this session already had | " +
        the_model_cell(edit, the_asset_of(edit, model), model);
    if (!fold.changed)
        return an_answer_that_moved_nothing(edit, text + " (nothing was changed and no step was made)");
    return an_answer(fold.edit, text);
}

using TakeoverWrite = decltype(&the_frame_taken_over);
using FoldWrite = decltype(&the_controllers_folded);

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

const char *the_model_named =
    "which model this call is about, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on. A position is not an identity, and a name no model of this scene carries is refused by name";

}

void register_the_takeover_writes() {
    Operator takeover = a_rule_write("ik_takeover", the_frame_taken_over);
    takeover.summary = "make sure the graph's controllers carry their own key on the frames you name (that key IS 'this"
                       " frame is IK driven')";
    takeover.params = {
        OperatorParam{"frame", false, "one frame to key, e.g. 12: a grab is one frame", "", ParamType::Integer, false},
        OperatorParam{"chain", false,
                      "which chain this takeover is about (the window's grab-the-controller handle gesture): the"
                      " controller's own name, a constraint name, or a constraint index",
                      "", ParamType::Text, false}};
    add_operator(takeover);

    Operator fold = a_rule_write("collapse_controllers", the_controllers_folded);
    fold.summary =
        "collapse every controller this session's constraint graph drives into plain FK, in ONE transaction: at each"
        " frame where one of the graph's controllers carries a key, the goal is read from the controller's own value (a"
        " controller goal: the value and the place it was captured in, resolved to the world; a bone goal: that bone's"
        " world position; a point goal: its own point), a pole controller becomes the solver's pole, the chain links get"
        " the rotation the solver answers for, and the controller keys of the folded frames are dropped. A frame where"
        " the model's own IK is switched off is left alone (that IK drives nothing there). Idempotent: collapsing twice"
        " is collapsing once, byte for byte. One undo step puts the bone keys and the controller keys back together:"
        " collapse_controllers(model)";
    fold.params = {OperatorParam{"model", false, the_model_named, "", ParamType::Text, false}};
    add_operator(fold);
}

}
}
