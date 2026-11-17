#include "session/undo.h"

#include <utility>

namespace mmdm {
namespace session {

bool EditStack::push_the_checkpoint(std::string label, const EditData &value) {
    //   The step's own value is what decides: a scope that landed the value the cursor already names is not a step,
    //   and pushing it would leave a cell that undoes to itself (and would cut the redo tail for nothing).
    if (value.identity() == history_cell_identity())
        return false;
    //   The value before the first step is a cell of the history too: it is where the first undo lands.
    if (entries_.empty()) {
        entries_.push_back(UndoEntry{std::string(), value});
        cursor_ = 0;
    }
    //   A step taken after an undo ends the redo tail: the values above the cursor go away. The save point is an
    //   identity, not a cell of this list, so nothing here can delete it.
    if (cursor_ + 1 < entries_.size())
        entries_.resize(cursor_ + 1);
    entries_.push_back(UndoEntry{std::move(label), value});
    cursor_ = entries_.size() - 1;
    if (entries_.size() > kUndoHistoryCells + 1) {
        const std::size_t dropped = entries_.size() - (kUndoHistoryCells + 1);
        entries_.erase(entries_.begin(), entries_.begin() + static_cast<std::ptrdiff_t>(dropped));
        cursor_ = cursor_ >= dropped ? cursor_ - dropped : 0;
    }
    return true;
}

const UndoEntry *EditStack::entry_above() const {
    if (cursor_ == 0 || cursor_ >= entries_.size())
        return nullptr;
    return &entries_[cursor_];
}

const UndoEntry *EditStack::entry_below() const {
    if (cursor_ + 1 >= entries_.size())
        return nullptr;
    return &entries_[cursor_ + 1];
}

const EditData *EditStack::value_above() const {
    if (cursor_ == 0 || cursor_ > entries_.size())
        return nullptr;
    return &entries_[cursor_ - 1].value;
}

const EditData *EditStack::value_below() const {
    if (cursor_ + 1 >= entries_.size())
        return nullptr;
    return &entries_[cursor_ + 1].value;
}

//   The identity of the value the cursor stands on. A history that holds no cell yet answers the identity of the
//   empty value it starts from: the first cell is made of that value, so the two are the same version.
Identity EditStack::history_cell_identity() const {
    static const Identity the_value_it_starts_from = EditData{}.identity();
    if (entries_.empty())
        return the_value_it_starts_from;
    return entries_[cursor_].value.identity();
}

void EditStack::set_cursor(std::size_t cursor) {
    cursor_ = entries_.empty() ? 0 : (cursor >= entries_.size() ? entries_.size() - 1 : cursor);
}

void EditStack::start_the_history_over(const EditData &value) {
    clear();
    UndoEntry first;
    first.value = value;
    entries_.push_back(std::move(first));
    cursor_ = 0;
}

void EditStack::clear() {
    entries_.clear();
    cursor_ = 0;
}

}
}
