module;

#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.types;

namespace mmdm {
namespace values {

const ModelAsset *asset_of_model(const EditData &edit, const ParsedAssetCache &assets, std::size_t position) {
    const Model *model = edit.model_at(position);
    return model == nullptr ? nullptr : assets.asset_parsed_for(model->record().source_path());
}

std::vector<const ModelAsset *> model_assets_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<const ModelAsset *> rows;
    rows.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++)
        rows.push_back(asset_of_model(edit, assets, position));
    return rows;
}

std::vector<EvaluationModelSource> evaluation_model_sources_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<EvaluationModelSource> models;
    models.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const Model *model = edit.model_at(position);
        EvaluationModelSource row;
        row.asset = asset_of_model(edit, assets, position);
        row.motion = model == nullptr ? nullptr : &model->motion();
        row.model_identity = model == nullptr ? 0 : model->model_identity();
        models.push_back(row);
    }
    return models;
}

std::vector<PhysicsModelSource> physics_model_sources_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<PhysicsModelSource> models;
    models.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const Model *model = edit.model_at(position);
        PhysicsModelSource row;
        row.asset = asset_of_model(edit, assets, position);
        row.motion = model == nullptr ? nullptr : &model->motion();
        models.push_back(row);
    }
    return models;
}

}
}
