module;

#include <cstddef>
#include <deque>
#include <utility>
#include <vector>

module mmdm.pose;

import mmdm.model;
import mmdm.types;

namespace mmdm {

void PoseSet::resize(std::size_t models) {
    if (rows_.size() < models)
        rows_.resize(models);
}

//   收下整份姿态的唯一入口：行与"这些姿态算在哪一帧"一起写进这一份表，持有者那一格帧账因此只有一个写者。
void PoseSet::adopt(std::vector<PoseChannel> rows, FrameIndex frame) {
    resize(rows.size());
    for (std::size_t model = 0; model < rows.size(); model++) {
        rows_[model] = std::move(rows[model]);
        rows_[model].frame = frame;
    }
    frame_ = frame;
}

}
