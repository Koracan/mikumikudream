#pragma once

#include "core/edit_values.h"
#include "core/evaluation_model_sources.h"
#include "core/key_types.h"
#include "core/merkle.h"
#include "core/model_asset.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

//   One bone of this model that hangs on a bone of another model at one frame.
struct ExternalParentBone {
    BoneIndex node = -1;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   One controller of this model that hangs on a bone of another model at one frame: a controller is not a bone, so the
//   cell it is read by is the name its chain plan gives it.
struct ExternalParentController {
    std::string node;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   One frame of one table as the bindings make it: which node of which model hangs on which bone of which other model,
//   and the layers those edges order the models in. A model stands in a layer after every model its bones hang on, so a
//   layer reads what the layers before it answered and nothing of its own; inside a layer the models are independent.
//   A table that hangs nothing is one layer holding every model.
class ExternalParentPlan {
  public:
    using ModelBatch = std::vector<std::size_t>;

    //   Whether this plan is the one that table and that frame make: a frame's bindings are read once, so every pass of
    //   that frame reads one answer and no plan a reader holds goes stale under it.
    bool holds(const std::vector<EvaluationModelSource> &models, FrameIndex frame) const;

    //   Read the table and the frame. Nothing of the table is kept beyond the identity of its rows; what is kept is this
    //   frame's bindings and the layers they make.
    void plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame);
    void clear();

    FrameIndex frame() const { return frame_; }
    bool hangs_anything() const { return hangs_anything_; }

    //   The layers this frame evaluates in, first to last.
    std::size_t layers() const { return layers_.size(); }
    const ModelBatch &layer(std::size_t at) const { return layers_[at]; }

    //   The bones of one model that hang, in bone order, and one cell per bone saying which of them it is (-1 when that
    //   bone hangs on nothing). The dense cell is what the world write asks on every bone of every frame.
    const std::vector<ExternalParentBone> &hanging_bones(std::size_t model) const;
    const std::vector<int> &hanging_of_bone(std::size_t model) const;
    //   Where one controller of this model hangs, or nullptr when it hangs on nothing.
    const ExternalParentController *hanging_controller(std::size_t model, const std::string &node) const;

    //   One pass's batch as the rounds it runs in: every model of the batch in the round of its layer, one round per
    //   layer, in layer order. A table that hangs nothing is one round holding the batch.
    void rounds_of(const ModelBatch &batch, std::vector<ModelBatch> *out) const;

  private:
    //   One row of the table this plan was made for: the two pointers the caller handed over and the action's own
    //   identity, because the action is a value - a write replaces it and the address it stood at can be used again.
    struct TableRow {
        const ModelAsset *asset = nullptr;
        const MotionValue *motion = nullptr;
        int model_identity = 0;
        Identity motion_identity;
    };

    struct ModelRow {
        std::vector<ExternalParentBone> bones;
        std::vector<int> of_bone;
        std::vector<ExternalParentController> controllers;
    };

    void read_model(const EvaluationModelSource &source, std::size_t model);
    void order_the_layers();
    //   The index of the model one record names, or the last index (no model) when this table carries no such model.
    std::size_t model_of_identity(int identity) const;
    static const ModelRow &no_row();
    static const std::vector<int> &no_cells();

    FrameIndex frame_ = 0;
    std::vector<TableRow> table_;
    std::vector<ModelRow> rows_;
    std::vector<std::vector<std::size_t>> dependencies_;
    std::vector<ModelBatch> layers_;
    bool hangs_anything_ = false;
};

}
