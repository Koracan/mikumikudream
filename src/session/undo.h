#pragma once

#include "session/edit_data.h"
#include "session/edit_delta.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

std::string edit_delta_text(const EditDelta &delta);

//   One history cell keeps one version's root: measured at about 32 KB per cell on a one-model session, so this cap
//   is about 32 MB of retained history. The oldest cells go first; the newest value is never dropped.
constexpr std::size_t kUndoHistoryCells = 1024;

//   One value of the history: the edit data as it stood after that step, plus the deltas the step wrote (readings).
//   The first entry is the value before the first step and carries no label and no deltas.
//   A cell is the value at that moment: once it is written, nothing writes it again.
struct UndoEntry {
    std::string label;
    std::vector<EditDelta> deltas;
    EditData value;
    std::string serialized() const;
};

//   The history is a string of values with a cursor on the value the session holds. Three calls write it and no
//   other call does: a checkpoint appends the value the session now holds, and undo / redo move the cursor. The
//   deltas are kept only for the readings a step reports (its label, how many writes it carried, the subject it
//   named). A write of edit data hands its delta to note_the_delta_of_this_scope and makes no cell: the cell is the
//   checkpoint's, and a scope that wrote nothing pushes nothing.
class EditStack {
  public:
    void note_the_delta_of_this_scope(const EditDelta &delta);
    //   Appends the value this session holds, together with every delta noted since the last checkpoint. The cell it
    //   appends is a cell only when the value is not the one the cursor already names: a step that lands the value it
    //   started from is not a step (and it is not allowed to end the redo tail either). Answers whether it appended.
    bool push_the_checkpoint(std::string label, const EditData &value);

    std::size_t depth() const { return entries_.empty() ? 0 : entries_.size() - 1; }
    std::size_t cursor() const { return cursor_; }
    //   The identity of the value the cursor stands on: the other half of the one invariant the history carries
    //   (the session's edit data is always the cell its cursor names).
    Identity history_cell_identity() const;
    std::size_t unclaimed_deltas() const { return unclaimed_.size(); }
    std::string top_serialized() const;

    //   The step above the cursor (what an undo takes back) and the step below it (what a redo puts back). Their
    //   values are where that step lands: the value before the step above, the value after the step below.
    const UndoEntry *entry_above() const;
    const UndoEntry *entry_below() const;
    const EditData *value_above() const;
    const EditData *value_below() const;
    void set_cursor(std::size_t cursor);

    void clear();
    void start_the_history_over(const EditData &value);

  private:
    std::vector<UndoEntry> entries_;
    std::size_t cursor_ = 0;
    std::vector<EditDelta> unclaimed_;
};

}
}
