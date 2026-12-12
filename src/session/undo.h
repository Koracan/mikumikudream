#pragma once

#include "session/edit_data.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   One history checkpoint keeps one version's root: measured at about 32 KB per checkpoint on a one-model session, so
//   this cap is about 32 MB of retained history. The oldest checkpoints go first; the newest value is never dropped.
constexpr std::size_t kUndoHistoryCheckpoints = 1024;

//   One value of the history: the edit data as it stood after that step. The first checkpoint is the value before the
//   first step and carries no label. A checkpoint is the value at that moment: once it is written, nothing writes it
//   again.
struct Checkpoint {
    std::string label;
    EditData value;
};

//   The history is a string of checkpoints with a cursor on the checkpoint the session holds. Three calls write it and
//   no other call does: a checkpoint appends the value the session now holds, and undo / redo move the cursor.
class EditStack {
  public:
    //   Appends the value this session holds. It becomes a checkpoint only when the value is not the one the cursor
    //   already names: a step that lands the value it started from is not a step (and it is not allowed to end the
    //   redo tail either). Answers whether it appended.
    bool push_checkpoint(std::string label, const EditData &value);

    std::size_t depth() const { return checkpoints_.empty() ? 0 : checkpoints_.size() - 1; }
    std::size_t cursor() const { return cursor_; }
    //   The identity of the value the cursor stands on: the other half of the one invariant the history carries
    //   (the session's edit data is always the checkpoint its cursor names).
    Identity history_checkpoint_identity() const;

    //   The step above the cursor (what an undo takes back) and the step below it (what a redo puts back). Their
    //   values are where that step lands: the value before the step above, the value after the step below.
    const Checkpoint *checkpoint_above() const;
    const Checkpoint *checkpoint_below() const;
    const EditData *value_above() const;
    const EditData *value_below() const;
    void set_cursor(std::size_t cursor);

    void clear();
    void start_history_over(const EditData &value);

  private:
    std::vector<Checkpoint> checkpoints_;
    std::size_t cursor_ = 0;
};

}
}
