#pragma once

namespace mmdm::operators {

namespace op {
struct push_checkpoint;
struct undo;
struct redo;
}

class HistoryWriterKey {
    HistoryWriterKey() {}
    friend struct op::push_checkpoint;
    friend struct op::undo;
    friend struct op::redo;
};

}
