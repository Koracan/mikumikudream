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

//   条目里属于一份模型的那一半：这一份模型的号，与算这一帧的时候它自己那份编辑数据是第几版。
//   整批那一格在一份模型动过时也会动，所以它答不出"换掉的是哪一份模型"。
struct FrameCacheModelKey {
    int identity = 0;
    long long edit_version = 0;
    bool same_as(const FrameCacheModelKey &other) const {
        return identity == other.identity && edit_version == other.edit_version;
    }
};

//   缓存里的一帧：这一帧求值出来的那一份（每份模型的骨与形态权重）、发布到场景上的姿态通道，以及它是
//   在哪一个身份下算出来的。蒙出来的顶点不在条目里：消费方从骨矩阵流自己蒙（两个渲染器都这么做）。
//   物理世界也不在这里 —— 姿态在世界下游，姿态喂不了世界。
struct FrameCacheEntry {
    TimelineFrameState state;
    //   算这一帧时的那一份编辑数据，拼法与 TimelineSession::frame_identity 相同。
    std::string edit_identity;
    std::vector<ModelEvaluation> evaluation;
    std::vector<PoseChannel> poses;
    //   逐模型那一半的身份，按场景次序：一共几行由这一帧带着几份模型说。
    std::vector<FrameCacheModelKey> model_keys;
};

//   "这一条还答不答得了"只有这一处答案：身份还是今天这一个、世界结果不陈旧、并且它带着每一份模型的结果。
bool the_entry_still_answers(const FrameCacheEntry &entry, const std::string &edit_identity, bool world_stale);

//   这一份模型这一拍的键还是条目里那一个：命中与否的逐模型答案只有这一处。
bool the_entry_answers_this_model(const FrameCacheEntry &entry, const FrameCacheModelKey &key);

//   会话算过的帧，按帧号索引。没有一条被挤出去：一条就是它点名的那个帧的答案。
//   它自己记着两条账，逐模型各一格：命中（这个模型这一拍的键还是条目里那一个）与失效（这个模型在条目里
//   的那一份答不出来了）。
class FrameCache {
  public:
    const FrameCacheEntry *find(FrameIndex frame) const;
    void remember(FrameCacheEntry entry);
    void clear();
    std::size_t size() const { return entries_.size(); }
    bool empty() const { return entries_.empty(); }

    //   条目作答了：这一拍里每份模型自己的键还是条目里那一个的，各算一次命中。
    void note_the_models_it_answered(const FrameCacheEntry &entry, const std::vector<FrameCacheModelKey> &this_beat);
    //   条目里那几份模型的结果答不出来了：一份各算一次失效（丢掉一整条与"还站着但已经不答"是同一件事）。
    void note_the_models_it_lost(const FrameCacheEntry &entry);
    long long hits_of(int identity) const;
    long long invalidations_of(int identity) const;

  private:
    std::map<FrameIndex, FrameCacheEntry> entries_;
    std::map<int, long long> hits_by_model_;
    std::map<int, long long> invalidations_by_model_;
};

}
}
