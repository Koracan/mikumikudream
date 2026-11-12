#include "operators_next/model_files.h"

#include "io/pmx_reader.h"
#include "operators_next/derived_store.h"

namespace mmdm {
namespace operators {

ModelFileRead the_model_a_file_holds(const ModelFileCells &cells) {
    ModelFileRead read;
    AssetKey key;
    std::string asset_error;
    if (asset_key_of(cells.path, &key, &asset_error))
        read.asset = the_derived_store().assets.asset_for(key, &asset_error, nullptr);
    if (read.asset == nullptr) {
        read.problem = asset_error;
        return read;
    }
    read.model = ModelValue(0, StaticValue(cells.transform), cells.motion, cells.graph,
                            ModelRecord(read.asset->key.path, cells.reference, cells.motion_source, cells.unknown));
    return read;
}

}
}
