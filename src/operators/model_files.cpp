module;

#include <string>
#include <memory>
#include <expected>
#include <utility>

module mmdm.operator_gizmo;

import mmdm.model;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.pmx;

namespace mmdm {
namespace operators {

ModelFileRead model_a_file_holds(const ModelFileCells &cells) {
    ModelFileRead read;
    auto key = asset_key_of(cells.path);
    if (!key) {
        read.problem = std::move(key.error());
        return read;
    }
    auto asset = derived_store().assets.asset_for(*key, nullptr);
    if (!asset) {
        read.problem = std::move(asset.error());
        return read;
    }
    read.asset = std::move(*asset);
    read.model = Model(0, cells.motion, ModelRecord(read.asset->key.path, cells.reference));
    return read;
}

}
}
