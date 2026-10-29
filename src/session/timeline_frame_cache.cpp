#include "session/timeline.h"

#include "session/frame_cache.h"
#include "session/phase_ledger.h"

namespace mmdm {
namespace gui {

//   反证各自的坏法只有这一处：它们把"命中"要过的那几关里的一关拿掉，别的字节不动。
bool TimelineSession::the_cache_is_injected(const char *mode) const { return request_.cache_corrupt == mode; }

bool TimelineSession::the_frame_is_cached(FrameIndex frame) const {
    const FrameCacheEntry *entry = cache_.find(static_cast<FrameIndex>(cache_lookup_key(frame)));
    if (entry == nullptr)
        return false;
    if (!the_entry_still_answers(*entry, frame_identity(frame), world_results_stale_))
        return false;
    return evaluator_ != nullptr && entry->evaluation.size() == scene_.models.size();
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
    entry.edit_identity = frame_identity(frame);
    {
        PhaseTimer timer(Phase::EvaluationReplay);
        //   蒙皮是这一帧结果的一半：缓存存的是那一帧的画面，不是"骨摆好了，等谁来蒙"。
        for (std::size_t i = 0; i < scene_.models.size(); i++)
            evaluator_->skin(scene_, i);
    }
    entry.evaluation = evaluator_->results();
    entry.poses.reserve(scene_.models.size());
    for (const ModelInstance &model : scene_.models)
        entry.poses.push_back(model.pose);
    cache_.remember(std::move(entry));
}

}
}
