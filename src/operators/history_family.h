#pragma once

#include <vector>

namespace mmdm {
namespace operators {

struct Operator;

//   The name a scope close puts the checkpoint under: the host's listener calls it, and the history family puts that
//   one name in the table.
inline constexpr const char *kCheckpointOperatorName = "push_checkpoint";

//   The key a history-writing face enters the table with: its constructor is private and the history family's file is
//   its only friend. The ordinary construction door refuses a face that writes the history, so an implementation
//   outside that file has no way in: it can neither pass that door nor present this key. The three calls that file
//   puts in the table are the history's only writers, and that is a fact the compiler keeps.
class HistoryWriterKey {
  public:
    HistoryWriterKey(const HistoryWriterKey &) = default;
    HistoryWriterKey &operator=(const HistoryWriterKey &) = default;

  private:
    //   A user-provided constructor and not a defaulted one: a defaulted one would leave this class an aggregate,
    //   and an aggregate can be brace-initialized by anyone, access control and all.
    HistoryWriterKey() {}
    friend std::vector<Operator> history_operators();
};

}
}
