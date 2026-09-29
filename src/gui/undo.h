// 票 17：**撤销栈**（ADR-0012 的最后一格：栈的策略住在会话里）。
//
// ★ 它是什么 ★
//
//   * 一个 \`EditJournal\`（票 32 的那个唯一钩子）：算子只**报告事实**（一次编辑 = 一条 delta），
//     事务边界由**宿主的一次手势**开合（begin_gesture / end_gesture）；
//   * 一个事务的载荷 = **异构 delta 列表**（ADR-0011 补记：一次抓取 = Motion 里一条键 + 图里一条
//     标记 ⇒ 事务不能等于"一条记录"）。今天只有 EditDeltaKind::BoneKey；票 40 只加 variant；
//   * 栈里**只有编辑数据**（delta 的两条整记录 + 那几个 bit）—— **没有**姿态、没有帧缓存、没有物理
//     世界、没有求值结果（票面第 1 条：那些是**派生量**，撤销之后由 refresh_after_edit() 重算）；
//   * **不进工程文件、不跨会话**（票面第 5 条）：它活在这个会话对象里，进程结束就没了。
//
// ★ 两条会失败的路（写在这里，反证见 tests/test_17_undo.py）★
//
//   ① **0 条 delta 的事务不压栈**：一次"拖了没动"（no-op）不许在栈里留一条空记录 ——
//      否则判据 6（擦洗四段）读到的 depth 会自己长；
//   ② **事务外收到 delta ⇒ 点名 + 计数，绝不静默并入上一个事务**：那是"某个入口忘了开事务"
//      这一整类缺陷的**唯一**可见面（并进去 = 撤销时多撤一条、用户看见的与做的不一致）。
//
// ★ 它**不引用** Scene（因此不是第二个写者）★：它只存 delta。写回只有一条路
//（gui/edit_seam.h 的两个入口 -> 算子核心），撤销也一样（motion_restore_record 动词）。
#pragma once

#include "operators/interaction_context.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 一条 delta 的**规范化文本**（"栈顶字节"就是它：稳定、可逐位比、人也能读）。
// 它覆盖 delta 的**每一格**（含两条整记录的每一个字段与两个原字节向量）—— 少一格就有一条判据
// 看不见的洞；原字节向量按 sha256 印（长度 + 摘要，逐位可比且不会把日志撑爆）。
std::string edit_delta_text(const EditDelta &delta);

// 一次手势 = 一个事务（一条撤销条目）。
struct UndoEntry {
    std::string label;                    // 这一次手势是什么（"drag-release" / "setkey" / …）
    std::vector<EditDelta> deltas;        // 异构 delta 列表（今天全是 BoneKey）
    std::string serialized() const;       // label + 逐条 delta 的规范化文本
};

// 撤销栈（会话持有；**不**引用 Scene）。
//
// 游标的约定（**一处定义，别处只读**）：
//   * \`depth()\`  = 条目数（撤销**不会**让它变小；undo 之后新的手势会截断重做尾巴）；
//   * \`cursor()\` = "已经回到的条目数" = entries[0..cursor) 都已生效 ⇒
//       - undo 取 entries[cursor-1]，成功后 cursor-1（cursor==0 ⇒ 没有可撤销的）；
//       - redo 取 entries[cursor]，成功后 cursor+1（cursor==depth ⇒ 没有可重做的）。
//   * \`top_serialized()\` = entries[cursor-1] 的序列化（cursor==0 ⇒ 空串 = 没有可撤销的条目）。
class EditStack : public EditJournal {
public:
    // ---- 事务边界（宿主在一次手势上开合）----
    void begin_gesture(const std::string &label);
    void end_gesture();                   // 0 条 delta ⇒ **不压栈**（空事务不进历史）
    // ---- EditJournal ----
    void record(const EditDelta &delta) override;

    // ---- 只读出口（判据 6 的四段就是读它们；**不许**拿摘要当代理）----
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

    // ---- undo / redo 取用（**只**它们两处 + 源码级反证）----
    const UndoEntry *entry_above() const;   // cursor == 0 ⇒ nullptr（没有可撤销的）
    const UndoEntry *entry_below() const;   // cursor == depth ⇒ nullptr（没有可重做的）
    // 只有 undo()/redo() 与**源码级反证**会调它。它存在的理由是"只动游标"那条失败路要能**只动游标**
    // 而别的一个字节都不碰（反证的改动必须真的改变被测的那个数，见 docs/agents/test-disciplines.md）。
    void set_cursor(std::size_t cursor);

    // 会话关闭/重新装载 = 新会话 ⇒ 空栈（票面第 5 条；reload 时由调用方清）。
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

// RAII 的事务边界：构造 = begin_gesture，析构 = end_gesture。
//
// 为什么用 RAII 而不是在每个 return 前手写：手势入口（release() / run_edit_op() / run_keypose_op()）
// 都有**多条早退路径**（没有正在进行的拖拽 / 没有选中的骨 / 参数错），手写必然漏一处；漏掉的那一处
// 会让**下一次**编辑并进上一次的事务 —— 那正是"静默并事务"这个缺陷。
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
