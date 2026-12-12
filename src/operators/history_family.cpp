#include "operators/history_family.h"

#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "session/edit_data.h"
#include "session/undo.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

std::string label_named(const Params &params) {
    const std::string named{param_text(params, "label")};
    return named.empty() ? std::string("checkpoint") : named;
}

//   One checkpoint's cells: whether the value this scope landed became a step, what that step is called, and where the
//   cursor stands afterwards. A value the cursor already names is the checkpoint the history already holds, so nothing
//   was appended and the answer says so as no_op.
void write_checkpoint_data(OperatorData &data, const std::string &label, bool appended, std::size_t depth,
                           std::size_t cursor) {
    data.key("checkpoint").truth(appended);
    data.key("label").text(label);
    data.key("undo_depth").integer(static_cast<long long>(depth));
    data.key("undo_cursor").integer(static_cast<long long>(cursor));
    if (!appended)
        data.key("no_op").truth(true);
}

//   One step of the cursor: which way it moved, the checkpoint it landed on and where it stands now. It is written
//   where the step did land; a step with nothing above or below it is the refusal below, which writes the direction and
//   nothing else.
void write_step_data(OperatorData &data, const char *action, const std::string &label,
                     const std::string &landed_identity, std::size_t depth, std::size_t cursor) {
    data.key("action").text(action);
    data.key("label").text(label);
    data.key("landed_identity").text(landed_identity);
    data.key("undo_depth").integer(static_cast<long long>(depth));
    data.key("undo_cursor").integer(static_cast<long long>(cursor));
}

//   A step the history cannot take: the direction it was asked for is the whole of what the call knows.
void write_refused_step_data(OperatorData &data, const char *action) {
    data.key("action").text(action);
    data.key("landed").truth(false);
}

//   One checkpoint: the value this session now holds goes on the history. The value is the only judge: a scope that
//   landed the value the cursor already names is not a step.
AnswerWith<session::EditStack> checkpoint_of_this_scope(const Params &params, OperatorData data,
                                                        const EditData &edit_data, const session::View &,
                                                        const session::EditStack &history) {
    const std::string label = label_named(params);
    session::EditStack pushed = history;
    const bool appended = pushed.push_checkpoint(label, edit_data);
    write_checkpoint_data(data, label, appended, pushed.depth(), pushed.cursor());
    AnswerWith<session::EditStack> answer;
    answer.history() = std::move(pushed);
    return answer;
}

//   Undo and redo are one implementation: the only difference is which way the cursor moves and which checkpoint of the
//   history that move names. A value the history does not hold yet is refused by name, because a scope that has
//   written and not closed has no step above or below it.
AnswerWith<EditData, session::View, session::EditStack> a_step_of_cursor(bool undo_direction, OperatorData data,
                                                                         const EditData &edit_data,
                                                                         const session::View &view,
                                                                         const session::EditStack &history) {
    const char *action = undo_direction ? "undo" : "redo";
    const std::size_t depth = history.depth();
    const std::size_t cursor = history.cursor();
    const auto refused = [&](const TextBuilder &why) {
        AnswerWith<EditData, session::View, session::EditStack> answer;
        answer.edit() = edit_data;
        answer.view() = view;
        answer.history() = history;
        write_refused_step_data(data, action);
        answer.refuse(why);
        return answer;
    };

    if (edit_data.identity() != history.history_checkpoint_identity())
        return refused(
            TextBuilder()
                .literal("undo stack: there is no step to ")
                .literal(action)
                .literal(" yet - this scope wrote the edit data and has not closed, and one step is one scope"
                         " (a script pushes a checkpoint of its own by name to make one sooner) (depth=")
                .integer(static_cast<long long>(depth))
                .literal(", cursor=")
                .integer(static_cast<long long>(cursor))
                .literal(")"));

    const session::Checkpoint *checkpoint = undo_direction ? history.checkpoint_above() : history.checkpoint_below();
    const EditData *target = undo_direction ? history.value_above() : history.value_below();
    if (checkpoint == nullptr || target == nullptr)
        return refused(TextBuilder()
                           .literal("undo stack: there is nothing to ")
                           .literal(action)
                           .literal(" (depth=")
                           .integer(static_cast<long long>(depth))
                           .literal(", cursor=")
                           .integer(static_cast<long long>(cursor))
                           .literal(")"));

    session::EditStack stepped = history;
    stepped.set_cursor(undo_direction ? cursor - 1 : cursor + 1);
    const std::size_t depth_after = stepped.depth();
    const std::size_t cursor_after = stepped.cursor();
    const std::string label = checkpoint->label;

    AnswerWith<EditData, session::View, session::EditStack> answer;
    answer.edit() = *target;
    answer.view() = view_on_the_edit_data(*target, view);
    answer.history() = std::move(stepped);
    write_step_data(data, action, label, answer.edit().identity().hex(), depth_after, cursor_after);
    return answer;
}

AnswerWith<EditData, session::View, session::EditStack> step_back(const Params &, OperatorData data,
                                                                  const EditData &edit_data, const session::View &view,
                                                                  const session::EditStack &history) {
    return a_step_of_cursor(true, data, edit_data, view, history);
}

AnswerWith<EditData, session::View, session::EditStack> step_forward(const Params &, OperatorData data,
                                                                     const EditData &edit_data,
                                                                     const session::View &view,
                                                                     const session::EditStack &history) {
    return a_step_of_cursor(false, data, edit_data, view, history);
}

using CheckpointWriter = decltype(&checkpoint_of_this_scope);
using StepBackWriter = decltype(&step_back);
using StepForwardWriter = decltype(&step_forward);

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The checkpoint writes the history alone; undo and redo write the edit data, the view and the history.
static_assert(writes_of_implementation<CheckpointWriter> == Writes{false, false, true});
static_assert(writes_of_implementation<StepBackWriter> == Writes{true, true, true});
static_assert(writes_of_implementation<StepForwardWriter> == Writes{true, true, true});
static_assert(touches_data_of_implementation<CheckpointWriter>);
static_assert(touches_data_of_implementation<StepBackWriter>);

}

void register_history_family() {
    Operator checkpoint{kCheckpointOperatorName};
    checkpoint.summary =
        "append the edit data this session now holds to its history. A value that did not move is not a step: nothing"
        " is appended and the answer says so as no_op. The door's"
        " listener calls it once when an outermost scope closes, and a script may call it by name to make a step"
        " sooner. It writes the history and nothing else";
    checkpoint.params = {OperatorParam{
        "label", false,
        "what this checkpoint is called in the history; left out means 'checkpoint'. The scope close names it after the"
        " last call in the scope that wrote the edit data",
        "", ParamType::Text, false}};
    checkpoint.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_checkpoint_data(data, std::string(), true, 0, 0);
        write_checkpoint_data(data, std::string(), false, 0, 0);
    };
    checkpoint.set_history_implementation(HistoryWriterKey{}, checkpoint_of_this_scope);
    add_operator(checkpoint);

    Operator undo{"undo"};
    undo.summary =
        "step the history's cursor back one checkpoint and hand back that checkpoint's edit data, with the history"
        " the cursor now names. It writes the edit data and the history, and it stands the selection on a model that"
        " checkpoint carries: the one it already stood on while the checkpoint carries that identity, and the"
        " checkpoint's first model otherwise (a checkpoint that carries no model leaves a selection that names none)."
        " A scope that has written the edit data and has not closed has no step to take back - one step is one scope,"
        " so a script pushes a checkpoint of its own first; action names the direction the cursor was asked for, and it"
        " is there whether the step landed or the history refused it";
    undo.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_step_data(data, "undo", std::string(), std::string(), 0, 0);
        write_refused_step_data(data, "undo");
    };
    undo.set_history_implementation(HistoryWriterKey{}, step_back);
    add_operator(undo);

    Operator redo{"redo"};
    redo.summary =
        "step the history's cursor forward one checkpoint and hand back that checkpoint's edit data, with the history"
        " the cursor now names. It writes the edit data and the history, and it stands the selection on a model that"
        " checkpoint carries: the one it already stood on while the checkpoint carries that identity, and the"
        " checkpoint's first model otherwise (a checkpoint that carries no model leaves a selection that names none)."
        " A step taken after an undo starts a new tail and drops the checkpoints that stood above the cursor; action"
        " names the direction the cursor was asked for, and it is there whether the step landed or the history refused"
        " it";
    redo.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_step_data(data, "redo", std::string(), std::string(), 0, 0);
        write_refused_step_data(data, "redo");
    };
    redo.set_history_implementation(HistoryWriterKey{}, step_forward);
    add_operator(redo);
}

}
}
