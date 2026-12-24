module;

#include <utility>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {
namespace session {

bool EditStack::push_checkpoint(std::string label, const EditData &value) {
    //   The step's own value is what decides: a scope that landed the value the cursor already names is not a step,
    //   and pushing it would leave a checkpoint that undoes to itself (and would cut the redo tail for nothing).
    if (value.identity() == history_checkpoint_identity())
        return false;
    //   The value before the first step is a checkpoint of the history too: it is where the first undo lands.
    if (checkpoints_.empty()) {
        checkpoints_.push_back(Checkpoint{std::string(), value});
        cursor_ = 0;
    }
    //   A step taken after an undo ends the redo tail: the values above the cursor go away. The save point is an
    //   identity, not a checkpoint of this list, so nothing here can delete it.
    if (cursor_ + 1 < checkpoints_.size())
        checkpoints_.resize(cursor_ + 1);
    checkpoints_.push_back(Checkpoint{std::move(label), value});
    cursor_ = checkpoints_.size() - 1;
    if (checkpoints_.size() > kUndoHistoryCheckpoints + 1) {
        const std::size_t dropped = checkpoints_.size() - (kUndoHistoryCheckpoints + 1);
        checkpoints_.erase(checkpoints_.begin(), checkpoints_.begin() + static_cast<std::ptrdiff_t>(dropped));
        cursor_ = cursor_ >= dropped ? cursor_ - dropped : 0;
    }
    return true;
}

const Checkpoint *EditStack::checkpoint_above() const {
    if (cursor_ == 0 || cursor_ >= checkpoints_.size())
        return nullptr;
    return &checkpoints_[cursor_];
}

const Checkpoint *EditStack::checkpoint_below() const {
    if (cursor_ + 1 >= checkpoints_.size())
        return nullptr;
    return &checkpoints_[cursor_ + 1];
}

const EditData *EditStack::value_above() const {
    if (cursor_ == 0 || cursor_ > checkpoints_.size())
        return nullptr;
    return &checkpoints_[cursor_ - 1].value;
}

const EditData *EditStack::value_below() const {
    if (cursor_ + 1 >= checkpoints_.size())
        return nullptr;
    return &checkpoints_[cursor_ + 1].value;
}

//   The identity of the value the cursor stands on. A history that holds no checkpoint yet answers the identity of the
//   empty value it starts from: the first checkpoint is made of that value, so the two are the same version.
Identity EditStack::history_checkpoint_identity() const {
    static const Identity value_it_starts_from = EditData{}.identity();
    if (checkpoints_.empty())
        return value_it_starts_from;
    return checkpoints_[cursor_].value.identity();
}

void EditStack::set_cursor(std::size_t cursor) {
    cursor_ = checkpoints_.empty() ? 0 : (cursor >= checkpoints_.size() ? checkpoints_.size() - 1 : cursor);
}

void EditStack::start_history_over(const EditData &value) {
    clear();
    Checkpoint first;
    first.value = value;
    checkpoints_.push_back(std::move(first));
    cursor_ = 0;
}

void EditStack::clear() {
    checkpoints_.clear();
    cursor_ = 0;
}

}
}
