#include "operators/history_family.h"

#include "session/edit_data.h"
#include "core/log_line.h"
#include "io/json_writer.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "session/undo.h"
#include "session/view.h"

#include <cstddef>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

std::string the_cursor_cells(std::size_t depth, std::size_t cursor) {
    return "\"undo_depth\":" + json::integer(static_cast<long long>(depth)) +
           ",\"undo_cursor\":" + json::integer(static_cast<long long>(cursor));
}

std::string the_label_named(const Params &params) {
    const std::string named = param_text(params, "label");
    return named.empty() ? std::string("checkpoint") : named;
}

//   One checkpoint: the value this session now holds goes on the history, with every delta written since the last
//   cell. The value is the only judge: a scope that landed the value the cursor already names is not a step, and the
//   deltas it noted are dropped with it rather than hanging on the next cell.
AnswerWith<session::EditStack> the_checkpoint_of_this_scope(const Params &params, const EditData &document,
                                                            const session::View &, const session::EditStack &history) {
    const std::string label = the_label_named(params);
    const std::size_t noted = history.unclaimed_deltas();
    session::EditStack pushed = history;
    const bool appended = pushed.push_the_checkpoint(label, document);
    const std::size_t depth = pushed.depth();
    const std::size_t cursor = pushed.cursor();
    const std::size_t deltas = appended ? noted : 0;

    AnswerWith<session::EditStack> answer;
    answer.history() = std::move(pushed);
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text =
        std::string("{\"checkpoint\":") + (appended ? "true" : "false") + ",\"label\":" + json::quote(label) +
        ",\"deltas\":" + json::integer(static_cast<long long>(deltas)) + "," + the_cursor_cells(depth, cursor) + "}";
    if (appended)
        answer.log.assign(1, log_line(LogLevel::Ok, "push_checkpoint: '" + label + "' is one step of " +
                                                        std::to_string(deltas) + " delta(s); depth " +
                                                        std::to_string(depth) + ", cursor " + std::to_string(cursor)));
    else
        answer.log.assign(1, log_line(LogLevel::Ok, "push_checkpoint: the value this scope landed is the cell the"
                                                    " cursor already names, so it is not a step; no cell was"
                                                    " appended, depth " +
                                                        std::to_string(depth) + ", cursor " + std::to_string(cursor)));
    return answer;
}

//   Undo and redo are one implementation: the only difference is which way the cursor moves and which cell of the
//   history that move names. A value the history does not hold yet is refused by name, because a scope that has
//   written and not closed has no step above or below it.
AnswerWith<EditData, session::EditStack> a_step_of_the_cursor(bool undo_direction, const EditData &document,
                                                              const session::EditStack &history) {
    const char *action = undo_direction ? "undo" : "redo";
    const std::size_t depth = history.depth();
    const std::size_t cursor = history.cursor();
    const auto refused = [&](const std::string &why) {
        AnswerWith<EditData, session::EditStack> answer;
        answer.edit() = document;
        answer.history() = history;
        answer.reading.shape = AnswerShape::Text;
        answer.reading.text = std::string("{\"action\":\"") + action + "\",\"landed\":false}";
        answer.refuse(why);
        return answer;
    };

    if (document.identity() != history.history_cell_identity())
        return refused(std::string("undo stack: there is no step to ") + action +
                       " yet - this scope wrote the edit data and has not closed, and one step is one scope (a"
                       " script pushes a checkpoint of its own by name to make one sooner) (depth=" +
                       std::to_string(depth) + ", cursor=" + std::to_string(cursor) + ")");

    const session::UndoEntry *entry = undo_direction ? history.entry_above() : history.entry_below();
    const EditData *target = undo_direction ? history.value_above() : history.value_below();
    if (entry == nullptr || target == nullptr)
        return refused(std::string("undo stack: there is nothing to ") + action + " (depth=" + std::to_string(depth) +
                       ", cursor=" + std::to_string(cursor) + ")");

    session::EditStack stepped = history;
    stepped.set_cursor(undo_direction ? cursor - 1 : cursor + 1);
    const std::size_t depth_after = stepped.depth();
    const std::size_t cursor_after = stepped.cursor();
    const std::size_t deltas = entry->deltas.size();
    const std::string label = entry->label;

    AnswerWith<EditData, session::EditStack> answer;
    answer.edit() = *target;
    answer.history() = std::move(stepped);
    answer.reading.shape = AnswerShape::Text;
    answer.reading.text = std::string("{\"action\":\"") + action + "\",\"label\":" + json::quote(label) +
                          ",\"deltas\":" + json::integer(static_cast<long long>(deltas)) +
                          ",\"landed_identity\":" + json::quote(answer.edit().identity().hex()) + "," +
                          the_cursor_cells(depth_after, cursor_after) + "}";
    answer.log.assign(1, log_line(LogLevel::Ok, std::string(action) + " '" + label + "': " + std::to_string(deltas) +
                                                    " delta(s); depth " + std::to_string(depth) + " -> " +
                                                    std::to_string(depth_after) + ", cursor " + std::to_string(cursor) +
                                                    " -> " + std::to_string(cursor_after)));
    return answer;
}

AnswerWith<EditData, session::EditStack> the_step_back(const Params &, const EditData &document, const session::View &,
                                                       const session::EditStack &history) {
    return a_step_of_the_cursor(true, document, history);
}

AnswerWith<EditData, session::EditStack> the_step_forward(const Params &, const EditData &document,
                                                          const session::View &, const session::EditStack &history) {
    return a_step_of_the_cursor(false, document, history);
}

using CheckpointWriter = decltype(&the_checkpoint_of_this_scope);
using StepBackWriter = decltype(&the_step_back);
using StepForwardWriter = decltype(&the_step_forward);

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it. The checkpoint writes the history alone; undo and redo write the edit data and the history, and none
//   of the three touches the view.
static_assert(writes_of_the_implementation<CheckpointWriter> == Writes{false, false, true});
static_assert(writes_of_the_implementation<StepBackWriter> == Writes{true, false, true});
static_assert(writes_of_the_implementation<StepForwardWriter> == Writes{true, false, true});

}

void register_the_history_family() {
    Operator checkpoint{kCheckpointOperatorName, OperatorVisibility::Visible};
    checkpoint.summary =
        "append the edit data this session now holds to its history, with every delta written since the last"
        " checkpoint. A value that did not move is not a step: nothing is appended and the answer says so. The door's"
        " listener calls it once when an outermost scope closes, and a script may call it by name to make a step"
        " sooner. It writes the history and nothing else: push_checkpoint(label)";
    checkpoint.params = {OperatorParam{
        "label", false,
        "what this cell is called in the history; left out means 'checkpoint'. The scope close names it after the"
        " last call in the scope that wrote the edit data",
        "", ParamType::Text, false}};
    checkpoint.answer_data = AnswerData{
        "whether this scope became a step of the history, what it is called, how many deltas it carries, and where"
        " the cursor stands",
        {{"checkpoint", DataType::Boolean},
         {"label", DataType::Text},
         {"deltas", DataType::Integer},
         {"undo_depth", DataType::Integer},
         {"undo_cursor", DataType::Integer}}};
    checkpoint.set_the_history_implementation(HistoryWriterKey{}, the_checkpoint_of_this_scope);
    add_operator(checkpoint);

    Operator undo{"undo", OperatorVisibility::Visible};
    undo.summary =
        "step the history's cursor back one cell and hand back that cell's edit data, with the history the cursor"
        " now names. It writes the edit data and the history; the view is not touched. A scope that has written the"
        " edit data and has not closed has no step to take back - one step is one scope, so a script pushes a"
        " checkpoint of its own first";
    undo.answer_data =
        AnswerData{"which way the history's cursor moved, the cell it landed on, and where the cursor stands now",
                   {{"action", DataType::Text},
                    {"label", DataType::Text, true},
                    {"deltas", DataType::Integer, true},
                    {"landed_identity", DataType::Text, true},
                    {"undo_depth", DataType::Integer, true},
                    {"undo_cursor", DataType::Integer, true},
                    {"landed", DataType::Boolean, true, {}, "said by a refusal: false is the only value it holds"}}};
    undo.set_the_history_implementation(HistoryWriterKey{}, the_step_back);
    add_operator(undo);

    Operator redo{"redo", OperatorVisibility::Visible};
    redo.summary =
        "step the history's cursor forward one cell and hand back that cell's edit data, with the history the cursor"
        " now names. It writes the edit data and the history; the view is not touched. A step taken after an undo"
        " starts a new tail and drops the cells that stood above the cursor";
    redo.answer_data =
        AnswerData{"which way the history's cursor moved, the cell it landed on, and where the cursor stands now",
                   {{"action", DataType::Text},
                    {"label", DataType::Text, true},
                    {"deltas", DataType::Integer, true},
                    {"landed_identity", DataType::Text, true},
                    {"undo_depth", DataType::Integer, true},
                    {"undo_cursor", DataType::Integer, true},
                    {"landed", DataType::Boolean, true, {}, "said by a refusal: false is the only value it holds"}}};
    redo.set_the_history_implementation(HistoryWriterKey{}, the_step_forward);
    add_operator(redo);
}

}
}
