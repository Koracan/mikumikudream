#include "session/timeline.h"

#include "core/env.h"
#include "session/frame_cache.h"
#include "session/phase_ledger.h"
#include "session/timeline_internal.h"

#include <cstring>

namespace mmdm {
namespace gui {
namespace {

constexpr const char *kCacheCountsFromTheBatchEnv = "MMDM_CACHE_COUNTS_FROM_THE_BATCH";
constexpr const char *kCacheForgetsTheWholeEntryEnv = "MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY";

bool the_cache_counts_come_from_the_batch() {
    const char *text = mmdm::environment(kCacheCountsFromTheBatchEnv);
    return text != nullptr && std::strcmp(text, "1") == 0;
}

void note_the_injected_counts(std::vector<std::string> *log) {
    if (log == nullptr)
        return;
    log->push_back(std::string("[WARN] timeline: $") + kCacheCountsFromTheBatchEnv +
                   "=1 is injected: the two cache accounts answer with ONE row for the whole batch instead of one"
                   " per model, so they cannot say which model the cache answered or dropped. This is a TEST"
                   " INJECTION (counter-proof: one number for the whole batch must not pass as one per model),"
                   " not a normal path.");
}

}

//   反证各自的坏法只有这一处：它们把"命中"要过的那几关里的一关拿掉，别的字节不动。
bool TimelineSession::the_cache_is_injected(const char *mode) const { return request_.cache_corrupt == mode; }

//   The counter-proof of "one model's edit does not forget another model's answer": a refresh that reaches no
//   physics drops the whole entry anyway, which is what every edit did before the per-model keys decided it.
bool TimelineSession::the_frame_cache_forgets_the_whole_entry() {
    const char *text = mmdm::environment(kCacheForgetsTheWholeEntryEnv);
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return false;
    if (!the_whole_entry_switch_is_named_) {
        the_whole_entry_switch_is_named_ = true;
        const std::string line =
            std::string("[WARN] timeline: $") + kCacheForgetsTheWholeEntryEnv +
            "=1 is injected: an edit that reaches no physics takes the WHOLE entry of a frame away again, so one"
            " model's edit also forgets the other models' answers. This is a TEST INJECTION (counter-proof: the"
            " per-model invalidation above has to go red on it), not a normal path.";
        log_.push_back(line);
        meta_.log.push_back(line);
    }
    return true;
}

FrameCacheBeatKey TimelineSession::the_frame_cache_beat_key(FrameIndex frame) const {
    FrameCacheBeatKey beat;
    beat.frame = frame;
    beat.start_frame = request_.start_frame;
    beat.preview = world_start_point_text(world_policy_.start());
    beat.sequence = session_sequence_;
    beat.edit_version = edit_version();
    beat.models = the_model_keys_of_this_beat();
    return beat;
}

bool TimelineSession::the_frame_is_cached(FrameIndex frame) const {
    const FrameCacheEntry *entry = cache_.find(static_cast<FrameIndex>(cache_lookup_key(frame)));
    if (entry == nullptr)
        return false;
    if (evaluator_ == nullptr || entry->evaluation.size() != scene_.models.size())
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

bool TimelineSession::hold_the_cached_frame(const FrameCacheEntry &entry) {
    if (evaluator_ == nullptr)
        return false;
    return evaluator_->hold_the_frame(scene_, entry.evaluation, entry.poses, entry.state.frame);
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
    entry.poses.reserve(scene_.models.size());
    for (const ModelInstance &model : scene_.models)
        entry.poses.push_back(model.pose);
    entry.model_keys = the_model_keys_of_this_beat();
    cache_.remember(std::move(entry));
}

std::vector<FrameCacheModelKey> TimelineSession::the_model_keys_of_this_beat() const {
    std::vector<FrameCacheModelKey> keys;
    keys.reserve(scene_.models.size());
    for (std::size_t at = 0; at < scene_.models.size(); at++) {
        FrameCacheModelKey key;
        key.identity = scene_.models[at].identity;
        key.edit_version = at < model_edit_versions_.size() ? model_edit_versions_[at] : 0;
        keys.push_back(key);
    }
    return keys;
}

void TimelineSession::count_the_models_the_cache_invalidated(FrameIndex frame, const FrameCacheBeatKey &beat) {
    const FrameCacheEntry *entry = cache_.find(static_cast<FrameIndex>(cache_lookup_key(frame)));
    if (entry == nullptr)
        return;
    //   这一条还在，只是不再整条作答：键还是条目里那一个的模型仍然命中，其余的各算一次失效。
    cache_.note_the_models_it_answered(*entry, beat);
    cache_.note_the_models_it_lost(*entry, beat, world_results_stale_);
}

std::vector<long long> TimelineSession::cache_hits_by_model(std::vector<std::string> *log) const {
    std::vector<long long> rows;
    if (the_cache_counts_come_from_the_batch()) {
        note_the_injected_counts(log);
        rows.push_back(cache_hits_);
        return rows;
    }
    for (const ModelInstance &model : scene_.models)
        rows.push_back(cache_.hits_of(model.identity));
    return rows;
}

std::vector<long long> TimelineSession::cache_invalidations_by_model(std::vector<std::string> *log) const {
    std::vector<long long> rows;
    if (the_cache_counts_come_from_the_batch()) {
        note_the_injected_counts(log);
        long long dropped = 0;
        for (const ModelInstance &model : scene_.models)
            dropped += cache_.invalidations_of(model.identity);
        rows.push_back(dropped);
        return rows;
    }
    for (const ModelInstance &model : scene_.models)
        rows.push_back(cache_.invalidations_of(model.identity));
    return rows;
}

}
}
