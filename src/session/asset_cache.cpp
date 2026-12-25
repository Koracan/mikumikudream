module;

#include "core/env.h"
#include <expected>
#include <utility>
#include <cstddef>
#include <string>
#include <memory>

module mmdm.session;

import mmdm.model;
import mmdm.pmx;

namespace mmdm {
namespace values {

std::string ParsedAssetCache::key_of(std::size_t asset_id) const {
    for (const Slot &slot : slots_) {
        if (slot.asset->id == asset_id)
            return slot.key_text;
    }
    return std::string();
}

const ModelAsset *ParsedAssetCache::asset_parsed_for(const std::string &path) const {
    for (const Slot &slot : slots_) {
        if (slot.key.path == path)
            return slot.asset.get();
    }
    return nullptr;
}

std::expected<std::shared_ptr<const ModelAsset>, std::string> ParsedAssetCache::asset_for(const AssetKey &key,
                                                                                          LoadStats *stats) {
    for (const Slot &slot : slots_) {
        if (!slot.key.same_as(key))
            continue;
        hits_++;
        return slot.asset;
    }
    auto parsed = std::make_shared<ModelAsset>();
    std::string problem;
    if (!load_model_asset(key, *parsed, problem, stats)) {
        return std::unexpected(std::move(problem));
    }
    parsed->id = ++id_cursor_;
    parses_++;
    Slot slot;
    slot.key = key;
    slot.key_text = key.text();
    slot.asset = parsed;
    slots_.push_back(std::move(slot));
    return std::shared_ptr<const ModelAsset>(parsed);
}

} // namespace values
}
