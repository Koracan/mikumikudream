module;

#include <cstddef>
#include <deque>
#include <vector>

export module mmdm.pose;

import mmdm.model;
import mmdm.types;

export namespace mmdm {

//   一份姿态表：每份模型一格通道，加上"这些姿态是哪一帧算出来的"这一格内部账。
//   每模型的运行时握着一格通道的引用，所以装行的容器在长大时不许移动已有的行（deque 不移动）。
class PoseSet {
  public:
    void resize(std::size_t models);
    std::size_t size() const { return rows_.size(); }
    PoseChannel &at(std::size_t model) { return rows_[model]; }
    const PoseChannel &at(std::size_t model) const { return rows_[model]; }
    void adopt(std::vector<PoseChannel> rows, FrameIndex frame);

  private:
    std::deque<PoseChannel> rows_;
    FrameIndex frame_ = -1;
};

}
