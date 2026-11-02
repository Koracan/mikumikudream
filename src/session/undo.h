#pragma once

#include "operators/interaction_context.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

std::string edit_delta_text(const EditDelta &delta);

struct UndoEntry {
    std::string label;
    std::vector<EditDelta> deltas;
    std::string serialized() const;
};

class EditStack : public EditJournal {
  public:
    void begin_gesture(const std::string &label);
    void end_gesture();
    void record(const EditDelta &delta) override;

    std::size_t depth() const { return entries_.size(); }
    std::size_t cursor() const { return cursor_; }
    bool in_gesture() const { return gesture_open_; }
    const std::string &pending_label() const { return pending_label_; }
    std::size_t pending_deltas() const { return pending_.size(); }
    std::string top_serialized() const;
    long long record_calls() const { return record_calls_; }
    long long dangling_deltas() const { return dangling_deltas_; }
    long long nested_gestures() const { return nested_gestures_; }
    const std::string &dangling_problem() const { return dangling_problem_; }
    const std::string &nested_problem() const { return nested_problem_; }

    const UndoEntry *entry_above() const;
    const UndoEntry *entry_below() const;
    void set_cursor(std::size_t cursor);

    void clear();

  private:
    std::vector<UndoEntry> entries_;
    std::size_t cursor_ = 0;
    bool gesture_open_ = false;
    std::string gesture_label_;
    std::vector<EditDelta> pending_;
    std::string pending_label_;
    long long record_calls_ = 0;
    long long dangling_deltas_ = 0;
    long long nested_gestures_ = 0;
    std::string dangling_problem_;
    std::string nested_problem_;
};

//  已经开着一层事务时，这一层并进去而不是再开一层（一次交互手势里落下的写、口在一次调用两头开的那一条，
//  都是这件事）：于是收尾时把外面那一笔交出去的是最先开的那一层。
class EditGesture {
  public:
    EditGesture(EditStack &stack, std::string label)
        : stack_(stack), label_(std::move(label)), opened_(!stack_.in_gesture()) {
        if (opened_)
            stack_.begin_gesture(label_);
    }
    ~EditGesture() {
        if (opened_)
            stack_.end_gesture();
    }
    EditGesture(const EditGesture &) = delete;
    EditGesture &operator=(const EditGesture &) = delete;
    const std::string &label() const { return label_; }

  private:
    EditStack &stack_;
    std::string label_;
    bool opened_ = false;
};

}
}
