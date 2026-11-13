#pragma once

#include "core/edit_data.h"
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include "session_next/asset_cache.h"

#include <cstddef>
#include <vector>

namespace mmdm {
namespace values {

//   The asset a position's model stands for: the record's source path is the one naming of "which file this model
//   came from", and the cache is the one place that path is turned into the parsed asset. Null when the path names
//   no asset this session parsed (a model the loading road put in without a file).
const ModelAsset *asset_of_the_model(const EditData &edit, const ParsedAssetCache &assets, std::size_t position);

//   The assets of every position, in model order: what the operator layer reads a skeleton or a morph list from.
std::vector<const ModelAsset *> model_assets_of(const EditData &edit, const ParsedAssetCache &assets);

//   The two tables a physics or an evaluation call reads. Both come out of the same three things -- the edit data,
//   the assets and the position -- so a call that names a model reads the same asset every door hands over.
std::vector<EvaluationModelSource> evaluation_model_sources_of(const EditData &edit, const ParsedAssetCache &assets);
std::vector<PhysicsModelSource> physics_model_sources_of(const EditData &edit, const ParsedAssetCache &assets);

}
}
