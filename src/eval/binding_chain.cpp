module;

#include "core/bone_hierarchy.h"
#include "core/sorted_lookup.h"
#include <algorithm>
#include <numeric>
#include <utility>
#include <cstddef>
#include "core/evaluation_model_sources.h"
#include <memory>
#include <string>
#include <vector>
#include <iterator>
#include <string_view>

module mmdm.eval;

import mmdm.types;
import mmdm.merkle;
import mmdm.edit;
import mmdm.motion;

namespace mmdm {
namespace {

constexpr std::size_t kNoModel = static_cast<std::size_t>(-1);
constexpr std::size_t kNoNode = static_cast<std::size_t>(-1);

//   The layer one model stands in: one after every model it reads this frame, answered depth first so a table of a
//   hundred models costs one walk. -1 answers "this model is inside the walk that reached it", which is what a ring
//   written by an older file looks like: the edge that meets it is the one the caller drops, and the walk still answers.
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

std::size_t the_constraint_count(const IkChainPlan &plan) {
    return plan.derived.size() + plan.generated.constraints.size();
}

//   One chain of a plan in the order this graph numbers the chains of that model: the ones the skeleton derives first,
//   then the ones the plan generates for a controller.
const IkConstraint *the_constraint_at(const IkChainPlan &plan, std::size_t at) {
    if (at < plan.derived.size())
        return &plan.derived[at];
    const std::size_t rest = at - plan.derived.size();
    if (rest < plan.generated.constraints.size())
        return &plan.generated.constraints[rest];
    return nullptr;
}

//   The bones one chain turns: the subtree the plan covers, or - when the plan carries no such row - the links and the
//   end bone the constraint names.
void the_bones_a_chain_turns(const IkChainPlan &plan, const IkConstraint &constraint, std::vector<BoneIndex> *out) {
    out->clear();
    if (const std::vector<BoneIndex> *covered = ik_covered_bones(plan, constraint.name); covered != nullptr) {
        *out = *covered;
        return;
    }
    for (const IkConstraintLink &link : constraint.links)
        out->push_back(link.bone);
    if (constraint.end_bone >= 0 && std::find(out->begin(), out->end(), constraint.end_bone) == out->end())
        out->push_back(constraint.end_bone);
}

}

bool BindingChain::holds(const std::vector<EvaluationModelSource> &models, FrameIndex frame) const {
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

void BindingChain::clear() {
    frame_ = 0;
    table_.clear();
    rows_.clear();
    bone_base_.clear();
    controller_base_.clear();
    chain_base_.clear();
    node_count_ = 0;
    standing_on_.clear();
    dependencies_.clear();
    layers_.clear();
    order_.clear();
    place_of_bone_.clear();
    hangs_anything_ = false;
    hangs_across_models_ = false;
}

void BindingChain::plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                        const std::vector<PlannedControllers> *planned, const std::vector<std::size_t> *asked_about) {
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
    for (std::size_t index = 0; index < models.size(); index++)
        read_model(models[index], index);
    plan_the_chains(planned, asked_about);
    name_the_controllers();
    number_the_nodes();
    build_the_edges();
    order_the_bones();
    note_what_each_model_reads();
    order_the_models();
    hangs_anything_ = false;
    for (const ModelRow &row : rows_) {
        if (!row.bones.empty() || !row.controllers.empty())
            hangs_anything_ = true;
    }
    hangs_across_models_ = false;
    for (std::size_t model = 0; model < rows_.size(); model++) {
        for (const BindingBone &hanging : rows_[model].bones) {
            if (hanging.target_model != model)
                hangs_across_models_ = true;
        }
    }
}

std::size_t BindingChain::model_of_identity(int identity) const {
    for (std::size_t index = 0; index < table_.size(); index++) {
        if (table_[index].model_identity == identity)
            return index;
    }
    return kNoModel;
}

//   What one model's own track says this frame: every node its records name hangs on the bone the record names, one
//   record per node, and the target may be a bone of this same model. A record that names no target, a target whose model
//   is not in this table any more, a bone the target skeleton does not name, and a node that is neither a bone nor a name
//   this model's plan could carry all read as "this node hangs on nothing": a binding that cannot be placed is not a
//   place to put a world.
void BindingChain::read_model(const EvaluationModelSource &source, std::size_t model) {
    if (source.asset == nullptr || source.motion == nullptr)
        return;
    const Skeleton &skeleton = source.asset->skeleton;
    ModelRow &row = rows_[model];
    source.motion->external_parent_tracks().for_each(
        [this, &skeleton, model, &row](const ExternalParentTrackValue &track) {
            const ExternalParentReading at = external_parent_at(track, frame_);
            if (!at.bound)
                return;
            const std::size_t target = model_of_identity(at.target_model);
            if (target == kNoModel)
                return;
            const ModelAsset *target_asset = table_[target].asset;
            const BoneIndex bone = target_asset == nullptr ? -1 : target_asset->skeleton.find(at.target_bone);
            if (bone < 0)
                return;
            const ControllerPlace place = locate_controller(skeleton, PlannedControllers{}, track.node_name);
            if (place.kind == ControllerKind::Bone) {
                row.bones.push_back(BindingBone{place.bone, target, bone});
            } else {
                row.controllers.push_back(BindingController{track.node_name, target, bone});
            }
        });
    std::sort(row.bones.begin(), row.bones.end(),
              [](const BindingBone &one, const BindingBone &other) { return one.node < other.node; });
    row.of_bone.assign(skeleton.bones.size(), -1);
    for (std::size_t at = 0; at < row.bones.size(); at++)
        row.of_bone[static_cast<std::size_t>(row.bones[at].node)] = static_cast<int>(at);
}

//   The chains of one model, read once per skeleton and kept: a model the frame's bindings do not touch carries no node
//   another one can reach, so its chains are not planned at all.
const IkChainPlan *BindingChain::the_chain_plan_of(const ModelAsset &asset, const PlannedControllers *planned) {
    for (ChainPlanRow &held : chain_plans_) {
        if (held.asset != &asset)
            continue;
        if (held.controllers.empty() && planned != nullptr)
            held.controllers = *planned;
        return held.plan.get();
    }
    ChainPlanRow row;
    row.asset = &asset;
    auto plan = std::make_shared<IkChainPlan>();
    std::string problem;
    if (ik_plan_chains(asset.skeleton, *plan, problem)) {
        row.plan = std::move(plan);
        planned_controllers(*row.plan, row.controllers);
    }
    if (planned != nullptr && !planned->empty())
        row.controllers = *planned;
    chain_plans_.push_back(std::move(row));
    return chain_plans_.back().plan.get();
}

void BindingChain::plan_the_chains(const std::vector<PlannedControllers> *planned,
                                   const std::vector<std::size_t> *asked_about) {
    std::vector<char> touched(rows_.size(), 0);
    if (asked_about != nullptr) {
        for (const std::size_t model : *asked_about) {
            if (model < touched.size())
                touched[model] = 1;
        }
    }
    for (std::size_t model = 0; model < rows_.size(); model++) {
        if (!rows_[model].bones.empty() || !rows_[model].controllers.empty())
            touched[model] = 1;
        for (const BindingBone &hanging : rows_[model].bones) {
            if (hanging.target_model < touched.size())
                touched[hanging.target_model] = 1;
        }
        for (const BindingController &hanging : rows_[model].controllers) {
            if (hanging.target_model < touched.size())
                touched[hanging.target_model] = 1;
        }
    }
    for (std::size_t model = 0; model < rows_.size(); model++) {
        if (touched[model] == 0 || table_[model].asset == nullptr)
            continue;
        const PlannedControllers *held = planned != nullptr && model < planned->size() ? &(*planned)[model] : nullptr;
        rows_[model].chains = the_chain_plan_of(*table_[model].asset, held);
    }
}

//   Every controller this model's graph carries a node for: the ones a binding names first, then the ones its chains read
//   as a goal or a pole.
void BindingChain::an_edge(std::size_t from, std::size_t to, std::size_t from_model, std::size_t to_model) {
    if (from >= node_count_ || to >= node_count_ || from == to)
        return;
    standing_on_[to].push_back(static_cast<int>(from));
    if (from_model == to_model || from_model >= dependencies_.size() || to_model >= dependencies_.size())
        return;
    std::vector<std::size_t> &out = dependencies_[from_model];
    if (std::find(out.begin(), out.end(), to_model) == out.end())
        out.push_back(to_model);
}

void BindingChain::name_the_controllers() {
    for (std::size_t model = 0; model < rows_.size(); model++) {
        ModelRow &row = rows_[model];
        row.controller_names.clear();
        const auto note = [&row](const std::string &name) {
            if (name.empty())
                return;
            if (std::find(row.controller_names.begin(), row.controller_names.end(), name) != row.controller_names.end())
                return;
            row.controller_names.push_back(name);
        };
        for (const BindingController &hanging : row.controllers)
            note(hanging.node);
        if (row.chains == nullptr)
            continue;
        const IkChainPlan &plan = *row.chains;
        for (std::size_t at = 0; at < the_constraint_count(plan); at++) {
            const IkConstraint *constraint = the_constraint_at(plan, at);
            if (constraint == nullptr)
                continue;
            if (constraint->goal_kind == IkGoalKind::kController)
                note(constraint->goal_controller);
            note(constraint->pole_controller);
        }
    }
}

void BindingChain::number_the_nodes() {
    bone_base_.assign(rows_.size(), 0);
    controller_base_.assign(rows_.size(), 0);
    chain_base_.assign(rows_.size(), 0);
    std::size_t next = 0;
    for (std::size_t model = 0; model < rows_.size(); model++) {
        bone_base_[model] = next;
        if (table_[model].asset != nullptr)
            next += table_[model].asset->skeleton.bones.size();
    }
    for (std::size_t model = 0; model < rows_.size(); model++) {
        controller_base_[model] = next;
        next += rows_[model].controller_names.size();
    }
    for (std::size_t model = 0; model < rows_.size(); model++) {
        chain_base_[model] = next;
        if (rows_[model].chains != nullptr)
            next += the_constraint_count(*rows_[model].chains);
    }
    node_count_ = next;
}

//   The edges this frame's graph is made of, written the one way: every edge is "from" reading "to", so the graph read
//   backwards says who stands on a node.
void BindingChain::build_the_edges() {
    standing_on_.assign(node_count_, {});
    dependencies_.assign(rows_.size(), {});
    for (std::size_t model = 0; model < rows_.size(); model++) {
        ModelRow &row = rows_[model];
        const ModelAsset *asset = table_[model].asset;
        if (asset == nullptr)
            continue;
        const Skeleton &skeleton = asset->skeleton;
        const std::size_t count = skeleton.bones.size();
        row.providers.assign(count, -1);
        //   The world: a bone that hangs reads the bone it hangs on, and every other bone reads its own parent.
        for (std::size_t bone = 0; bone < count; bone++) {
            const int hanging_at = bone < row.of_bone.size() ? row.of_bone[bone] : -1;
            BoneIndex provider = -1;
            if (hanging_at >= 0) {
                const BindingBone &hanging = row.bones[static_cast<std::size_t>(hanging_at)];
                const std::size_t target = hanging.target_model;
                const ModelAsset *target_asset = target < table_.size() ? table_[target].asset : nullptr;
                if (target_asset != nullptr && hanging.target_bone >= 0 &&
                    static_cast<std::size_t>(hanging.target_bone) < target_asset->skeleton.bones.size()) {
                    an_edge(node_of_bone(model, static_cast<BoneIndex>(bone)),
                            node_of_bone(target, hanging.target_bone), model, target);
                    if (target == model)
                        provider = hanging.target_bone;
                }
            } else {
                provider = bone_link(skeleton, static_cast<BoneIndex>(bone)).parent;
                if (provider >= 0)
                    an_edge(node_of_bone(model, static_cast<BoneIndex>(bone)), node_of_bone(model, provider), model,
                            model);
            }
            row.providers[bone] = provider;
        }
        //   The append: a bone that eats an append reads the bone it eats from.
        for (std::size_t bone = 0; bone < count; bone++) {
            if (!eats_append(skeleton, bone))
                continue;
            const BoneIndex append = skeleton.bones[bone].append.parent;
            if (append >= 0 && static_cast<std::size_t>(append) < count)
                an_edge(node_of_bone(model, static_cast<BoneIndex>(bone)), node_of_bone(model, append), model, model);
        }
        //   The controllers: one a binding hangs reads that bone this frame, and one that hangs on nothing reads the bone
        //   its capture stands in - the one bone it stands on when the frame says nothing about it.
        for (std::size_t at = 0; at < row.controller_names.size(); at++) {
            const std::string &name = row.controller_names[at];
            const std::size_t node = node_of_controller(model, at);
            const BindingController *hanging = nullptr;
            for (const BindingController &held : row.controllers) {
                if (held.node == name) {
                    hanging = &held;
                    break;
                }
            }
            if (hanging != nullptr) {
                const std::size_t target = hanging->target_model;
                const ModelAsset *target_asset = target < table_.size() ? table_[target].asset : nullptr;
                if (target_asset != nullptr && hanging->target_bone >= 0 &&
                    static_cast<std::size_t>(hanging->target_bone) < target_asset->skeleton.bones.size())
                    an_edge(node, node_of_bone(target, hanging->target_bone), model, target);
                continue;
            }
            const ChainPlanRow *held = nullptr;
            for (const ChainPlanRow &row_at : chain_plans_) {
                if (row_at.asset == asset) {
                    held = &row_at;
                    break;
                }
            }
            const PlannedController *planned = held == nullptr ? nullptr : named_controller(held->controllers, name);
            if (planned == nullptr || planned->capture_bone.empty())
                continue;
            const BoneIndex capture = skeleton.find(planned->capture_bone);
            if (capture >= 0 && static_cast<std::size_t>(capture) < count)
                an_edge(node, node_of_bone(model, capture), model, model);
        }
        build_the_chain_edges(model);
    }
}

void BindingChain::build_the_chain_edges(std::size_t model) {
    ModelRow &row = rows_[model];
    const ModelAsset *asset = table_[model].asset;
    if (asset == nullptr || row.chains == nullptr)
        return;
    const Skeleton &skeleton = asset->skeleton;
    const std::size_t count = skeleton.bones.size();
    std::vector<std::vector<BoneIndex>> standing(count);
    for (std::size_t bone = 0; bone < count; bone++) {
        const BoneIndex above = row.providers[bone];
        if (above >= 0 && static_cast<std::size_t>(above) < count)
            standing[static_cast<std::size_t>(above)].push_back(static_cast<BoneIndex>(bone));
    }
    const IkChainPlan &plan = *row.chains;
    std::vector<BoneIndex> members;
    std::vector<char> turned(count, 0);
    for (std::size_t at = 0; at < the_constraint_count(plan); at++) {
        const IkConstraint *constraint = the_constraint_at(plan, at);
        if (constraint == nullptr)
            continue;
        const std::size_t chain = node_of_chain(model, at);
        the_bones_a_chain_turns(plan, *constraint, &members);
        std::fill(turned.begin(), turned.end(), 0);
        for (const BoneIndex member : members) {
            if (member >= 0 && static_cast<std::size_t>(member) < count)
                turned[static_cast<std::size_t>(member)] = 1;
        }
        //   What the chain reads before it turns anything: the bone or the controller it pulls towards, and its pole.
        if (constraint->goal_kind == IkGoalKind::kBone && constraint->goal_bone >= 0) {
            an_edge(chain, node_of_bone(model, constraint->goal_bone), model, model);
        } else if (constraint->goal_kind == IkGoalKind::kController) {
            const std::size_t goal = controller_node_named(model, constraint->goal_controller);
            if (goal != kNoNode)
                an_edge(chain, goal, model, model);
        }
        if (constraint->has_pole()) {
            const std::size_t pole = controller_node_named(model, constraint->pole_controller);
            if (pole != kNoNode)
                an_edge(chain, pole, model, model);
        }
        for (const BoneIndex member : members) {
            if (member < 0 || static_cast<std::size_t>(member) >= count)
                continue;
            const std::size_t m = static_cast<std::size_t>(member);
            an_edge(node_of_bone(model, member), chain, model, model);
            //   A bone whose own world is built from a bone the chain turns stands on the chain too: its children and the
            //   bones that hang on it.
            for (const BoneIndex below : standing[m])
                an_edge(node_of_bone(model, below), chain, model, model);
            //   The first bone above the chain that the chain does not turn.
            BoneIndex above = row.providers[m];
            for (std::size_t step = 0; above >= 0 && static_cast<std::size_t>(above) < count && step < count; step++) {
                if (turned[static_cast<std::size_t>(above)] == 0)
                    break;
                above = row.providers[static_cast<std::size_t>(above)];
            }
            if (above >= 0 && static_cast<std::size_t>(above) < count)
                an_edge(chain, node_of_bone(model, above), model, model);
            //   The append a bone the chain turns eats is a cell the chain reads.
            if (eats_append(skeleton, m)) {
                const BoneIndex append = skeleton.bones[m].append.parent;
                if (append >= 0 && static_cast<std::size_t>(append) < count &&
                    turned[static_cast<std::size_t>(append)] == 0)
                    an_edge(chain, node_of_bone(model, append), model, model);
            }
        }
    }
}

//   This frame's bone order: every bone after the bone its world comes from, whether that bone stands in its own model or
//   in another one, and bones this frame's bindings do not order between each other in the order their deform layers give
//   them, so a scene that binds nothing keeps the order it had. A ring an older file carries is walked once and the edge
//   that meets it is dropped: the bone stands on what was written before it rather than on nothing at all.
void BindingChain::order_the_bones() {
    std::vector<BonePlace> base;
    std::size_t bones_total = 0;
    for (std::size_t model = 0; model < rows_.size(); model++) {
        const ModelAsset *asset = table_[model].asset;
        if (asset == nullptr)
            continue;
        const Skeleton &skeleton = asset->skeleton;
        const std::size_t count = skeleton.bones.size();
        std::vector<BoneIndex> by_layer(count);
        std::iota(by_layer.begin(), by_layer.end(), BoneIndex{0});
        std::stable_sort(by_layer.begin(), by_layer.end(), [&skeleton](BoneIndex one, BoneIndex other) {
            return skeleton.bones[static_cast<std::size_t>(one)].deform_layer <
                   skeleton.bones[static_cast<std::size_t>(other)].deform_layer;
        });
        for (const BoneIndex bone : by_layer)
            base.push_back(BonePlace{model, bone});
        bones_total += count;
    }
    order_.clear();
    order_.reserve(bones_total);
    std::vector<char> placed(bones_total, 0);
    std::vector<char> inside(bones_total, 0);
    const auto place = [&](auto &&self, const BonePlace &at) -> void {
        const std::size_t node = node_of_bone(at.model, at.bone);
        if (node >= placed.size() || placed[node] != 0 || inside[node] != 0)
            return;
        inside[node] = 1;
        const BonePlace above = provider_of(at.model, at.bone);
        if (above.bone >= 0)
            self(self, above);
        inside[node] = 0;
        placed[node] = 1;
        order_.push_back(at);
    };
    for (const BonePlace &at : base)
        place(place, at);
    place_of_bone_.assign(bones_total, order_.size());
    std::vector<std::vector<BoneIndex>> per_model(rows_.size());
    for (std::size_t at = 0; at < order_.size(); at++) {
        const BonePlace place_at = order_[at];
        place_of_bone_[node_of_bone(place_at.model, place_at.bone)] = at;
        per_model[place_at.model].push_back(place_at.bone);
    }
    for (std::size_t model = 0; model < rows_.size(); model++)
        rows_[model].world_order = std::move(per_model[model]);
}

void BindingChain::note_what_each_model_reads() {
    reads_.assign(rows_.size(), 0);
    for (std::size_t model = 0; model < rows_.size(); model++) {
        const auto note = [this, model](std::size_t target_model, BoneIndex target_bone) {
            if (target_bone < 0 || target_model == model || target_model >= rows_.size())
                return;
            const std::size_t place = position_of(target_model, target_bone);
            if (place != order_.size() && place + 1 > reads_[model])
                reads_[model] = place + 1;
        };
        for (const BindingBone &hanging : rows_[model].bones)
            note(hanging.target_model, hanging.target_bone);
        for (const BindingController &hanging : rows_[model].controllers)
            note(hanging.target_model, hanging.target_bone);
    }
}

void BindingChain::order_the_models() {
    const std::size_t count = rows_.size();
    std::vector<int> answer(count, -1);
    std::vector<char> inside(count, 0);
    for (std::size_t model = 0; model < count; model++)
        layer_of(model, dependencies_, &answer, &inside);
    int deepest = 0;
    for (const int at : answer)
        deepest = std::max(deepest, at);
    //   Inside one layer the models are listed in this frame's bone order, by the earliest bone each of them carries: a
    //   round runs them in the order the frame's worlds are written in.
    std::vector<std::size_t> first_place(count, order_.size());
    for (std::size_t at = 0; at < order_.size(); at++) {
        const std::size_t model = order_[at].model;
        if (first_place[model] == order_.size())
            first_place[model] = at;
    }
    std::vector<std::size_t> by_place(count);
    std::iota(by_place.begin(), by_place.end(), std::size_t{0});
    std::stable_sort(by_place.begin(), by_place.end(), [this, &first_place](std::size_t one, std::size_t other) {
        const std::size_t one_reads = one < reads_.size() ? reads_[one] : 0;
        const std::size_t other_reads = other < reads_.size() ? reads_[other] : 0;
        if (one_reads != other_reads)
            return one_reads < other_reads;
        return first_place[one] < first_place[other];
    });
    layers_.assign(static_cast<std::size_t>(deepest) + 1, {});
    for (const std::size_t model : by_place)
        layers_[static_cast<std::size_t>(answer[model])].push_back(model);
}

std::size_t BindingChain::node_of_bone(std::size_t model, BoneIndex bone) const {
    if (model >= bone_base_.size() || bone < 0)
        return kNoNode;
    return bone_base_[model] + static_cast<std::size_t>(bone);
}

std::size_t BindingChain::node_of_controller(std::size_t model, std::size_t at) const {
    if (model >= controller_base_.size())
        return kNoNode;
    return controller_base_[model] + at;
}

std::size_t BindingChain::node_of_chain(std::size_t model, std::size_t at) const {
    if (model >= chain_base_.size())
        return kNoNode;
    return chain_base_[model] + at;
}

std::size_t BindingChain::controller_node_named(std::size_t model, const std::string &name) const {
    if (model >= rows_.size() || name.empty())
        return kNoNode;
    const std::vector<std::string> &names = rows_[model].controller_names;
    for (std::size_t at = 0; at < names.size(); at++) {
        if (names[at] == name)
            return node_of_controller(model, at);
    }
    return kNoNode;
}

std::size_t BindingChain::node_named(std::size_t model, const std::string &name) const {
    if (model >= rows_.size() || name.empty())
        return kNoNode;
    const ModelAsset *asset = table_[model].asset;
    if (asset != nullptr) {
        const BoneIndex bone = asset->skeleton.find(name);
        if (bone >= 0)
            return node_of_bone(model, bone);
    }
    return controller_node_named(model, name);
}

BindingChain::BonePlace BindingChain::bone_of_node(std::size_t node) const {
    BonePlace out;
    if (bone_base_.empty() || node >= node_count_)
        return out;
    const std::size_t model = sorted_upper_bound(bone_base_.data(), bone_base_.size(), node) - 1;
    if (model >= rows_.size())
        return out;
    const std::size_t bone = node - bone_base_[model];
    if (bone >= rows_[model].providers.size())
        return BonePlace{};
    out.model = model;
    out.bone = static_cast<BoneIndex>(bone);
    return out;
}

const BindingChain::ModelRow &BindingChain::no_row() {
    static const ModelRow nothing;
    return nothing;
}

const std::vector<int> &BindingChain::no_cells() {
    static const std::vector<int> nothing;
    return nothing;
}

const std::vector<BoneIndex> &BindingChain::no_bones() {
    static const std::vector<BoneIndex> nothing;
    return nothing;
}

const std::vector<BindingBone> &BindingChain::hanging_bones(std::size_t model) const {
    return model < rows_.size() ? rows_[model].bones : no_row().bones;
}

const std::vector<int> &BindingChain::hanging_of_bone(std::size_t model) const {
    return model < rows_.size() ? rows_[model].of_bone : no_cells();
}

const BindingController *BindingChain::hanging_controller(std::size_t model, const std::string &node) const {
    if (model >= rows_.size())
        return nullptr;
    for (const BindingController &one : rows_[model].controllers) {
        if (one.node == node)
            return &one;
    }
    return nullptr;
}

const BindingChain::ModelBatch &BindingChain::layer(std::size_t at) const {
    static const ModelBatch nothing;
    return at < layers_.size() ? layers_[at] : nothing;
}

const std::vector<BoneIndex> &BindingChain::world_order(std::size_t model) const {
    return model < rows_.size() ? rows_[model].world_order : no_bones();
}

std::size_t BindingChain::position_of(std::size_t model, BoneIndex bone) const {
    const std::size_t node = node_of_bone(model, bone);
    if (node >= place_of_bone_.size())
        return order_.size();
    return place_of_bone_[node];
}

BindingChain::BonePlace BindingChain::provider_of(std::size_t model, BoneIndex bone) const {
    if (model >= rows_.size() || bone < 0 || static_cast<std::size_t>(bone) >= rows_[model].providers.size())
        return BonePlace{};
    const int hanging_at = static_cast<std::size_t>(bone) < rows_[model].of_bone.size()
                               ? rows_[model].of_bone[static_cast<std::size_t>(bone)]
                               : -1;
    if (hanging_at >= 0) {
        const BindingBone &hanging = rows_[model].bones[static_cast<std::size_t>(hanging_at)];
        return BonePlace{hanging.target_model, hanging.target_bone};
    }
    const BoneIndex above = rows_[model].providers[static_cast<std::size_t>(bone)];
    if (above < 0)
        return BonePlace{};
    return BonePlace{model, above};
}

void BindingChain::rounds_of(const ModelBatch &batch, std::vector<ModelBatch> *out) const {
    out->clear();
    if (!hangs_anything_ || layers_.size() <= 1) {
        out->push_back(batch);
        return;
    }
    for (const ModelBatch &layer : layers_) {
        ModelBatch round;
        for (const std::size_t model : layer) {
            if (std::find(batch.begin(), batch.end(), model) != batch.end())
                round.push_back(model);
        }
        if (!round.empty())
            out->push_back(std::move(round));
    }
}

bool BindingChain::would_close_a_ring(std::size_t node_model, const std::string &node, std::size_t target_model,
                                      BoneIndex target_bone) const {
    const std::size_t from = node_named(node_model, node);
    if (from == kNoNode)
        return false;
    const std::size_t to = node_of_bone(target_model, target_bone);
    if (to == kNoNode)
        return false;
    if (from == to)
        return true;
    std::vector<char> seen(node_count_, 0);
    std::vector<std::size_t> pending{from};
    seen[from] = 1;
    while (!pending.empty()) {
        const std::size_t at = pending.back();
        pending.pop_back();
        for (const int next : standing_on_[at]) {
            const std::size_t one = static_cast<std::size_t>(next);
            if (one == to)
                return true;
            if (one >= seen.size() || seen[one] != 0)
                continue;
            seen[one] = 1;
            pending.push_back(one);
        }
    }
    return false;
}

void BindingChain::bones_standing_on(std::size_t node_model, const std::string &node,
                                     std::vector<std::vector<BoneIndex>> *out) const {
    out->assign(rows_.size(), {});
    const std::size_t from = node_named(node_model, node);
    if (from == kNoNode)
        return;
    std::vector<char> seen(node_count_, 0);
    std::vector<std::size_t> pending{from};
    seen[from] = 1;
    while (!pending.empty()) {
        const std::size_t at = pending.back();
        pending.pop_back();
        for (const int next : standing_on_[at]) {
            const std::size_t one = static_cast<std::size_t>(next);
            if (one >= seen.size() || seen[one] != 0)
                continue;
            seen[one] = 1;
            const BonePlace place = bone_of_node(one);
            if (place.bone >= 0)
                (*out)[place.model].push_back(place.bone);
            pending.push_back(one);
        }
    }
}

}
