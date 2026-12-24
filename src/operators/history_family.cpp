module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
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
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

//   One checkpoint: the value this session now holds goes on the history. The value is the only judge: a scope that
//   landed the value the cursor already names is not a step.
VerdictWith<session::EditStack> checkpoint_of_this_scope(const op::push_checkpoint &params, const EditData &edit_data,
                                                         const session::View &, const session::EditStack &history) {
    std::string label(params.label.value_or({}));
    if (label.empty())
        label = "checkpoint";
    session::EditStack pushed = history;
    pushed.push_checkpoint(label, edit_data);
    VerdictWith<session::EditStack> answer;
    answer.history() = std::move(pushed);
    return answer;
}

//   Undo and redo are one implementation: the only difference is which way the cursor moves and which checkpoint of the
//   history that move names. A value the history does not hold yet is refused by name, because a scope that has
//   written and not closed has no step above or below it.
VerdictWith<EditData, session::View, session::EditStack> a_step_of_cursor(bool undo_direction, OperatorId op,
                                                                          const EditData &edit_data,
                                                                          const session::View &view,
                                                                          const session::EditStack &history) {
    const std::string_view action = name_of(op);
    const std::size_t depth = history.depth();
    const std::size_t cursor = history.cursor();
    const auto refused = [&](const TextBuilder &why) {
        VerdictWith<EditData, session::View, session::EditStack> answer;
        answer.edit() = edit_data;
        answer.view() = view;
        answer.history() = history;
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

    VerdictWith<EditData, session::View, session::EditStack> answer;
    answer.edit() = *target;
    answer.view() = view_on_the_edit_data(*target, view);
    answer.history() = std::move(stepped);
    return answer;
}

VerdictWith<EditData, session::View, session::EditStack> step_back(const op::undo &params, const EditData &edit_data,
                                                                   const session::View &view,
                                                                   const session::EditStack &history) {
    return a_step_of_cursor(true, params.operator_id, edit_data, view, history);
}

VerdictWith<EditData, session::View, session::EditStack> step_forward(const op::redo &params, const EditData &edit_data,
                                                                      const session::View &view,
                                                                      const session::EditStack &history) {
    return a_step_of_cursor(false, params.operator_id, edit_data, view, history);
}

}

MMDM_BIND(push_checkpoint, checkpoint_of_this_scope, nullptr, declare_nothing,
          "append the edit data this session now holds to its history. A value that did not move is not a "
          "step: nothing is appended. It writes the history and nothing else",
          HistoryWriterKey{})

MMDM_BIND(undo, step_back, nullptr, declare_nothing,
          "step the history's cursor back one checkpoint and hand back that checkpoint's edit data, with the "
          "history the cursor now names. It writes the edit data and the history, and it stands the selection on "
          "a model that checkpoint carries: the one it already stood on while the checkpoint carries that "
          "identity, and the checkpoint's first model otherwise (a checkpoint that carries no model leaves a "
          "selection that names none). A scope that has written the edit data and has not closed has no step to "
          "take back - one step is one scope",
          HistoryWriterKey{})

MMDM_BIND(redo, step_forward, nullptr, declare_nothing,
          "step the history's cursor forward one checkpoint and hand back that checkpoint's edit data, with the "
          "history the cursor now names. It writes the edit data and the history, and it stands the selection on "
          "a model that checkpoint carries: the one it already stood on while the checkpoint carries that "
          "identity, and the checkpoint's first model otherwise. A step taken after an undo starts a new tail and "
          "drops the checkpoints that stood above the cursor",
          HistoryWriterKey{})

}
}
