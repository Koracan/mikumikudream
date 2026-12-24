module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <cstddef>
#include <algorithm>
#include <string>
#include <utility>
#include <vector>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_gizmo;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

void write_added_identity(OperatorData data, const std::string &identity) { data.text(identity); }

void declare_added_identity(io::DataSink &sink) { write_added_identity(OperatorData(sink), std::string()); }

VerdictWith<EditData, session::View> model_file_added(const op::add_model &params, OperatorData data,
                                                      const EditData &edit, const session::View &view,
                                                      const session::EditStack &) {
    VerdictWith<EditData, session::View> answer;
    const OperatorId op = params.operator_id;
    const std::string path{*params.path};
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: this call names no path, and a model is read from a file - name one"
                                      " (nothing was added: the scene is the one that was open)"));
    ModelFileCells cells;
    cells.path = path;
    cells.reference = path;
    const ModelFileRead read = model_a_file_holds(cells);
    if (read.asset == nullptr)
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal("adding model ")
                             .literal(io::quote(path))
                             .literal(" failed:")
                             .literal(read.problem)
                             .literal(" (the scene is untouched: the file is read before anything is appended, and not"
                                      " one byte of the value was written)"));
    ModelAddWrite add;
    add.model = read.model;
    add.at = edit.models();
    WrittenEdit written = a_model_added(edit, add);
    if (!written.landed())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal("adding model ")
                             .literal(io::quote(path))
                             .literal(" failed:")
                             .literal(written.problem)
                             .literal(" (the scene is untouched: not one byte was written)"));
    answer.edit() = std::move(written.value);
    const EditData &landing = answer.edit();
    const Model *appended = answer.edit().model_at(add.at);
    const int appended_identity = appended == nullptr ? 0 : appended->model_identity();
    answer.view() = session::write_selection(view, session::selection_on_model(view.selection(), appended_identity));
    write_added_identity(data, model_identity_cell(landing, add.at));
    return answer;
}

//   The view after a model leaves: a selection standing on the model that went stands on the model that took its
//   place - the one at that position, and the last one when the removed model stood at the end - and on none when the
//   scene is left holding no model. A selection on another model is left where it stands.
session::View the_selection_after_a_model_left(const EditData &landing, const session::View &view, std::size_t removed,
                                               int removed_identity) {
    if (view.selection().model_identity != removed_identity)
        return view;
    if (landing.models() == 0)
        return session::write_selection(view, session::Selection{});
    const std::size_t taking_its_place = std::min(removed, landing.models() - 1);
    return session::write_selection(
        view, session::selection_on_model(view.selection(), model_identity_at(landing, taking_its_place)));
}

VerdictWith<EditData, session::View> model_taken_out(const op::delete_model &params, const EditData &edit,
                                                     const session::View &view, const session::EditStack &) {
    VerdictWith<EditData, session::View> answer;
    const OperatorId op = params.operator_id;
    if (edit.models() == 0)
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": this scene holds 0 model instance(s) - there is nothing to take out (0"
                                      " is a legal scene, not a missing model); nothing was done"));
    std::size_t model = 0;
    std::string refusal;
    const bool named = static_cast<bool>(params.model);
    const std::string_view text = named ? *params.model : std::string_view{};
    if (!model_a_call_names(edit, view, named, text, &model, &refusal))
        return keep_both(
            std::move(answer), edit, view,
            TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
    const Model *going = edit.model_at(model);
    if (going == nullptr)
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: no model of this scene stands at position ")
                             .integer(static_cast<long long>(model))
                             .literal("; nothing was done"));
    const int removed_identity = model_identity_at(edit, model);
    WrittenEdit written = a_model_removed(edit, model);
    if (!written.landed())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": model ")
                             .integer(static_cast<long long>(model))
                             .literal(" was refused:")
                             .literal(written.problem)
                             .literal("; nothing was done"));
    answer.edit() = std::move(written.value);
    answer.view() = the_selection_after_a_model_left(answer.edit(), view, model, removed_identity);
    return answer;
}

VerdictWith<EditData> model_moved(const op::move_model &params, const EditData &edit, const session::View &view,
                                  const session::EditStack &) {
    VerdictWith<EditData> answer;
    const OperatorId op = params.operator_id;
    std::size_t from = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, true, *params.identity, &from, &refusal))
        return keep_edit_data(
            std::move(answer), edit,
            TextBuilder().literal(name_of(op)).literal(": refusing: ").literal(refusal).literal("; nothing was done"));
    const std::string identity = model_identity_cell(edit, from);
    const long long to = *params.to;
    if (to < 0)
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: the position ")
                                  .integer(to)
                                  .literal(" is negative, and a position in the scene's order is a whole number from"
                                           " 0; nothing was done"));
    if (static_cast<std::size_t>(to) >= edit.models())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: the value holds ")
                                  .integer(static_cast<long long>(edit.models()))
                                  .literal(" model instance(s) and only the positions 0..")
                                  .integer(static_cast<long long>(edit.models() - 1))
                                  .literal(" exist (asked for position ")
                                  .integer(to)
                                  .literal("); nothing was done"));
    if (from == static_cast<std::size_t>(to))
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: ")
                                  .literal(identity)
                                  .literal(" already stands at position ")
                                  .integer(to)
                                  .literal(": that is where it already stands, so nothing was moved and no undo entry"
                                           " was made; nothing was done"));
    WrittenEdit written = a_model_moved(edit, from, static_cast<std::size_t>(to));
    if (!written.landed())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: ")
                                  .literal(written.problem)
                                  .literal("; nothing was done"));
    answer.edit() = std::move(written.value);
    return answer;
}

}

MMDM_BIND(add_model, model_file_added, nullptr, declare_added_identity,
          "append one model file to the scene and answer the identity the appended model carries, the number "
          "move_model takes directly")

MMDM_BIND(delete_model, model_taken_out, nullptr, declare_nothing,
          "take one model instance and its motion out of the scene, moving the selection to the model that "
          "takes its place when it stood on the removed one; nothing is answered")

MMDM_BIND(move_model, model_moved, nullptr, declare_nothing,
          "move one model instance to another position in the scene's order; only the order changes and "
          "nothing is answered")

}
}
