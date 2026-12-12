#pragma once

namespace mmdm {
namespace operators {

//   The name a scope close puts the checkpoint under: the host's listener calls it, and the family below registers
//   that one name.
inline constexpr const char *kCheckpointOperatorName = "push_checkpoint";

//   The history family's one registration hook: the three calls that write the edit history and nothing else. A
//   checkpoint appends the value the session now holds; undo and redo move the cursor one checkpoint and hand back
//   that checkpoint's value. None of them writes the view.
void register_history_family();

//   The key a history-writing face enters the table with: its constructor is private and the family's one hook is
//   its only friend. The ordinary registration door refuses a face that writes the history, so an implementation
//   outside this family has no way in: it can neither pass that door nor present this key. The three calls below are
//   the history's only writers, and that is a fact the compiler keeps.
class HistoryWriterKey {
  public:
    HistoryWriterKey(const HistoryWriterKey &) = default;
    HistoryWriterKey &operator=(const HistoryWriterKey &) = default;

  private:
    //   A user-provided constructor and not a defaulted one: a defaulted one would leave this class an aggregate,
    //   and an aggregate can be brace-initialized by anyone, access control and all.
    HistoryWriterKey() {}
    friend void register_history_family();
};

}
}
