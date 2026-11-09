#include "session/frame_cache.h"

#include "session/derived_bytes.h"

#include <utility>

namespace mmdm {
namespace session {

namespace {

//   整批那半是不是这一拍的：帧、开的那一份会话、起始帧、预览都对得上，模型的位置与号也一份不差，并且合并的
//   编辑版本只多出逐模型那几个各自多出来的和。
bool the_batch_half_is_the_entry_s(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat) {
    if (!entry.state.present || entry.state.frame != beat.frame)
        return false;
    const TimelineFrameIdentity &held = entry.state.identity;
    if (held.start_frame != beat.start_frame || held.preview != beat.preview || held.sequence != beat.sequence)
        return false;
    if (entry.model_keys.size() != beat.models.size())
        return false;
    //   整批那一格就是那份值的身份：合并不再是加法，一个字节不差才算同一拍。
    if (held.edit_version != beat.edit_version)
        return false;
    for (std::size_t at = 0; at < beat.models.size(); at++) {
        if (entry.model_keys[at].identity != beat.models[at].identity)
            return false;
        if (entry.model_keys[at].edit_version != beat.models[at].edit_version)
            return false;
    }
    return true;
}

bool the_entry_carries_a_whole_frame(const FrameCacheEntry &entry) {
    return !entry.evaluation.empty() && entry.evaluation.size() == entry.poses.size() &&
           entry.poses.size() == entry.model_keys.size();
}

}

bool the_entry_answers_this_model(const FrameCacheEntry &entry, const FrameCacheModelKey &key) {
    for (const FrameCacheModelKey &mine : entry.model_keys) {
        if (mine.same_as(key))
            return true;
    }
    return false;
}

bool the_entry_still_answers(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat, bool world_stale) {
    if (world_stale || !the_batch_half_is_the_entry_s(entry, beat) || !the_entry_carries_a_whole_frame(entry))
        return false;
    for (const FrameCacheModelKey &key : beat.models) {
        if (!the_entry_answers_this_model(entry, key))
            return false;
    }
    return true;
}

std::vector<char> the_models_the_entry_lost(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat,
                                            bool world_stale) {
    std::vector<char> lost(beat.models.size(), 1);
    if (world_stale || !the_batch_half_is_the_entry_s(entry, beat) || !the_entry_carries_a_whole_frame(entry))
        return lost;
    for (std::size_t at = 0; at < beat.models.size(); at++)
        lost[at] = the_entry_answers_this_model(entry, beat.models[at]) ? 0 : 1;
    return lost;
}

const FrameCacheEntry *FrameCache::find(FrameIndex frame) const {
    const auto found = entries_.find(frame);
    return found == entries_.end() ? nullptr : &found->second;
}

void FrameCache::remember(FrameCacheEntry entry) { entries_[entry.state.frame] = std::move(entry); }

const FrameCacheEntry *FrameCache::oldest() const { return entries_.empty() ? nullptr : &entries_.begin()->second; }

bool FrameCache::evict_oldest() {
    if (entries_.empty())
        return false;
    entries_.erase(entries_.begin());
    return true;
}

std::size_t FrameCache::resident_bytes() const {
    std::size_t total = 0;
    for (const auto &one : entries_)
        total += derived_bytes_of(one.second);
    return total;
}

void FrameCache::clear() {
    for (const auto &one : entries_)
        note_every_model_it_carries_as_lost(one.second);
    entries_.clear();
}

void FrameCache::forget(FrameIndex frame) {
    const auto held = entries_.find(frame);
    if (held == entries_.end())
        return;
    note_every_model_it_carries_as_lost(held->second);
    entries_.erase(held);
}

void FrameCache::note_the_models_it_answered(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat) {
    for (const FrameCacheModelKey &key : beat.models) {
        if (the_entry_answers_this_model(entry, key))
            hits_by_model_[key.identity] += 1;
    }
}

void FrameCache::note_the_models_it_lost(const FrameCacheEntry &entry, const FrameCacheBeatKey &beat,
                                         bool world_stale) {
    const std::vector<char> lost = the_models_the_entry_lost(entry, beat, world_stale);
    for (std::size_t at = 0; at < beat.models.size() && at < lost.size(); at++) {
        if (lost[at] != 0)
            invalidations_by_model_[beat.models[at].identity] += 1;
    }
}

void FrameCache::note_every_model_it_carries_as_lost(const FrameCacheEntry &entry) {
    for (const FrameCacheModelKey &key : entry.model_keys)
        invalidations_by_model_[key.identity] += 1;
}

long long FrameCache::hits_of(int identity) const {
    const auto found = hits_by_model_.find(identity);
    return found == hits_by_model_.end() ? 0 : found->second;
}

long long FrameCache::invalidations_of(int identity) const {
    const auto found = invalidations_by_model_.find(identity);
    return found == invalidations_by_model_.end() ? 0 : found->second;
}

}
}
