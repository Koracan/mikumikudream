#pragma once

#include "core/model_asset.h"

#include <string>

namespace mmdm {

struct LoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;
    double convert_ms = 0.0;
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

//   The identity of a file as it stands on disk right now: the path, how many bytes it holds, and when it was
//   written. A cache keyed on this answers "the same file" without reading a digest of the content.
bool asset_key_of(const std::string &path, AssetKey *key, std::string *error);

//   Parse one file into the immutable half. The key is the caller's: the caller already had to recognise the
//   file before it could decide to parse it, so the key is computed once, at that door.
bool load_model_asset(const AssetKey &key, ModelAsset &out, std::string &error, LoadStats *stats = nullptr);

//   Parse one file and hand back an instance that owns its own copy of that half (the readers that hold one
//   model and no session go through here; a session hands its instances the shared half instead).
//   The one read door of a model file: the asset it holds, already keyed by the file it came from.
bool load_model_file(const std::string &path, ModelAsset &out, std::string &error, LoadStats *stats = nullptr);

//   How many model files this process has parsed through the door above (a file parsed twice is two). It is
//   the count of the parse itself, so a cache that answers without parsing does not move it.
long long model_parses();

}
