#include "session/frame_cache.h"

#include <utility>

namespace mmdm {
namespace gui {

bool the_entry_still_answers(const FrameCacheEntry &entry, const std::string &edit_identity, bool world_stale) {
    if (world_stale || !entry.state.present)
        return false;
    if (entry.edit_identity != edit_identity)
        return false;
    return !entry.evaluation.empty() && entry.evaluation.size() == entry.poses.size();
}

bool the_entry_answers_this_model(const FrameCacheEntry &entry, const FrameCacheModelKey &key) {
    for (const FrameCacheModelKey &mine : entry.model_keys) {
        if (mine.same_as(key))
            return true;
    }
    return false;
}

const FrameCacheEntry *FrameCache::find(FrameIndex frame) const {
    const auto found = entries_.find(frame);
    return found == entries_.end() ? nullptr : &found->second;
}

void FrameCache::remember(FrameCacheEntry entry) { entries_[entry.state.frame] = std::move(entry); }

void FrameCache::clear() {
    for (const auto &one : entries_)
        note_the_models_it_lost(one.second);
    entries_.clear();
}

void FrameCache::note_the_models_it_answered(const FrameCacheEntry &entry,
                                             const std::vector<FrameCacheModelKey> &this_beat) {
    for (const FrameCacheModelKey &key : this_beat) {
        if (the_entry_answers_this_model(entry, key))
            hits_by_model_[key.identity] += 1;
    }
}

void FrameCache::note_the_models_it_lost(const FrameCacheEntry &entry) {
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
