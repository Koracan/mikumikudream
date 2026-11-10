#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"

#include <cstddef>
#include <string>
#include <utility>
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

//   The history is a string of values with a cursor on the value the session holds. Undo and redo move the cursor;
//   the value they land on is the whole input, not a replay of the deltas that produced it. The deltas are kept only
//   for the readings a step reports (its label, how many writes it carried, the subject it named).
class EditStack {
  public:
    void begin_gesture(std::string label, const EditData &value);
    void end_gesture(const EditData &value);
    void record(const EditDelta &delta);
    //   A call is the outer edge of one transaction: several calls inside one gesture join it, and only the
    //   outermost call that opened it closes it. The count of calls is the history's own, like its cursor.
    void begin_a_call(const std::string &label, const EditData &value);
    void end_a_call(const EditData &value);

    std::size_t depth() const { return entries_.empty() ? 0 : entries_.size() - 1; }
    std::size_t cursor() const { return cursor_; }
    //   The identity of the value the cursor stands on: the other half of the one invariant the history carries
    //   (the session's edit data is always the cell its cursor names).
    Identity history_cell_identity() const;
    bool in_gesture() const { return gesture_open_; }
    const std::string &pending_label() const { return pending_label_; }
    std::size_t pending_deltas() const { return pending_.size(); }
    std::string top_serialized() const;
    long long record_calls() const { return record_calls_; }
    long long dangling_deltas() const { return dangling_deltas_; }
    long long nested_gestures() const { return nested_gestures_; }
    const std::string &dangling_problem() const { return dangling_problem_; }
    const std::string &nested_problem() const { return nested_problem_; }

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
    bool gesture_open_ = false;
    std::size_t calls_open_ = 0;
    bool the_call_opened_the_gesture_ = false;
    std::string gesture_label_;
    std::vector<EditDelta> pending_;
    std::string pending_label_;
    EditData pending_before_;
    long long record_calls_ = 0;
    long long dangling_deltas_ = 0;
    long long nested_gestures_ = 0;
    std::string dangling_problem_;
    std::string nested_problem_;
};

//   Already inside a transaction, this layer joins it instead of opening a second one (the writes one gesture leaves,
//   and the two ends one call opens, are the same thing): the outermost layer hands the step over at its close.
class EditGesture {
  public:
    EditGesture(EditStack &stack, const EditData &value, std::string label)
        : stack_(stack), value_(value), label_(std::move(label)), opened_(!stack_.in_gesture()) {
        if (opened_)
            stack_.begin_gesture(label_, value_);
    }
    ~EditGesture() {
        if (opened_)
            stack_.end_gesture(value_);
    }
    EditGesture(const EditGesture &) = delete;
    EditGesture &operator=(const EditGesture &) = delete;
    const std::string &label() const { return label_; }

  private:
    EditStack &stack_;
    const EditData &value_;
    std::string label_;
    bool opened_ = false;
};

}
}
