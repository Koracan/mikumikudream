#include "session_next/model_assets.h"

namespace mmdm {
namespace values {

const ModelAsset *asset_of_the_model(const EditData &edit, const ParsedAssetCache &assets, std::size_t position) {
    const ModelValue *model = edit.model_at(position);
    return model == nullptr ? nullptr : assets.the_asset_parsed_for(model->record().source_path());
}

std::vector<const ModelAsset *> model_assets_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<const ModelAsset *> rows;
    rows.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++)
        rows.push_back(asset_of_the_model(edit, assets, position));
    return rows;
}

std::vector<EvaluationModelSource> evaluation_model_sources_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<EvaluationModelSource> models;
    models.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const ModelValue *model = edit.model_at(position);
        EvaluationModelSource row;
        row.asset = asset_of_the_model(edit, assets, position);
        row.motion = model == nullptr ? nullptr : &model->motion();
        row.transform = model == nullptr ? InstanceTransform{} : model->static_half().transform();
        row.model_identity = model == nullptr ? 0 : model->model_identity();
        models.push_back(row);
    }
    return models;
}

std::vector<PhysicsModelSource> physics_model_sources_of(const EditData &edit, const ParsedAssetCache &assets) {
    std::vector<PhysicsModelSource> models;
    models.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const ModelValue *model = edit.model_at(position);
        PhysicsModelSource row;
        row.asset = asset_of_the_model(edit, assets, position);
        row.motion = model == nullptr ? nullptr : &model->motion();
        row.transform = model == nullptr ? InstanceTransform{} : model->static_half().transform();
        models.push_back(row);
    }
    return models;
}

}
}
