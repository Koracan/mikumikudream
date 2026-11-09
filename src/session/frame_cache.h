#pragma once

#include "core/merkle.h"

#include "core/model_asset.h"
#include "eval/skeleton_evaluator.h"
#include "session/frame_cells.h"

#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   条目里属于一份模型的那一半：这一份模型的号，与算这一帧的时候它自己那份编辑数据是第几版。
//   整批那一格在一份模型动过时也会动，所以它答不出"换掉的是哪一份模型"。
struct FrameCacheModelKey {
    int identity = 0;
    Identity edit_version;
    bool same_as(const FrameCacheModelKey &other) const {
        return identity == other.identity && edit_version == other.edit_version;
    }
};

//   这一拍问缓存的那一帧：整条条目共有的那几格，加上逐模型各一格的键（按场景次序）。
//   整批那半由 edit_version 与逐模型那几个的对账回答：唯一那个写点同时挪合并的那个数与模型自己的数，所以
//   "合并的版本比条目多出来的部分等于逐模型各自多出来的和"恰好说的是"这中间没有一次编辑点了整批的名字"。
struct FrameCacheBeatKey {
    FrameIndex frame = 0;
    int start_frame = 0;
    //   The view's frame key: what this frame evaluates to reads only those cells of the view (and not the cursor).
    Identity view;
    long long sequence = 0;
    Identity edit_version;
    std::vector<FrameCacheModelKey> models;
};

//   缓存里的一帧：这一帧求值出来的那一份（每份模型的骨与形态权重）、发布到场景上的姿态通道，以及它是
//   在哪一个身份下算出来的。蒙出来的顶点不在条目里：消费方从骨矩阵流自己蒙（两个渲染器都这么做）。
//   物理世界也不在这里 —— 姿态在世界下游，姿态喂不了世界。
struct FrameCacheEntry {
    TimelineFrameState state;
    std::vector<ModelEvaluation> evaluation;
    std::vector<PoseChannel> poses;
    //   逐模型那一半的身份，按场景次序：一共几行由这一帧带着几份模型说。
    std::vector<FrameCacheModelKey> model_keys;
};

//   "整条条目还答不答得了这一帧"只有这一处答案：整批那半是这一拍的、世界结果不陈旧、并且这一拍的每一份
//   模型自己那一半也还是条目里那一个。
bool the_entry_still_answers(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat, bool world_stale);

//   这一份模型这一拍的键还是条目里那一个。
bool the_entry_answers_this_model(const FrameCacheEntry &entry, const FrameCacheModelKey &key);

//   这一拍这一条答不出来的那几份模型：一份模型一格，1 = 这个模型的答案不在条目里。整批那半不是这一拍的时候
//   每一份都答不出来（问的已经是另一份会话、另一条时间轴或另一个世界的答案了）。
std::vector<char> the_models_the_entry_lost(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat,
                                            bool world_stale);

//   会话算过的帧，按帧号索引。一条就是它点名的那个帧的答案；预算不够时从帧序最旧的那一条开始丢，
//   丢掉的不是"答案错了"，只是这一条不在了。
//   它自己记着两条账，逐模型各一格：命中（这个模型这一拍的键还是条目里那一个）与失效（这个模型在条目里
//   的那一份答不出来了）。
class FrameCache {
  public:
    const FrameCacheEntry *find(FrameIndex frame) const;
    void remember(FrameCacheEntry entry);
    //   一条答案自己那一半被判掉：只丢这一条，别的条目与它们记着的字节一格不动。
    void forget(FrameIndex frame);
    void clear();
    std::size_t size() const { return entries_.size(); }
    bool empty() const { return entries_.empty(); }
    //   帧序最旧的那一条：预算下第一个走的是它。
    const FrameCacheEntry *oldest() const;
    //   丢掉最旧的那一条：这不是失效（答案没有错，只是不在了），所以逐模型的失效账一格不动。
    bool evict_oldest();
    //   条目们此刻占的字节：账的尺子只有一处，见 session/derived_bytes.h。
    std::size_t resident_bytes() const;

    //   这一拍问到了这一条：键还是条目里那一个的模型各算一次命中（整条答得了时就是每一份）。
    void note_the_models_it_answered(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat);
    //   这一条答不出来的那几份模型各算一次失效；整条被丢掉时它带着的每一份都算。
    void note_the_models_it_lost(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat, bool world_stale);
    long long hits_of(int identity) const;
    long long invalidations_of(int identity) const;

  private:
    void note_every_model_it_carries_as_lost(const FrameCacheEntry &entry);

    std::map<FrameIndex, FrameCacheEntry> entries_;
    std::map<int, long long> hits_by_model_;
    std::map<int, long long> invalidations_by_model_;
};

}
}
