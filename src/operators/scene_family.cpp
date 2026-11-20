#include "operators/scene_family.h"

#include "session/edit_data_write.h"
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

//   The scene's order as the readings write it: one identity per model instance, in the order the scene stands in.
void write_the_order_data(OperatorData data, const EditData &edit) {
    data.key("order").begin_array();
    for (const std::string &identity : model_order(edit))
        data.text(identity);
    data.end_array();
}

//   What an import wrote: the model it appended, the identity the pool gave it, the bones it carries, and the scene it
//   joined. The selection's own cell is the view's, and this is the whole of what the answer knows about it.
void write_the_model_added_data(OperatorData data, std::size_t at, const std::string &identity, std::size_t bones,
                                const EditData &landing) {
    data.key("model").integer(static_cast<long long>(at));
    data.key("identity").text(identity);
    data.key("bones").integer(static_cast<long long>(bones));
    data.key("instances").integer(static_cast<long long>(landing.models()));
    write_the_order_data(data, landing);
}

//   What a removal took out: the model, its identity, the keys of the motion that went with it and the graph it carried,
//   plus the scene it left behind.
void write_the_model_removed_data(OperatorData data, std::size_t model, const std::string &identity,
                                  std::size_t bone_keys, std::size_t morph_keys, bool had_a_graph,
                                  const EditData &landing) {
    data.key("model").integer(static_cast<long long>(model));
    data.key("identity").text(identity);
    data.key("bone_keys").integer(static_cast<long long>(bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(morph_keys));
    data.key("graph").truth(had_a_graph);
    data.key("instances").integer(static_cast<long long>(landing.models()));
    write_the_order_data(data, landing);
}

//   What a move wrote: which model moved, from where to where, and the order the scene stands in afterwards.
void write_the_model_moved_data(OperatorData data, const std::string &identity, std::size_t from, std::size_t to,
                                const EditData &landing) {
    data.key("identity").text(identity);
    data.key("from").integer(static_cast<long long>(from));
    data.key("to").integer(static_cast<long long>(to));
    data.key("instances").integer(static_cast<long long>(landing.models()));
    write_the_order_data(data, landing);
}

AnswerWith<EditData, session::View> model_file_added(const Params &params, OperatorData data, const EditData &edit,
                                                     const session::View &view, const session::EditStack &) {
    AnswerWith<EditData, session::View> answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         "add_model: refusing: this call names no path, and a model is read from a file - name one"
                         " (nothing was added: the scene is the one that was open)");
    ModelFileCells cells;
    cells.path = path;
    cells.reference = path;
    const ModelFileRead read = model_a_file_holds(cells);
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
    //   A model that comes back carrying an action can move where the keys end: the landing settles the document's end
    //   cells, so a save writes what this value holds.
    answer.edit() = value_with_its_ends_settled(std::move(written.value));
    const EditData &landing = answer.edit();
    const ModelValue *appended = answer.edit().model_at(add.at);
    const int appended_identity = appended == nullptr ? 0 : appended->model_identity();
    answer.view() =
        session::write_the_selection(view, session::selection_on_the_model(view.selection(), appended_identity));
    write_the_model_added_data(data, add.at, model_identity_cell(landing, add.at), read.asset->skeleton.bones.size(),
                               landing);
    return answer;
}

AnswerWith<EditData> model_taken_out(const Params &params, OperatorData data, const EditData &edit,
                                     const session::View &view, const session::EditStack &) {
    AnswerWith<EditData> answer;
    if (edit.models() == 0)
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: this scene holds 0 model instance(s) - there is nothing to take out (0"
                                 " is a legal scene, not a missing model); nothing was done");
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal))
        return keep_the_document(std::move(answer), edit, "delete_model: refusing: " + refusal + "; nothing was done");
    const ModelValue *going = edit.model_at(model);
    if (going == nullptr)
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: refusing: no model of this scene stands at position " +
                                     std::to_string(model) + "; nothing was done");
    const std::string identity = model_identity_cell(edit, model);
    const std::size_t bone_keys = going->motion().bone_keyframe_count();
    const std::size_t morph_keys = going->motion().morph_keyframe_count();
    const bool had_a_graph = going->graph().present();
    WrittenEdit written = a_model_removed(edit, model);
    if (!written.landed())
        return keep_the_document(std::move(answer), edit,
                                 "delete_model: model " + std::to_string(model) + " was refused:" + written.problem +
                                     "; nothing was done");
    //   Taking a model out can shorten where the keys end, so the landing settles the document's end cells as well.
    answer.edit() = value_with_its_ends_settled(std::move(written.value));
    write_the_model_removed_data(data, model, identity, bone_keys, morph_keys, had_a_graph, answer.edit());
    return answer;
}

AnswerWith<EditData> model_moved(const Params &params, OperatorData data, const EditData &edit,
                                 const session::View &view, const session::EditStack &) {
    AnswerWith<EditData> answer;
    if (!param_named(params, "identity"))
        return keep_the_document(std::move(answer), edit,
                                 "move_model: refusing: nobody named the model to move - a move names the model the way"
                                 " the readings write it down (#3), and a position is not an identity; nothing was"
                                 " done");
    std::size_t from = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, true, param_text(params, "identity"), &from, &refusal))
        return keep_the_document(std::move(answer), edit, "move_model: refusing: " + refusal + "; nothing was done");
    const std::string identity = model_identity_cell(edit, from);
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
    answer.edit() = std::move(written.value);
    write_the_model_moved_data(data, identity, from, static_cast<std::size_t>(to), answer.edit());
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&model_file_added)> == Writes{true, true, false});
static_assert(writes_of_the_implementation<decltype(&model_taken_out)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&model_moved)> == Writes{true, false, false});
//   These three write no cell of this layer's state: a model file is read, a scene is reordered, and not one cell of
//   the state beside the three values moves.
static_assert(!touches_the_state_of_the_implementation<decltype(&model_file_added)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&model_taken_out)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&model_moved)>);

template <class Implementation>
Operator a_scene_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_scene_family() {
    Operator add = a_scene_operator("add_model", OperatorVisibility::Visible, model_file_added);
    add.summary = "append one model file to the scene: the file is read through the same asset cache a project load"
                  " reads its models through, the model joins the end of the scene's order with its own number, and"
                  " the models that were there keep their identity, their motion and their graph. The selection is"
                  " stood on the model this call appended (its identity and nothing else), so the next call of the"
                  " session is about the model that was just imported: add_model(path). Its data says what landed:"
                  " model is the position it took, identity the number the pool gave it, bones how many it carries,"
                  " instances and order the scene it joined";
    add.params = {OperatorParam{"path", true,
                                "the model file this call appends (a .pmx); a file that cannot be read is refused by"
                                " name and the scene is left as it was",
                                "", ParamType::Text, false}};
    add.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_model_added_data(data, 0, std::string(), 0, EditData{});
    };
    add_operator(add);

    Operator remove = a_scene_operator("delete_model", OperatorVisibility::Visible, model_taken_out);
    remove.summary = "take one model instance out of the scene: its motion, its transform and its own constraint graph"
                     " go with it, and the models after it move up by one position and keep their own numbers:"
                     " delete_model(model). Its data says what went: model, identity, bone_keys and morph_keys of the"
                     " motion that went with it, graph, and the instances and order the scene holds afterwards";
    remove.params = {OperatorParam{"model", false,
                                   "which model this call takes out, by the identity the readings report (#3); left"
                                   " out means the model the selection stands on. A position is not an identity, so a"
                                   " number without the #, or one no model of this scene carries, is refused by name",
                                   "", ParamType::Text, false}};
    remove.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_model_removed_data(data, 0, std::string(), 0, 0, false, EditData{});
    };
    add_operator(remove);

    Operator move = a_scene_operator("move_model", OperatorVisibility::Visible, model_moved);
    move.summary = "move one model instance to another position in the scene's order: the order is edit data, so one"
                   " call is one step, and nothing but the order moves - every model keeps its own number, its"
                   " motion, its transform and its own constraint graph. A move to the position the model already"
                   " stands on moves nothing and is refused by name: move_model(identity, to). Its data says what"
                   " moved: identity, from, to, instances and the order the scene stands in afterwards";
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
    move.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_model_moved_data(data, std::string(), 0, 0, EditData{});
    };
    add_operator(move);
}

}
}
