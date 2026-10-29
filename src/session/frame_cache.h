#pragma once

#include "core/scene.h"
#include "eval/skeleton_evaluator.h"
#include "session/frame_cells.h"

#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   缓存里的一帧：这一帧求值出来的那一份（每份模型的骨与形态权重）、发布到场景上的姿态通道，以及它是
//   在哪一个身份下算出来的。蒙出来的顶点不在条目里：消费方从骨矩阵流自己蒙（两个渲染器都这么做）。
//   物理世界也不在这里 —— 姿态在世界下游，姿态喂不了世界。
struct FrameCacheEntry {
    TimelineFrameState state;
    //   算这一帧时的那一份编辑数据，拼法与 TimelineSession::frame_identity 相同。
    std::string edit_identity;
    std::vector<ModelEvaluation> evaluation;
    std::vector<PoseChannel> poses;
};

//   "这一条还答不答得了"只有这一处答案：身份还是今天这一个、世界结果不陈旧、并且它带着每一份模型的结果。
bool the_entry_still_answers(const FrameCacheEntry &entry, const std::string &edit_identity, bool world_stale);

//   会话算过的帧，按帧号索引。没有一条被挤出去：一条就是它点名的那个帧的答案。
class FrameCache {
  public:
    const FrameCacheEntry *find(FrameIndex frame) const;
    void remember(FrameCacheEntry entry);
    void clear() { entries_.clear(); }
    std::size_t size() const { return entries_.size(); }
    bool empty() const { return entries_.empty(); }

  private:
    std::map<FrameIndex, FrameCacheEntry> entries_;
};

}
}
