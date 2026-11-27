#include "eval/external_parent_plan.h"

#include "core/external_parent.h"
#include "eval/motion_edit.h"

#include <algorithm>

namespace mmdm {
namespace {

constexpr std::size_t kNoModel = static_cast<std::size_t>(-1);

//   The layer one model stands in: one after every model its bones hang on, answered depth first so a table of a hundred
//   models costs one walk. -1 answers "this model is inside the walk that reached it", which is what a ring looks like
//   coming down a hand-edited file: the edge that meets it is the one the caller drops, and the walk still answers.
int layer_of(std::size_t model, const std::vector<std::vector<std::size_t>> &dependencies, std::vector<int> *answer,
             std::vector<char> *inside) {
    if ((*answer)[model] >= 0)
        return (*answer)[model];
    if ((*inside)[model] != 0)
        return -1;
    (*inside)[model] = 1;
    int deepest = 0;
    for (const std::size_t target : dependencies[model]) {
        const int under = layer_of(target, dependencies, answer, inside);
        if (under >= 0 && under + 1 > deepest)
            deepest = under + 1;
    }
    (*inside)[model] = 0;
    (*answer)[model] = deepest;
    return deepest;
}

}

bool ExternalParentPlan::holds(const std::vector<EvaluationModelSource> &models, FrameIndex frame) const {
    if (frame != frame_ || table_.size() != models.size())
        return false;
    for (std::size_t index = 0; index < models.size(); index++) {
        const TableRow &row = table_[index];
        const EvaluationModelSource &model = models[index];
        if (row.asset != model.asset || row.motion != model.motion || row.model_identity != model.model_identity)
            return false;
        if (model.motion != nullptr && row.motion_identity != model.motion->identity())
            return false;
    }
    return true;
}

void ExternalParentPlan::clear() {
    frame_ = 0;
    table_.clear();
    rows_.clear();
    dependencies_.clear();
    layers_.clear();
    hangs_anything_ = false;
}

void ExternalParentPlan::plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame) {
    clear();
    frame_ = frame;
    table_.resize(models.size());
    for (std::size_t index = 0; index < models.size(); index++) {
        TableRow &row = table_[index];
        row.asset = models[index].asset;
        row.motion = models[index].motion;
        row.model_identity = models[index].model_identity;
        row.motion_identity = models[index].motion == nullptr ? Identity() : models[index].motion->identity();
    }
    rows_.assign(models.size(), ModelRow{});
    dependencies_.assign(models.size(), {});
    for (std::size_t index = 0; index < models.size(); index++)
        read_model(models[index], index);
    order_the_layers();
}

std::size_t ExternalParentPlan::model_of_identity(int identity) const {
    for (std::size_t index = 0; index < table_.size(); index++) {
        if (table_[index].model_identity == identity)
            return index;
    }
    return kNoModel;
}

//   What one model's own track says this frame: every node its records name hangs on the bone the record names, one
//   record per node. A record that names no target, a target whose model is not in this table any more, a bone the target
//   skeleton does not name, and a node that is neither a bone nor a name this model's plan could carry all read as "this
//   node hangs on nothing": a binding that cannot be placed is not a place to put a world.
void ExternalParentPlan::read_model(const EvaluationModelSource &source, std::size_t model) {
    if (source.asset == nullptr || source.motion == nullptr)
        return;
    const DeformSkeleton &skeleton = source.asset->skeleton;
    ModelRow &row = rows_[model];
    source.motion->external_parent_tracks().for_each(
        [this, &skeleton, &source, model, &row](const ExternalParentTrackValue &track) {
            const ExternalParentReading at = external_parent_at(track, frame_);
            if (!at.bound)
                return;
            const std::size_t target = model_of_identity(at.target_model);
            if (target == kNoModel || target == model)
                return;
            const ModelAsset *target_asset = table_[target].asset;
            const BoneIndex bone = target_asset == nullptr ? -1 : target_asset->skeleton.find(at.target_bone);
            if (bone < 0)
                return;
            const ControllerPlace place = locate_controller(skeleton, PlannedControllers{}, track.node_name);
            if (place.kind == ControllerKind::Bone) {
                row.bones.push_back(ExternalParentBone{place.bone, target, bone});
            } else {
                row.controllers.push_back(ExternalParentController{track.node_name, target, bone});
            }
            dependencies_[model].push_back(target);
        });
    std::sort(row.bones.begin(), row.bones.end(),
              [](const ExternalParentBone &one, const ExternalParentBone &other) { return one.node < other.node; });
    row.of_bone.assign(skeleton.bones.size(), -1);
    for (std::size_t at = 0; at < row.bones.size(); at++)
        row.of_bone[static_cast<std::size_t>(row.bones[at].node)] = static_cast<int>(at);
}

//   The layers this table's bindings make. An entry whose target does not stand strictly before it is dropped: the write
//   gate refuses a ring, and a file that carries one gets the edge the walk met cut rather than a round reading a layer
//   that is running beside it.
void ExternalParentPlan::order_the_layers() {
    const std::size_t count = table_.size();
    std::vector<int> answer(count, -1);
    std::vector<char> inside(count, 0);
    for (std::size_t index = 0; index < count; index++)
        layer_of(index, dependencies_, &answer, &inside);
    hangs_anything_ = false;
    for (std::size_t index = 0; index < count; index++) {
        ModelRow &row = rows_[index];
        const auto behind = [this, &answer, index](std::size_t target) { return answer[target] < answer[index]; };
        row.bones.erase(std::remove_if(row.bones.begin(), row.bones.end(),
                                       [&behind](const ExternalParentBone &one) { return !behind(one.target_model); }),
                        row.bones.end());
        row.controllers.erase(
            std::remove_if(row.controllers.begin(), row.controllers.end(),
                           [&behind](const ExternalParentController &one) { return !behind(one.target_model); }),
            row.controllers.end());
        std::fill(row.of_bone.begin(), row.of_bone.end(), -1);
        for (std::size_t at = 0; at < row.bones.size(); at++)
            row.of_bone[static_cast<std::size_t>(row.bones[at].node)] = static_cast<int>(at);
        if (!row.bones.empty() || !row.controllers.empty())
            hangs_anything_ = true;
    }
    int deepest = 0;
    for (const int at : answer)
        deepest = std::max(deepest, at);
    layers_.assign(static_cast<std::size_t>(deepest) + 1, {});
    for (std::size_t index = 0; index < count; index++)
        layers_[static_cast<std::size_t>(answer[index])].push_back(index);
}

const ExternalParentPlan::ModelRow &ExternalParentPlan::no_row() {
    static const ModelRow nothing;
    return nothing;
}

const std::vector<int> &ExternalParentPlan::no_cells() {
    static const std::vector<int> nothing;
    return nothing;
}

const std::vector<ExternalParentBone> &ExternalParentPlan::hanging_bones(std::size_t model) const {
    return model < rows_.size() ? rows_[model].bones : no_row().bones;
}

const std::vector<int> &ExternalParentPlan::hanging_of_bone(std::size_t model) const {
    return model < rows_.size() ? rows_[model].of_bone : no_cells();
}

const ExternalParentController *ExternalParentPlan::hanging_controller(std::size_t model,
                                                                       const std::string &node) const {
    if (model >= rows_.size())
        return nullptr;
    for (const ExternalParentController &one : rows_[model].controllers) {
        if (one.node == node)
            return &one;
    }
    return nullptr;
}

void ExternalParentPlan::rounds_of(const ModelBatch &batch, std::vector<ModelBatch> *out) const {
    out->clear();
    if (!hangs_anything_ || layers_.size() <= 1) {
        out->push_back(batch);
        return;
    }
    for (const ModelBatch &layer : layers_) {
        ModelBatch round;
        for (const std::size_t model : batch) {
            if (std::find(layer.begin(), layer.end(), model) != layer.end())
                round.push_back(model);
        }
        if (!round.empty())
            out->push_back(std::move(round));
    }
}

}
