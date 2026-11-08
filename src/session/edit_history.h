#pragma once

#include "session/edit_data.h"

#include <cstddef>
#include <vector>

namespace mmdm {
namespace session {

//   A chain of old edit data values with a cursor in it. Not a member of any session: the caller holds it and
//   hands it to the calls that need it. Outside the write doors it has exactly two moves: note the value a write
//   produced (which truncates the redo tail), and move the cursor.
class EditHistory {
  public:
    EditHistory();
    explicit EditHistory(const EditData &value);

    bool empty() const { return values_.empty(); }
    std::size_t depth() const { return values_.size(); }
    std::size_t cursor() const { return cursor_; }
    bool can_step_back() const { return cursor_ > 0 && cursor_ < values_.size(); }
    bool can_step_forward() const { return !values_.empty() && cursor_ + 1 < values_.size(); }

    //   Precondition: !empty().
    const EditData &value() const { return values_[cursor_]; }

    void note_the_value_after_a_write(const EditData &value);
    //   Preconditions: can_step_back() / can_step_forward().
    const EditData &step_back();
    const EditData &step_forward();
    void clear();

  private:
    std::vector<EditData> values_;
    std::size_t cursor_ = 0;
};

//   The value the project was last saved at. Dirty is the two identities not being equal: a value cannot be half
//   saved, so there is nothing to compare field by field.
struct SavePoint {
    EditData value;

    bool dirty_against(const EditData &current) const { return value.identity() != current.identity(); }
};

}
}
