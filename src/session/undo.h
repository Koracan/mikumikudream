//   ① **0 条 delta 的事务不压栈**：一次"拖了没动"（no-op）不许在栈里留一条空记录 ——
#pragma once

#include "operators/interaction_context.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

std::string edit_delta_text(const EditDelta &delta);

struct UndoEntry {
    std::string label;                    // 这一次手势是什么（"drag-release" / "setkey" / …）
    std::vector<EditDelta> deltas;        // 异构 delta 列表（今天全是 BoneKey）
    std::string serialized() const;       // label + 逐条 delta 的规范化文本
};

class EditStack : public EditJournal {
public:
    void begin_gesture(const std::string &label);
    void end_gesture();                   // 0 条 delta ⇒ **不压栈**（空事务不进历史）
    void record(const EditDelta &delta) override;

    std::size_t depth() const { return entries_.size(); }
    std::size_t cursor() const { return cursor_; }
    bool in_gesture() const { return gesture_open_; }
    const std::string &pending_label() const { return pending_label_; }
    std::size_t pending_deltas() const { return pending_.size(); }
    std::string top_serialized() const;
    long long record_calls() const { return record_calls_; }          // record() 被叫了几次（含事务外）
    long long dangling_deltas() const { return dangling_deltas_; }    // 事务外收到的 delta 条数
    long long nested_gestures() const { return nested_gestures_; }    // 手势里又开手势的次数（应为 0）
    const std::string &dangling_problem() const { return dangling_problem_; }
    const std::string &nested_problem() const { return nested_problem_; }

    const UndoEntry *entry_above() const;   // cursor == 0 ⇒ nullptr（没有可撤销的）
    const UndoEntry *entry_below() const;   // cursor == depth ⇒ nullptr（没有可重做的）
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

class EditGesture {
public:
    EditGesture(EditStack &stack, std::string label) : stack_(stack), label_(std::move(label)) {
        stack_.begin_gesture(label_);
    }
    ~EditGesture() { stack_.end_gesture(); }
    EditGesture(const EditGesture &) = delete;
    EditGesture &operator=(const EditGesture &) = delete;
    const std::string &label() const { return label_; }

private:
    EditStack &stack_;
    std::string label_;
};

}  // namespace gui
}  // namespace mmdm
