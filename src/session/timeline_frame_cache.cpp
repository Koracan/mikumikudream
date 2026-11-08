#include "session/timeline.h"

#include "core/env.h"
#include "session/frame_cache.h"
#include "session/phase_ledger.h"
#include "session/timeline_internal.h"

#include <cstring>

namespace mmdm {
namespace session {
namespace {}

FrameCacheBeatKey TimelineSession::the_frame_cache_beat_key(FrameIndex frame) const {
    FrameCacheBeatKey beat;
    beat.frame = frame;
    beat.start_frame = request_.start_frame;
    beat.preview = world_start_point_text(world_policy_.start());
    beat.sequence = session_sequence_;
    beat.edit_version = edit_.identity();
    beat.models = the_model_keys_of_this_beat();
    return beat;
}

bool TimelineSession::the_frame_is_cached(FrameIndex frame) const {
    const FrameCacheEntry *entry = derived_.frames.find(static_cast<FrameIndex>(frame));
    if (entry == nullptr)
        return false;
    if (evaluator_ == nullptr || entry->evaluation.size() != edit_.models())
        return false;
    return the_entry_still_answers(*entry, the_frame_cache_beat_key(frame), world_results_stale_);
}

TimelineSession::FrameStanding TimelineSession::standing_of(FrameIndex frame) const {
    if (world_frame_ == static_cast<int>(frame) && !world_results_stale_)
        return FrameStanding::TheWorldProducedIt;
    if (the_frame_is_cached(frame))
        return FrameStanding::TheCacheAnswersIt;
    return FrameStanding::NotRunYet;
}

std::string TimelineSession::the_world_and_the_cursor_text() const {
    const FrameStanding standing = standing_of(static_cast<FrameIndex>(display_frame_));
    return "the cursor stands at frame " + std::to_string(display_frame_) + " and the world stands at frame " +
           std::to_string(world_frame_) +
           (standing == FrameStanding::TheWorldProducedIt ? " (this frame's readings are the ones the world produced)"
            : standing == FrameStanding::TheCacheAnswersIt
                ? " (this frame is already computed: the frame cache answers it, and the world stays where it stands)"
                : " (the world is NOT on this frame)");
}

bool TimelineSession::hold_the_cached_frame(const FrameCacheEntry &entry) {
    if (evaluator_ == nullptr)
        return false;
    if (!evaluator_->hold_the_frame(evaluation_model_sources_of(edit_, assets_), poses_, entry.evaluation, entry.poses,
                                    entry.state.frame))
        return false;
    the_channel_is_behind_the_picture_ = false;
    return true;
}

void TimelineSession::remember_the_frame_in_the_cache(FrameIndex frame, const TimelineFrameIdentity &identity,
                                                      const std::string &pose_sha256, bool physics_advanced) {
    FrameCacheEntry entry;
    entry.state.present = true;
    entry.state.frame = frame;
    entry.state.identity = identity;
    entry.state.pose_sha256 = pose_sha256;
    entry.state.physics_advanced = physics_advanced;
    entry.evaluation = evaluator_->results();
    //   条目存的是那一帧的骨（连同形态权重），不是蒙完的顶点：读的人从骨矩阵流自己蒙。那一半由骨与
    //   资产的静置网格唯一决定，于是它与驻留那一条路算出来的是同一份字节（test_297 的逐位比对就是它）。
    for (ModelEvaluation &one : entry.evaluation) {
        one.skinned_positions.clear();
        one.skinned_normals.clear();
    }
    entry.poses.reserve(poses_.size());
    for (std::size_t at = 0; at < poses_.size(); at++)
        entry.poses.push_back(poses_.at(at));
    entry.model_keys = the_model_keys_of_this_beat();
    derived_.frames.remember(std::move(entry));
}

std::vector<FrameCacheModelKey> TimelineSession::the_model_keys_of_this_beat() const {
    std::vector<FrameCacheModelKey> keys;
    keys.reserve(edit_.models());
    for (std::size_t at = 0; at < edit_.models(); at++) {
        const ModelValue *model = edit_.model_at(at);
        FrameCacheModelKey key;
        key.identity = model == nullptr ? 0 : model->model_identity();
        key.edit_version = model == nullptr ? Identity{} : model->identity();
        keys.push_back(key);
    }
    return keys;
}

void TimelineSession::count_the_models_the_cache_invalidated(FrameIndex frame, const FrameCacheBeatKey &beat) {
    const FrameCacheEntry *entry = derived_.frames.find(static_cast<FrameIndex>(frame));
    if (entry == nullptr)
        return;
    //   这一条还在，只是不再整条作答：键还是条目里那一个的模型仍然命中，其余的各算一次失效。
    derived_.frames.note_the_models_it_answered(*entry, beat);
    derived_.frames.note_the_models_it_lost(*entry, beat, world_results_stale_);
}

std::vector<long long> TimelineSession::cache_hits_by_model(std::vector<std::string> *log) const {
    (void)log;
    std::vector<long long> rows;
    for (std::size_t at = 0; at < edit_.models(); at++) {
        const ModelValue *model = edit_.model_at(at);
        rows.push_back(derived_.frames.hits_of(model == nullptr ? 0 : model->model_identity()));
    }
    return rows;
}

std::vector<long long> TimelineSession::cache_invalidations_by_model(std::vector<std::string> *log) const {
    (void)log;
    std::vector<long long> rows;
    for (std::size_t at = 0; at < edit_.models(); at++) {
        const ModelValue *model = edit_.model_at(at);
        rows.push_back(derived_.frames.invalidations_of(model == nullptr ? 0 : model->model_identity()));
    }
    return rows;
}

}
}
