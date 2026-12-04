#pragma once

#include "core/evaluation_model_sources.h"
#include "core/key_types.h"
#include "core/merkle.h"
#include "core/model_asset.h"
#include "eval/ik_chains.h"

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {

//   One bone of this model that hangs on a bone of another model at one frame. Which model that is, is a row of the table
//   the chain was planned for, so it can be the bone's own model.
struct BindingBone {
    BoneIndex node = -1;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   One controller of this model that hangs on a bone at one frame: a controller is not a bone, so the cell it is read by
//   is the name its chain plan gives it.
struct BindingController {
    std::string node;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   This frame's bone-level dependency graph over one table of models. For every bone it says the one bone whose world
//   its own world is built from - its own parent, or the bone a binding hangs it on - and it folds in the appends, the IK
//   chains the skeletons derive and the chains the chain plan generates for their controllers, so one graph answers two
//   questions: in which order this frame is evaluated, and whether one more binding would close a ring. Both the write
//   gate and the evaluation read this one graph; there is no second answer to either question.
class BindingChain {
  public:
    using ModelBatch = std::vector<std::size_t>;

    //   One bone of the whole table in this frame's order: which model, which bone of it.
    struct BonePlace {
        std::size_t model = 0;
        BoneIndex bone = -1;
    };

    //   Whether this chain is the one that table and that frame make: a frame's bindings are read once, so every pass of
    //   that frame reads one answer and no chain a reader holds goes stale under it.
    bool holds(const std::vector<EvaluationModelSource> &models, FrameIndex frame) const;

    //   Read the table and the frame. A caller that already holds each model's planned controllers hands them over (one
    //   row per model, empty for a model whose plan it does not hold); a model whose row is empty is planned here. The
    //   models listed last are the ones the caller will ask the ring question about: that question is about a node that
    //   hangs on nothing yet, so no binding of the frame names the model it stands in.
    void plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
              const std::vector<PlannedControllers> *planned = nullptr,
              const std::vector<std::size_t> *asked_about = nullptr);
    void clear();

    FrameIndex frame() const { return frame_; }
    bool hangs_anything() const { return hangs_anything_; }
    //   Whether one of this frame's bones hangs on a bone of another model: those are the bindings that make the models
    //   one bone order, because a model can stand on a model that has not been walked yet.
    bool hangs_across_models() const { return hangs_across_models_; }
    std::size_t models() const { return table_.size(); }

    //   The bones of one model that hang, in bone order, and one cell per bone saying which of them it is (-1 when that
    //   bone hangs on nothing). The dense cell is what the world write asks on every bone of every frame.
    const std::vector<BindingBone> &hanging_bones(std::size_t model) const;
    const std::vector<int> &hanging_of_bone(std::size_t model) const;
    //   Where one controller of this model hangs, or nullptr when it hangs on nothing.
    const BindingController *hanging_controller(std::size_t model, const std::string &node) const;

    //   The layers this frame evaluates the models in, first to last: a model stands after every model it reads. Inside
    //   one layer the models are listed in this frame's bone order, by the earliest bone each of them carries.
    std::size_t layers() const { return layers_.size(); }
    const ModelBatch &layer(std::size_t at) const;

    //   The bones of one model as this frame writes them, and the whole table's bones in that order.
    const std::vector<BoneIndex> &world_order(std::size_t model) const;
    const std::vector<BonePlace> &order() const { return order_; }
    //   Where one bone stands in that order, and the bone whose world its own world is built from this frame.
    std::size_t position_of(std::size_t model, BoneIndex bone) const;
    BonePlace provider_of(std::size_t model, BoneIndex bone) const;

    //   One pass's batch as the rounds it runs in: every model of the batch in the round of its layer, one round per
    //   layer, in layer order, and inside a round in the same order the layer lists. A table that hangs nothing is one
    //   round holding the batch.
    void rounds_of(const ModelBatch &batch, std::vector<ModelBatch> *out) const;

    //   Whether binding that node of that model to that bone would close a ring this frame: the target already stands on
    //   the node, so the two would read each other.
    bool would_close_a_ring(std::size_t node_model, const std::string &node, std::size_t target_model,
                            BoneIndex target_bone) const;
    //   Every bone of every model that already stands on that node this frame, one row per model: a binding that names
    //   one of them is the binding above.
    void bones_standing_on(std::size_t node_model, const std::string &node,
                           std::vector<std::vector<BoneIndex>> *out) const;

  private:
    //   One row of the table this chain was made for: the two pointers the caller handed over and the action's own
    //   identity, because the action is a value - a write replaces it and the address it stood at can be used again.
    struct TableRow {
        const ModelAsset *asset = nullptr;
        const MotionValue *motion = nullptr;
        int model_identity = 0;
        Identity motion_identity;
    };

    //   One model's chains and the controllers they name: a function of the skeleton alone, so it is kept for the life of
    //   this chain and read again by every frame instead of being planned once per frame.
    struct ChainPlanRow {
        const ModelAsset *asset = nullptr;
        std::shared_ptr<const IkChainPlan> plan;
        PlannedControllers controllers;
    };

    struct ModelRow {
        std::vector<BindingBone> bones;
        std::vector<int> of_bone;
        std::vector<BindingController> controllers;
        //   Every controller this model's graph carries a node for: the ones a binding names and the ones its chains read.
        std::vector<std::string> controller_names;
        //   This model's chains this frame, or nullptr when no binding of the frame touches that model.
        const IkChainPlan *chains = nullptr;
        //   The bone of this model one bone's world is built from, or -1 for a root and for a bone that hangs on another
        //   model's bone: that one's world comes from the model that answered before this one.
        std::vector<BoneIndex> providers;
        std::vector<BoneIndex> world_order;
    };

    void read_model(const EvaluationModelSource &source, std::size_t model);
    void plan_the_chains(const std::vector<PlannedControllers> *planned, const std::vector<std::size_t> *asked_about);
    const IkChainPlan *the_chain_plan_of(const ModelAsset &asset, const PlannedControllers *planned);
    void name_the_controllers();
    void number_the_nodes();
    void build_the_edges();
    void build_the_chain_edges(std::size_t model);
    //   One edge of this frame's graph, written the one way: "from" reads "to". The model pair it crosses, when it
    //   crosses one, is the model edge the rounds are laid out by.
    void an_edge(std::size_t from, std::size_t to, std::size_t from_model, std::size_t to_model);
    void order_the_bones();
    //   How late each model must run: the deepest bone of this frame's order it reads from another model, 0 when it reads
    //   none. A model that reads a bone another model writes stands after it inside its own layer.
    void note_what_each_model_reads();
    void order_the_models();
    std::size_t node_of_bone(std::size_t model, BoneIndex bone) const;
    std::size_t node_of_controller(std::size_t model, std::size_t at) const;
    std::size_t node_of_chain(std::size_t model, std::size_t at) const;
    std::size_t node_named(std::size_t model, const std::string &name) const;
    std::size_t controller_node_named(std::size_t model, const std::string &name) const;
    BonePlace bone_of_node(std::size_t node) const;
    std::size_t model_of_identity(int identity) const;
    static const ModelRow &no_row();
    static const std::vector<int> &no_cells();
    static const std::vector<BoneIndex> &no_bones();

    FrameIndex frame_ = 0;
    std::vector<TableRow> table_;
    std::vector<ModelRow> rows_;
    std::vector<std::size_t> bone_base_;
    std::vector<std::size_t> controller_base_;
    std::vector<std::size_t> chain_base_;
    std::size_t node_count_ = 0;
    //   The graph read backwards: who stands on this node. A ring is one walk of this.
    std::vector<std::vector<int>> standing_on_;
    std::vector<std::vector<std::size_t>> dependencies_;
    std::vector<ModelBatch> layers_;
    std::vector<BonePlace> order_;
    //   One cell per model: the deepest place in that order the model reads from another model.
    std::vector<std::size_t> reads_;
    //   The place in that order of every bone node, indexed by the node's own number.
    std::vector<std::size_t> place_of_bone_;
    //   The chain plans this chain has read, by the asset they were read from. It outlives the frame: a plan is a
    //   function of the skeleton, and a frame that touches the same models (or the same file again) reads it here.
    std::vector<ChainPlanRow> chain_plans_;
    bool hangs_anything_ = false;
    bool hangs_across_models_ = false;
};

}
