module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include "io/pmx_reader.h"
#include "core/viewport_site.h"
#include <cstddef>
#include <string>
#include <vector>
#include <memory>

module mmdm.operator_gizmo;

import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.types;

namespace mmdm {
namespace operators {

ModelFileRead model_a_file_holds(const ModelFileCells &cells) {
    ModelFileRead read;
    AssetKey key;
    std::string asset_error;
    if (asset_key_of(cells.path, &key, &asset_error))
        read.asset = derived_store().assets.asset_for(key, &asset_error, nullptr);
    if (read.asset == nullptr) {
        read.problem = asset_error;
        return read;
    }
    read.model = Model(0, cells.motion, ModelRecord(read.asset->key.path, cells.reference));
    return read;
}

}
}
