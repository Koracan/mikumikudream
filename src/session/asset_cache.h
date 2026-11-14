#pragma once

#include "session/edit_data.h"
#include "core/pose_set.h"
#include "io/pmx_reader.h"

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace values {

//   One session's parsed assets. The key is the identity of the file on disk (path, bytes, when it was
//   written): a second instance of a file this session already parsed takes the same object back, so nothing
//   is read twice, nothing is parsed twice, and the bytes exist once however many instances stand for them.
class ParsedAssetCache {
  public:
    //   The one door every load path of this session shares. nullptr plus an error when the file cannot be parsed.
    std::shared_ptr<const ModelAsset> asset_for(const AssetKey &key, std::string *error, LoadStats *stats);
    //   The read door: the asset this session already parsed for that path, or null. It parses nothing.
    const ModelAsset *the_asset_parsed_for(const std::string &path) const;
    long long parses() const { return parses_; }
    long long hits() const { return hits_; }
    std::size_t asset_count() const { return slots_.size(); }
    //   The key each asset was recognised by, by the number the cache handed that asset: what was compared,
    //   not what the file happens to be now.
    std::string key_of(std::size_t asset_id) const;

  private:
    struct Slot {
        AssetKey key;
        std::string key_text;
        std::shared_ptr<const ModelAsset> asset;
    };
    std::vector<Slot> slots_;
    std::size_t id_cursor_ = 0;
    long long parses_ = 0;
    long long hits_ = 0;
};

} // namespace values
}
