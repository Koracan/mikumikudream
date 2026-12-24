module;

#include "core/env.h"
#include <cstring>
#include <utility>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include <memory>
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include <optional>
#include <unordered_map>
#include <tuple>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;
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

std::shared_ptr<const ModelAsset> ParsedAssetCache::asset_for(const AssetKey &key, std::string *error,
                                                              LoadStats *stats) {
    if (error != nullptr)
        error->clear();
    for (const Slot &slot : slots_) {
        if (!slot.key.same_as(key))
            continue;
        hits_++;
        return slot.asset;
    }
    auto parsed = std::make_shared<ModelAsset>();
    std::string problem;
    if (!load_model_asset(key, *parsed, problem, stats)) {
        if (error != nullptr)
            *error = problem;
        return nullptr;
    }
    parsed->id = ++id_cursor_;
    parses_++;
    Slot slot;
    slot.key = key;
    slot.key_text = key.text();
    slot.asset = parsed;
    slots_.push_back(std::move(slot));
    return parsed;
}

} // namespace values
}
