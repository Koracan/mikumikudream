module;
#include <optional>
#include <array>

#include <utility>
#include <cstddef>
#include <string>
#include <vector>
#include <memory>

module mmdm.operator_values;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.persistent;
import mmdm.session;
import mmdm.types;
import mmdm.physics;
import mmdm.physics_bullet;
import mmdm.pmx;

namespace mmdm {
namespace operators {

bool StateStamp::same_version(const StateStamp &other) const {
    return edit_version == other.edit_version && view == other.view && undo_depth == other.undo_depth &&
           undo_cursor == other.undo_cursor && history_checkpoint == other.history_checkpoint;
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

const EditProductEvidence *DerivedStore::product_evidence_for(std::size_t model, const Identity &edit_version) const {
    if (model >= product_evidence.size())
        return nullptr;
    const ProductEvidenceSlot &slot = product_evidence[model];
    return slot.holds && slot.edit_version == edit_version ? &slot.evidence : nullptr;
}

const EditProductEvidence &DerivedStore::note_product_evidence(std::size_t model, const Identity &edit_version,
                                                               EditProductEvidence evidence) {
    if (product_evidence.size() <= model)
        product_evidence.resize(model + 1);
    ProductEvidenceSlot &slot = product_evidence[model];
    slot.evidence = std::move(evidence);
    slot.edit_version = edit_version;
    slot.holds = true;
    return slot.evidence;
}

bool DerivedStore::pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const {
    return rig.holds && rig.edit_version == edit_version && rig.frame_key == frame_key && rig.frame == frame;
}

void DerivedStore::the_pose_no_longer_stands() {
    rig.holds = false;
    rig.solved = false;
    rig.write_back_folded = false;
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
        the_pose_no_longer_stands();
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
        rig.write_back_folded = false;
        rig.changes += 1;
        //   The evaluation ends with the controller half, so the pose it left is the solved one.
        rig.solved = true;
    }
    //   The half is keyed by the pose it ran on: a trip that derived that pose again after the evaluation (the physics
    //   write-back) clears the bit, and the half runs once more here, so a solve is never handed out under a value, a
    //   candidate or a frame it was not made for.
    if (!rig.solved) {
        solve_controller_half(edit, view, frame);
        rig.solved = true;
    }
    return rig.machine->results();
}

void DerivedStore::solve_controller_half(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (rig.machine == nullptr)
        return;
    rig.machine->solve_controller_half(evaluation_model_sources_of(edit, assets), rig.poses, frame, view.candidate());
}

const IkApplyReadings &DerivedStore::ik_half() const {
    static const IkApplyReadings nothing_ran;
    return rig.machine == nullptr ? nothing_ran : rig.machine->ik_half();
}

IkTrialSolve DerivedStore::trial_solve_chain(const EditData &edit, const session::View &view, FrameIndex frame,
                                             std::size_t model, BoneIndex ik_bone, const Vec3 &goal) {
    pose_at(edit, view, frame);
    if (rig.machine == nullptr) {
        IkTrialSolve out;
        out.problem = "this session holds no machine that posed that frame";
        return out;
    }
    return rig.machine->trial_solve_chain(model, ik_bone, goal);
}

long long DerivedStore::ik_half_runs() const { return rig.machine == nullptr ? 0 : rig.machine->ik_half_runs(); }

const SkeletonEvaluator *DerivedStore::rig_machine() const { return rig.machine.get(); }

void DerivedStore::WorldSlot::hold_write_back(const std::vector<WorldWrittenRow> &rows, FrameIndex frame) {
    written_back = rows;
    settled_frame = frame;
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

const DerivedStore::CrossingsSlot *DerivedStore::crossings_for(const std::string &asset_key) const {
    for (const CrossingsSlot &slot : crossings_geometry) {
        if (slot.holds && slot.asset_key == asset_key)
            return &slot;
    }
    return nullptr;
}

void DerivedStore::note_crossings_geometry(const std::string &asset_key,
                                           std::shared_ptr<const CrossingsGeometry> geometry) {
    for (CrossingsSlot &slot : crossings_geometry) {
        if (!slot.holds || slot.asset_key == asset_key) {
            slot.asset_key = asset_key;
            slot.geometry = std::move(geometry);
            slot.holds = true;
            slot.builds++;
            return;
        }
    }
    CrossingsSlot fresh;
    fresh.asset_key = asset_key;
    fresh.geometry = std::move(geometry);
    fresh.holds = true;
    fresh.builds = 1;
    crossings_geometry.push_back(std::move(fresh));
}

const CrossingsGeometry &crossings_geometry_of(const ModelAsset &asset) {
    static const CrossingsGeometry nothing;
    DerivedStore &store = derived_store();
    const std::string key = asset.key.text();
    const DerivedStore::CrossingsSlot *cell = store.crossings_for(key);
    if (cell == nullptr) {
        auto geometry = std::make_shared<CrossingsGeometry>();
        build_crossings_geometry(asset, geometry.get());
        store.note_crossings_geometry(key, std::move(geometry));
        cell = store.crossings_for(key);
        if (cell == nullptr || cell->geometry == nullptr)
            return nothing;
    }
    return *cell->geometry;
}

PlannedControllers planned_controllers_of(const ModelAsset &asset) {
    PlannedControllers out;
    const ChainPlanLookup planned = chains_planned_for(asset);
    if (planned.plan != nullptr)
        planned_controllers(*planned.plan, out);
    return out;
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

namespace {

//   One cell a cap may drop: the one door that lets a unit of it go, and the counter a drop is counted on. A slot
//   that holds one answer answers true once and false after that; a notebook lets one entry go per call. So the
//   ladder a settle used to be is a loop over one table.
struct ADroppedCell {
    bool (*let_one_go)(DerivedStore &);
    long long DerivedStore::DroppedCells::*dropped;
};

//   The order a cap drops cells in, the cheapest to rebuild first. This table is the only place that order is
//   written: a gesture step is one drag and one candidate, a name resolves in one lookup, a leaf's last key
//   frame is one last-frame query per track, the chains of one asset are one derive pass plus one arm plan over
//   the same skeleton, a row model is one pass over the value and the files its records name, a frame notebook entry
//   and the pose of one frame are one evaluation each, and a product is an encode of a motion. The assembly goes before that pose
//   because letting it go costs one write of each instance's vertex stream and the hash of this beat's bone rows -
//   the pose it is spelled from is a cell of its own and outlives it - and after the evidence because the widget in
//   hand holds the batch it took until the next beat replaces it. The pose of one frame goes next because letting it
//   go lets go of the answer and not of the machine that gave it.
const std::array<ADroppedCell, kDroppableCellCount> &order_a_cap_drops_them() {
    static const std::array<ADroppedCell, kDroppableCellCount> table = {{
        {[](DerivedStore &store) { return store.gesture.let_it_go(); }, &DerivedStore::DroppedCells::gesture},
        {[](DerivedStore &store) { return store.profile.let_it_go(); }, &DerivedStore::DroppedCells::profile},
        {[](DerivedStore &store) { return store.let_a_max_key_frame_go(); },
         &DerivedStore::DroppedCells::max_key_frame},
        {[](DerivedStore &store) { return store.let_a_chain_plan_go(); }, &DerivedStore::DroppedCells::chain_plans},
        {[](DerivedStore &store) { return store.row_model.let_it_go(); }, &DerivedStore::DroppedCells::row_model},
        {[](DerivedStore &store) { return store.let_a_frame_go(); }, &DerivedStore::DroppedCells::frames},
        {[](DerivedStore &store) { return store.let_an_evidence_go(); }, &DerivedStore::DroppedCells::product_evidence},
        {[](DerivedStore &store) { return store.assembly.let_it_go(); }, &DerivedStore::DroppedCells::assembly},
        {[](DerivedStore &store) { return store.rig.let_it_go(); }, &DerivedStore::DroppedCells::rig},
        {[](DerivedStore &store) { return store.let_a_crossings_geometry_go(); },
         &DerivedStore::DroppedCells::crossings_geometry},
    }};
    return table;
}

}

//   The order the cells go in is the table's, and the table is in this unit beside the loop: this loop knows one thing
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
        const Model *model = edit.model_at(index);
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
