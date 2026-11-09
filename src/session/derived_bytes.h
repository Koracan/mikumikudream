#pragma once

#include "session/frame_cache.h"
#include "session/frame_cells.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   账的尺子：容器算元素数乘元素大小，字符串算自己的字节数；共享所有权的那一块只在持有它的那一处算一次。
//   头对象自己的 sizeof 不在账上 —— 账记的是内容，不是结构。
inline std::size_t derived_bytes_of(const std::string &text) { return text.size(); }

template <class T> std::size_t derived_bytes_of(const std::vector<T> &items) { return items.size() * sizeof(T); }

inline std::size_t derived_bytes_of(const TimelineFrameIdentity &identity) { return identity.preview.size(); }

inline std::size_t derived_bytes_of(const TimelineFrameState &state) {
    return derived_bytes_of(state.identity) + state.pose_sha256.size();
}

inline std::size_t derived_bytes_of(const PoseChannel &channel) { return derived_bytes_of(channel.bones); }

inline std::size_t derived_bytes_of(const ModelEvaluation &evaluation) {
    return derived_bytes_of(evaluation.bones) + derived_bytes_of(evaluation.morph_weights) +
           derived_bytes_of(evaluation.skinned_positions) + derived_bytes_of(evaluation.skinned_normals);
}

inline std::size_t derived_bytes_of(const FrameCacheEntry &entry) {
    std::size_t total = derived_bytes_of(entry.state);
    total += entry.evaluation.size() * sizeof(ModelEvaluation);
    for (const ModelEvaluation &one : entry.evaluation)
        total += derived_bytes_of(one);
    total += entry.poses.size() * sizeof(PoseChannel);
    for (const PoseChannel &one : entry.poses)
        total += derived_bytes_of(one);
    total += derived_bytes_of(entry.model_keys);
    return total;
}

}
}
