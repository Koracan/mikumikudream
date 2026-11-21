#include "operators/derived_store.h"

#include "eval/ik_apply.h"
#include "io/pmx_reader.h"
#include "operators/model_graphs.h"
#include "operators/values.h"
#include "physics/physics_profile_load.h"
#include "session/model_assets.h"
#include "session/phase_ledger.h"

#include <array>
#include <initializer_list>
#include <utility>

namespace mmdm {
namespace operators {

bool StateStamp::same_version(const StateStamp &other) const {
    return edit_version == other.edit_version && view == other.view && undo_depth == other.undo_depth &&
           undo_cursor == other.undo_cursor && history_cell == other.history_cell;
}

bool DerivedStore::state_still_answers(const StateStamp &now) const {
    return state.holds && state.stamp.same_version(now);
}

void DerivedStore::hold_state(const StateStamp &now, values::AppState snapshot) {
    state.value = std::move(snapshot);
    state.stamp = now;
    state.holds = true;
    state.changes += 1;
}

bool DerivedStore::rows_still_answer(const Identity &edit_version, const std::string &assets) const {
    return row_model.holds && row_model.edit_version == edit_version && row_model.assets == assets;
}

void DerivedStore::hold_rows(const Identity &edit_version, const std::string &assets, values::RowModel rows) {
    row_model.rows = std::move(rows);
    row_model.edit_version = edit_version;
    row_model.assets = assets;
    row_model.holds = true;
    row_model.builds += 1;
}

const values::TimelineFrameState *DerivedStore::frame_recorded_at(FrameIndex frame,
                                                                  const Identity &edit_version) const {
    const auto seen = frames.find(frame);
    if (seen == frames.end() || !seen->second.present || seen->second.identity.edit_version != edit_version)
        return nullptr;
    return &seen->second;
}

void DerivedStore::note_frame_recorded_at(FrameIndex frame, values::TimelineFrameState entry) {
    entry.present = true;
    entry.frame = frame;
    frames[frame] = std::move(entry);
}

const EditProductEvidence *DerivedStore::product_evidence_for(std::size_t model, const Identity &edit_version) const {
    if (model >= product_evidence.size())
        return nullptr;
    const ProductEvidenceSlot &slot = product_evidence[model];
    return slot.holds && slot.edit_version == edit_version ? &slot.evidence : nullptr;
}

void DerivedStore::note_product_evidence(std::size_t model, const Identity &edit_version,
                                         EditProductEvidence evidence) {
    if (product_evidence.size() <= model)
        product_evidence.resize(model + 1);
    ProductEvidenceSlot &slot = product_evidence[model];
    slot.evidence = std::move(evidence);
    slot.edit_version = edit_version;
    slot.holds = true;
}

bool DerivedStore::pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const {
    return rig.holds && rig.edit_version == edit_version && rig.frame_key == frame_key && rig.frame == frame;
}

const std::vector<ModelEvaluation> &DerivedStore::pose_at(const EditData &edit, const session::View &view,
                                                          FrameIndex frame) {
    bind_assets(edit);
    const std::string &profile_name = edit.project().session().profile;
    const int substeps = edit.project().session().substeps;
    if (rig.machine == nullptr || rig.profile != profile_name || rig.substeps != substeps) {
        //   The machine this cell holds is the bones' own: it never drives a world, so a physics driven bone stays at
        //   its animated pose until the world the driver walked hands its write-back back. The world is a machine of
        //   its own, with its own history, and it is not this cell.
        rig.machine = std::make_unique<SkeletonEvaluator>();
        rig.profile = profile_name;
        rig.substeps = substeps;
        rig.holds = false;
    }
    const Identity edit_version = edit.identity();
    const Identity frame_key = view.frame_key();
    if (!pose_stands_at(edit_version, frame_key, frame)) {
        values::PhaseTimer timer(values::Phase::EvaluationReplay);
        rig.machine->evaluate(evaluation_model_sources_of(edit, assets), rig.poses, frame, view.candidate());
        rig.edit_version = edit_version;
        rig.frame_key = frame_key;
        rig.frame = frame;
        rig.holds = true;
        rig.changes += 1;
        rig.solved = false;
    }
    //   The half is keyed by the pose it ran on: a key that moved computes the pose again and the half runs again, so a
    //   solve is never handed out under a value, a candidate or a frame it was not made for.
    if (!rig.solved)
        solve_controller_half(edit, view, frame);
    return rig.machine->results();
}

namespace {

//   One model's readings folded into the frame's: every count is a sum, and the residual is the worst one with the
//   constraint it belongs to.
void fold_readings(const IkApplyReadings &one, IkApplyReadings *into) {
    if (!into->ran) {
        *into = one;
        return;
    }
    into->constraints += one.constraints;
    into->controller_sourced += one.controller_sourced;
    into->without_a_value += one.without_a_value;
    into->switched_off += one.switched_off;
    into->solved += one.solved;
    into->refused += one.refused;
    into->pose_copies += one.pose_copies;
    into->sampler_builds += one.sampler_builds;
    into->controller_samples += one.controller_samples;
    into->hierarchy_builds += one.hierarchy_builds;
    into->internal_pose_copies += one.internal_pose_copies;
    if (one.max_residual >= into->max_residual) {
        into->max_residual = one.max_residual;
        into->worst = one.worst;
    }
    into->entries.insert(into->entries.end(), one.entries.begin(), one.entries.end());
}

}

//   Evaluation done, skinning not yet: the controllers of the graph the document's own cell carries are solved on this
//   frame's pose, and the rows that wrote go into the pose table's channel, which is the pose the world places its bodies
//   on and writes back into. Each model answers only to its own graph: the half a skeleton derives carries no controller
//   constraint and so solves nothing.
void DerivedStore::solve_controller_half(const EditData &edit, const session::View &view, FrameIndex frame) {
    rig.ik = IkApplyReadings{};
    rig.solved = true;
    ik_half_run_count += 1;
    if (rig.machine == nullptr)
        return;
    std::vector<ModelEvaluation> &poses = rig.machine->pose_for_ik_half();
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit, assets);
    bool pose_moved = false;
    for (std::size_t model = 0; model < poses.size() && model < models.size(); model++) {
        const IkConstraintGraph *graph = carried_graph(edit, model);
        if (graph == nullptr)
            continue;
        const ModelAsset *asset = models[model].asset;
        const MotionValue *motion = models[model].motion;
        if (asset == nullptr || motion == nullptr)
            continue;
        //   The sampler the beat sampled this model with: borrowed, never built a second time for one frame.
        const MotionSampler *sampler = rig.machine->sampler_of_beat(model);
        const IkApplyReadings one = apply_controller_ik(*graph, models[model].model_identity, *asset, *motion, frame,
                                                        view.candidate(), poses[model], sampler);
        if (!one.ran)
            continue;
        fold_readings(one, &rig.ik);
        if (one.solved == 0)
            continue;
        pose_moved = true;
        rig.machine->note_pose_half_wrote(model);
    }
    if (pose_moved)
        rig.machine->publish_pose_world_reads(models, rig.poses);
}

const SkeletonEvaluator *DerivedStore::rig_machine() const { return rig.machine.get(); }

bool DerivedStore::WorldSlot::hold_write_back(const PoseSet &poses, FrameIndex frame) {
    written_back.clear();
    settled_frame = -1;
    for (std::size_t model = 0; model < poses.size(); model++) {
        const PoseChannel &channel = poses.at(model);
        for (std::size_t bone = 0; bone < channel.bones.size(); bone++) {
            if (!channel.bones[bone].physics_driven)
                continue;
            written_back.push_back(WrittenBackBone{model, bone, channel.bones[bone]});
        }
    }
    if (written_back.empty())
        return false;
    settled_frame = frame;
    return true;
}

void DerivedStore::WorldSlot::let_write_back_go() {
    written_back.clear();
    settled_frame = -1;
}

bool DerivedStore::gesture_step_answers(const Identity &edit_version, const Identity &drag, FrameIndex frame) const {
    return gesture.holds && gesture.edit_version == edit_version && gesture.drag == drag && gesture.frame == frame;
}

const session::GizmoGesture *DerivedStore::held_gesture_step() const { return gesture.holds ? &gesture.step : nullptr; }

void DerivedStore::hold_gesture_step(const Identity &edit_version, const Identity &drag, FrameIndex frame,
                                     session::GizmoGesture step) {
    gesture.edit_version = edit_version;
    gesture.drag = drag;
    gesture.frame = frame;
    gesture.step = std::move(step);
    gesture.holds = true;
    gesture.hit = false;
    gesture.builds += 1;
}

void DerivedStore::note_gesture_step_hit() {
    gesture.hit = true;
    gesture.hits += 1;
}

const IkConstraintGraph *DerivedStore::graph_parsed_for(const Identity &identity) const {
    for (const ParsedGraphSlot &slot : parsed_graphs) {
        if (slot.holds && slot.identity == identity)
            return &slot.graph;
    }
    return nullptr;
}

void DerivedStore::note_graph_parsed_for(const Identity &identity, IkConstraintGraph graph) {
    for (ParsedGraphSlot &slot : parsed_graphs) {
        if (!slot.holds || slot.identity == identity) {
            slot.identity = identity;
            slot.graph = std::move(graph);
            slot.holds = true;
            return;
        }
    }
    ParsedGraphSlot fresh;
    fresh.identity = identity;
    fresh.graph = std::move(graph);
    fresh.holds = true;
    parsed_graphs.push_back(std::move(fresh));
}

const DerivedStore::DerivedGraphSlot *DerivedStore::graph_derived_from(const std::string &asset_key) const {
    for (const DerivedGraphSlot &slot : derived_graphs) {
        if (slot.holds && slot.asset_key == asset_key)
            return &slot;
    }
    return nullptr;
}

void DerivedStore::note_graph_derived_from(const std::string &asset_key, std::string text,
                                           std::shared_ptr<const IkConstraintGraph> graph) {
    for (DerivedGraphSlot &slot : derived_graphs) {
        if (!slot.holds || slot.asset_key == asset_key) {
            slot.asset_key = asset_key;
            slot.text = std::move(text);
            slot.graph = std::move(graph);
            slot.holds = true;
            return;
        }
    }
    DerivedGraphSlot fresh;
    fresh.asset_key = asset_key;
    fresh.text = std::move(text);
    fresh.graph = std::move(graph);
    fresh.holds = true;
    derived_graphs.push_back(std::move(fresh));
}

const DerivedStore::ChainPlanSlot *DerivedStore::chain_plan_for(const std::string &asset_key) const {
    for (const ChainPlanSlot &slot : chain_plans) {
        if (slot.holds && slot.asset_key == asset_key)
            return &slot;
    }
    return nullptr;
}

void DerivedStore::note_chain_plan(const std::string &asset_key, std::shared_ptr<const IkChainPlan> plan) {
    for (ChainPlanSlot &slot : chain_plans) {
        if (!slot.holds || slot.asset_key == asset_key) {
            slot.asset_key = asset_key;
            slot.plan = std::move(plan);
            slot.holds = true;
            slot.builds++;
            return;
        }
    }
    ChainPlanSlot fresh;
    fresh.asset_key = asset_key;
    fresh.plan = std::move(plan);
    fresh.holds = true;
    fresh.builds = 1;
    chain_plans.push_back(std::move(fresh));
}

ChainPlanLookup chains_planned_for(const ModelAsset &asset) {
    ChainPlanLookup out;
    DerivedStore &store = derived_store();
    const std::string key = asset.key.text();
    const DerivedStore::ChainPlanSlot *cell = store.chain_plan_for(key);
    out.hit = cell != nullptr && cell->plan != nullptr;
    if (!out.hit) {
        auto plan = std::make_shared<IkChainPlan>();
        if (!ik_plan_chains(asset.skeleton, *plan, out.problem))
            return out;
        store.note_chain_plan(key, std::move(plan));
        cell = store.chain_plan_for(key);
        if (cell == nullptr || cell->plan == nullptr) {
            out.problem = "the chains could not be held in this layer's store";
            return out;
        }
    }
    out.plan = cell->plan.get();
    out.builds = cell->builds;
    return out;
}

bool DerivedStore::controller_graph_answers(const Identity &edit_version, std::size_t model) const {
    return controller_graph.holds && controller_graph.edit_version == edit_version && controller_graph.model == model;
}

void DerivedStore::hold_controller_graph(const Identity &edit_version, std::size_t model, std::string asset_key,
                                         std::string text, std::shared_ptr<const IkConstraintGraph> graph,
                                         std::vector<std::string> controllers, std::vector<ControllerTrack> tracks,
                                         std::size_t derived, std::size_t generated, std::size_t chains) {
    controller_graph.edit_version = edit_version;
    controller_graph.model = model;
    controller_graph.asset_key = std::move(asset_key);
    controller_graph.text = std::move(text);
    controller_graph.graph = std::move(graph);
    controller_graph.controllers = std::move(controllers);
    controller_graph.tracks = std::move(tracks);
    controller_graph.derived = derived;
    controller_graph.generated = generated;
    controller_graph.chains = chains;
    controller_graph.holds = true;
    controller_graph.builds += 1;
}

FrameIndex DerivedStore::max_key_frame_of_a_motion(std::size_t model, const MotionValue &motion) {
    if (model_max_key_frames.size() <= model)
        model_max_key_frames.resize(model + 1);
    MaxKeyFrameSlot &slot = model_max_key_frames[model];
    const Identity &leaf = motion.identity();
    if (slot.holds && slot.leaf == leaf)
        return slot.frame;
    slot.leaf = leaf;
    slot.frame = motion.max_frame();
    slot.holds = true;
    return slot.frame;
}

FrameIndex DerivedStore::max_key_frame_of_camera(const PersistentKeyMap<CameraKeyframe> &keys) {
    MaxKeyFrameSlot &slot = camera_max_key_frame;
    const Identity &leaf = keys.identity();
    if (slot.holds && slot.leaf == leaf)
        return slot.frame;
    const std::optional<FrameIndex> last = keys.last_frame();
    slot.leaf = leaf;
    slot.frame = last.has_value() ? *last : 0;
    slot.holds = true;
    return slot.frame;
}

//   The order the cells go in is the table's, and the table is in the header beside the cells: this loop knows one thing
//   only, that a cell answers whether it had something to let go.
void DerivedStore::settle() {
    if (held_bytes() <= budget_bytes)
        return;
    for (const ADroppedCell &cell : order_a_cap_drops_them()) {
        while (held_bytes() > budget_bytes && cell.let_one_go(*this))
            dropped.*(cell.dropped) += 1;
    }
}

DerivedStore &derived_store() {
    static DerivedStore store;
    return store;
}

void bind_assets(const EditData &edit) {
    DerivedStore &derived = derived_store();
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelValue *model = edit.model_at(index);
        if (model == nullptr || model->record().source_path().empty())
            continue;
        if (derived.assets.asset_parsed_for(model->record().source_path()) != nullptr)
            continue;
        AssetKey key;
        std::string problem;
        if (!asset_key_of(model->record().source_path(), &key, &problem))
            continue;
        derived.assets.asset_for(key, &problem, nullptr);
    }
}

const ModelAsset *asset_of(const EditData &edit, std::size_t index) {
    return asset_of_model(edit, derived_store().assets, index);
}

FrameIndex max_key_frame_of_model(const EditData &edit, std::size_t model) {
    const MotionValue *motion = edit.motion_of(model);
    return motion == nullptr ? 0 : derived_store().max_key_frame_of_a_motion(model, *motion);
}

const PhysicsProfile &resolved_profile(const EditData &edit) {
    DerivedStore &derived = derived_store();
    const std::string &name = edit.project().session().profile;
    DerivedStore::ProfileSlot &slot = derived.profile;
    if (slot.holds && slot.name == name)
        return slot.profile;
    slot.profile = name.empty() ? builtin_physics_profile() : resolve_physics_profile(name).profile;
    slot.name = name;
    slot.holds = true;
    return slot.profile;
}

}
}
