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

const FrameCacheEntry *FrameCache::find(FrameIndex frame) const {
    const auto found = entries_.find(frame);
    return found == entries_.end() ? nullptr : &found->second;
}

void FrameCache::remember(FrameCacheEntry entry) { entries_[entry.state.frame] = std::move(entry); }

}
}
