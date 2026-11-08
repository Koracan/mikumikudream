#include "session/edit_history.h"

namespace mmdm {
namespace session {

EditHistory::EditHistory() = default;

EditHistory::EditHistory(const EditData &value) : values_(1, value), cursor_(0) {}

void EditHistory::note_the_value_after_a_write(const EditData &value) {
    if (values_.empty()) {
        values_.push_back(value);
        cursor_ = 0;
        return;
    }
    if (values_[cursor_].identity() == value.identity())
        return;
    values_.erase(values_.begin() + static_cast<std::ptrdiff_t>(cursor_) + 1, values_.end());
    values_.push_back(value);
    cursor_ = values_.size() - 1;
}

const EditData &EditHistory::step_back() {
    if (can_step_back())
        cursor_--;
    return values_[cursor_];
}

const EditData &EditHistory::step_forward() {
    if (can_step_forward())
        cursor_++;
    return values_[cursor_];
}

void EditHistory::clear() {
    values_.clear();
    cursor_ = 0;
}

}
}
