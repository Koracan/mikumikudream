#include "operators/scene_family.h"

#include "session/edit_data_write.h"
#include "core/log_line.h"
#include "core/model_asset.h"
#include "operators/answer.h"
#include "operators/model_files.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/write_gates.h"
#include "io/text_spelling.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

std::string the_order_text(const EditData &edit) {
    const std::vector<std::string> order = the_model_order(edit);
    std::string text;
    for (const std::string &identity : order)
        text += (text.empty() ? "" : ",") + identity;
    return text.empty() ? std::string("(none)") : text;
}

//   What the two answers that write the edit data alone say about the cells they did not write: which model the
//   selection stands on is the view's own, and the step an edit becomes on the undo stack is the door's business, not
//   this call's.
constexpr const char *kTheCellsThisCallLeftAlone =
    "; this call wrote the edit data and nothing else: the view, which is where the selection stands, and the undo"
    " history are the ones this session already had";

//   What the model import says about the one cell it wrote beside the edit data: it stands the selection on the model
//   it appended, because a model that was just imported is the one the next call is about. The identity is all it
//   writes: no bone and no morph of that model is selected by an import.
constexpr const char *kTheSelectionStoodOnTheNewModel =
    "; the selection now stands on the model this call appended (that is the whole of the view it wrote: no bone and no"
    " morph of it is selected), and the undo history is the one this session already had";

AnswerWith<EditData, session::View> the_model_file_added(const Params &params, const EditData &edit,
                                                         const session::View &view, const session::EditStack &) {
    AnswerWith<EditData, session::View> answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         "add_model: refusing: this call names no path, and a model is read from a file - name one"
                         " (nothing was added: the scene is the one that was open)");
    ModelFileCells cells;
    cells.path = path;
    cells.reference = path;
    const ModelFileRead read = the_model_a_file_holds(cells);
    if (read.asset == nullptr)
        return keep_both(std::move(answer), edit, view,
                         "adding model " + io::quote(path) + " failed:" + read.problem +
                             " (the scene is untouched: the file is read before anything is appended, and not one byte"
                             " of the value was written)");
    ModelAddWrite add;
    add.model = read.model;
    add.at = edit.models();
    WrittenEdit written = a_model_added(edit, add);
    if (!written.landed())
        return keep_both(std::move(answer), edit, view,
                         "adding model " + io::quote(path) + " failed:" + written.problem +
                             " (the scene is untouched: not one byte was written)");
    const EditData &landing = written.value;
    //   A model that comes back carrying an action can move where the keys end: the landing settles the document's end
    //   cells, so a save writes what this value holds.
    answer.edit() = the_value_with_its_ends_settled(landing);
    note_the_write(answer.deltas, written);
    const ModelValue *appended = answer.edit().model_at(add.at);
    const int appended_identity = appended == nullptr ? 0 : appended->model_identity();
    answer.view() =
        session::write_the_selection(view, session::the_selection_on_the_model(view.selection(), appended_identity));
    const std::string message =
        "adding model " + io::quote(path) + ": it is model " + std::to_string(add.at) + " (identity " +
        the_model_identity_cell(landing, add.at) + ", " + std::to_string(read.asset->skeleton.bones.size()) +
        " bones); the scene now holds " + std::to_string(landing.models()) + " model instance(s) and its order is " +
        the_order_text(landing) +
        "; the models that were there keep their own identity, motion, transform and constraint graph, and the new one"
        " stands at the end of the order" +
        kTheSelectionStoodOnTheNewModel;
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

AnswerWith<EditData> the_model_taken_out(const Params &params, const EditData &edit, const session::View &view,
                                         const session::EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    if (edit.models() == 0)
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: this scene holds 0 model instance(s) - there is nothing to take out (0"
                                 " is a legal scene, not a missing model); nothing was done");
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal))
        return keep_the_document(std::move(answer), edit, "delete_model: refusing: " + refusal + "; nothing was done");
    const ModelValue *going = edit.model_at(model);
    if (going == nullptr)
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: refusing: no model of this scene stands at position " +
                                     std::to_string(model) + "; nothing was done");
    const std::string identity = the_model_identity_cell(edit, model);
    const std::string reference = the_model_reference(edit, model);
    const std::size_t bone_keys = going->motion().bone_keyframe_count();
    const std::size_t morph_keys = going->motion().morph_keyframe_count();
    const bool had_a_graph = going->graph().present();
    WrittenEdit written = a_model_removed(edit, model);
    if (!written.landed())
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: model " + std::to_string(model) + " was refused:" + written.problem +
                                     "; nothing was done");
    const EditData &landing = written.value;
    //   Taking a model out can shorten where the keys end, so the landing settles the document's end cells as well.
    answer.edit() = the_value_with_its_ends_settled(landing);
    std::string message = "delete_model: took model " + std::to_string(model) + " (identity " + identity +
                          (reference.empty() ? std::string() : (", reference " + io::quote(reference))) +
                          ") out of the scene together with its motion (bone keys " + std::to_string(bone_keys) +
                          " / morph keys " + std::to_string(morph_keys) + ") and its constraint graph (" +
                          (had_a_graph ? "one graph" : "none") +
                          "); its identity is retired, so the pool never hands that number out again";
    if (landing.models() == 0)
        message += "; it was the last model instance, so the scene now holds 0 model instance(s) and its order stands"
                   " empty - an empty scene is still a project, which saves and opens";
    else
        message += "; the scene now holds " + std::to_string(landing.models()) +
                   " model instance(s) and its order is " + the_order_text(landing) +
                   ", every one of them keeping its own number, its motion, its transform and its constraint graph";
    message += kTheCellsThisCallLeftAlone;
    note_the_write(answer.deltas, written);
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

AnswerWith<EditData> the_model_moved(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    if (!param_named(params, "identity"))
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: nobody named the model to move - a move names the model the way"
                                 " the readings write it down (#3), and a position is not an identity; nothing was"
                                 " done");
    std::size_t from = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, true, param_text(params, "identity"), &from, &refusal))
        return keep_the_document(std::move(answer), edit, "move_model: refusing: " + refusal + "; nothing was done");
    const std::string identity = the_model_identity_cell(edit, from);
    const std::string before = the_order_text(edit);
    int to = 0;
    (void)param_integer(params, "move_model", "to", &to);
    if (to < 0)
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: the position " + std::to_string(to) +
                                     " is negative, and a position in the scene's order is a whole number from 0;"
                                     " nothing was done");
    if (static_cast<std::size_t>(to) >= edit.models())
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: the value holds " + std::to_string(edit.models()) +
                                     " model instance(s) and only the positions 0.." +
                                     std::to_string(edit.models() - 1) + " exist (asked for position " +
                                     std::to_string(to) + "); nothing was done");
    if (from == static_cast<std::size_t>(to))
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: " + identity + " already stands at position " +
                                     std::to_string(to) +
                                     ": that is where it already stands, so nothing was moved and no undo entry was"
                                     " made; nothing was done");
    WrittenEdit written = a_model_moved(edit, from, static_cast<std::size_t>(to));
    if (!written.landed())
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: " + written.problem + "; nothing was done");
    const EditData &landing = written.value;
    answer.edit() = landing;
    const std::string message =
        "move_model: identity " + identity + " moved from " + std::to_string(from) + " to " + std::to_string(to) +
        "; the order before: " + before + "; the order after: " + the_order_text(landing) +
        "; every model keeps its own number, its motion, its transform and its own constraint graph" +
        kTheCellsThisCallLeftAlone;
    note_the_write(answer.deltas, written);
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&the_model_file_added)> == Writes{true, true, false});
static_assert(writes_of_the_implementation<decltype(&the_model_taken_out)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_model_moved)> == Writes{true, false, false});
//   These three write no cell of this layer's state: a model file is read, a scene is reordered, and not one cell of
//   the state beside the three values moves.
static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_file_added)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_taken_out)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_moved)>);

template <class Implementation>
Operator a_scene_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_scene_family() {
    Operator add = a_scene_operator("add_model", OperatorVisibility::Visible, the_model_file_added);
    add.summary = "append one model file to the scene: the file is read through the same asset cache a project load"
                  " reads its models through, the model joins the end of the scene's order with its own number, and"
                  " the models that were there keep their identity, their motion and their graph. The selection is"
                  " stood on the model this call appended (its identity and nothing else), so the next call of the"
                  " session is about the model that was just imported: add_model(path)";
    add.params = {OperatorParam{"path", true,
                                "the model file this call appends (a .pmx); a file that cannot be read is refused by"
                                " name and the scene is left as it was",
                                "", ParamType::Text, false}};
    add_operator(add);

    Operator remove = a_scene_operator("delete_model", OperatorVisibility::Visible, the_model_taken_out);
    remove.summary = "take one model instance out of the scene together with its motion, its transform and its own"
                     " constraint graph; the models after it move up by one position and keep their own numbers, and"
                     " the number of the one that was taken out is retired: delete_model(model)";
    remove.params = {OperatorParam{"model", false,
                                   "which model this call takes out, by the identity the readings report (#3); left"
                                   " out means the model the selection stands on. A position is not an identity, so a"
                                   " number without the #, or one no model of this scene carries, is refused by name",
                                   "", ParamType::Text, false}};
    add_operator(remove);

    Operator move = a_scene_operator("move_model", OperatorVisibility::Visible, the_model_moved);
    move.summary = "move one model instance to another position in the scene's order: the order is edit data, so one"
                   " call is one step, and nothing but the order moves - every model keeps its own number, its"
                   " motion, its transform and its own constraint graph. A move to the position the model already"
                   " stands on moves nothing and is refused by name: move_model(identity, to)";
    move.params = {
        OperatorParam{"identity", true,
                      "the model to move, by the identity the readings report (#3): a position is not an identity, so"
                      " a number without the #, or one no model of this scene carries, is refused by name",
                      "", ParamType::Text, false},
        OperatorParam{"to", true,
                      "the position in the scene's order that model moves to, as a whole number (0 is the first); a"
                      " position this scene does not have, and the one the model already stands on, are refused by"
                      " name",
                      "", ParamType::Integer, false}};
    add_operator(move);
}

}
}
