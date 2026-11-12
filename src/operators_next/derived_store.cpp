#include "operators_next/derived_store.h"

#include "io/pmx_reader.h"
#include "operators_next/the_values.h"
#include "physics/physics_profile_load.h"
#include "session/model_assets.h"
#include "session/phase_ledger.h"

#include <utility>

namespace mmdm {
namespace operators {

bool TheStateStamp::the_same_version(const TheStateStamp &other) const {
    return edit_version == other.edit_version && view == other.view && undo_depth == other.undo_depth &&
           undo_cursor == other.undo_cursor && history_cell == other.history_cell;
}

bool DerivedStore::the_state_still_answers(const TheStateStamp &now) const {
    return state.holds && state.stamp.the_same_version(now);
}

void DerivedStore::hold_the_state(const TheStateStamp &now, session::AppState snapshot) {
    state.value = std::move(snapshot);
    state.stamp = now;
    state.holds = true;
    state.changes += 1;
}

bool DerivedStore::the_rows_still_answer(const Identity &edit_version, const std::string &assets) const {
    return row_model.holds && row_model.edit_version == edit_version && row_model.assets == assets;
}

void DerivedStore::hold_the_rows(const Identity &edit_version, const std::string &assets, session::RowModel rows) {
    row_model.rows = std::move(rows);
    row_model.edit_version = edit_version;
    row_model.assets = assets;
    row_model.holds = true;
    row_model.builds += 1;
}

const session::TimelineFrameState *DerivedStore::the_frame_recorded_at(FrameIndex frame,
                                                                       const Identity &edit_version) const {
    const auto seen = frames.find(frame);
    if (seen == frames.end() || !seen->second.present || seen->second.identity.edit_version != edit_version)
        return nullptr;
    return &seen->second;
}

void DerivedStore::note_the_frame_recorded_at(FrameIndex frame, session::TimelineFrameState entry) {
    entry.present = true;
    entry.frame = frame;
    frames[frame] = std::move(entry);
}

const session::EditProductEvidence *DerivedStore::the_product_evidence_for(std::size_t model,
                                                                           const Identity &edit_version) const {
    if (model >= product_evidence.size())
        return nullptr;
    const ProductEvidenceSlot &slot = product_evidence[model];
    return slot.holds && slot.edit_version == edit_version ? &slot.evidence : nullptr;
}

void DerivedStore::note_the_product_evidence(std::size_t model, const Identity &edit_version,
                                             session::EditProductEvidence evidence) {
    if (product_evidence.size() <= model)
        product_evidence.resize(model + 1);
    ProductEvidenceSlot &slot = product_evidence[model];
    slot.evidence = std::move(evidence);
    slot.edit_version = edit_version;
    slot.holds = true;
}

bool DerivedStore::the_pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const {
    return rig.holds && rig.edit_version == edit_version && rig.frame_key == frame_key && rig.frame == frame;
}

const std::vector<ModelEvaluation> &DerivedStore::the_pose_at(const EditData &edit, const session::View &view,
                                                              FrameIndex frame) {
    bind_the_assets(edit);
    const std::string &profile_name = edit.project().session().profile;
    const int substeps = edit.project().session().substeps;
    if (rig.machine == nullptr || rig.profile != profile_name || rig.substeps != substeps) {
        const PhysicsProfile &profile = the_resolved_profile(edit);
        //   The machine this cell holds is the bones' own: no physics stepper is handed to it, so a physics driven bone
        //   stays at its animated pose. The world is a machine of its own, with its own history, and it is not this cell.
        rig.machine =
            std::make_unique<SkeletonEvaluator>(nullptr, substeps, profile_name, profile.step_seconds(substeps));
        rig.profile = profile_name;
        rig.substeps = substeps;
        rig.holds = false;
    }
    const Identity edit_version = edit.identity();
    const Identity frame_key = view.frame_key();
    if (!the_pose_stands_at(edit_version, frame_key, frame)) {
        session::PhaseTimer timer(session::Phase::EvaluationReplay);
        rig.machine->evaluate(evaluation_model_sources_of(edit, assets), rig.poses, frame, view.candidate());
        rig.edit_version = edit_version;
        rig.frame_key = frame_key;
        rig.frame = frame;
        rig.holds = true;
        rig.changes += 1;
    }
    return rig.machine->results();
}

const SkeletonEvaluator *DerivedStore::the_rig_machine() const { return rig.machine.get(); }

const IkConstraintGraph *DerivedStore::the_graph_parsed_for(const Identity &identity) const {
    for (const ParsedGraphSlot &slot : parsed_graphs) {
        if (slot.holds && slot.identity == identity)
            return &slot.graph;
    }
    return nullptr;
}

void DerivedStore::note_the_graph_parsed_for(const Identity &identity, IkConstraintGraph graph) {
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

const DerivedStore::DerivedGraphSlot *DerivedStore::the_graph_derived_from(const std::string &asset_key) const {
    for (const DerivedGraphSlot &slot : derived_graphs) {
        if (slot.holds && slot.asset_key == asset_key)
            return &slot;
    }
    return nullptr;
}

void DerivedStore::note_the_graph_derived_from(const std::string &asset_key, std::string text,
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

bool DerivedStore::the_end_still_answers(const Identity &edit_version) const {
    return timeline_end.holds && timeline_end.edit_version == edit_version;
}

void DerivedStore::hold_the_end(const Identity &edit_version, FrameIndex end) {
    timeline_end.end = end;
    timeline_end.edit_version = edit_version;
    timeline_end.holds = true;
}

namespace {

//   The ruler: a container costs its elements, a string costs its own bytes. Nothing here walks a payload it does not
//   already hold.
long long the_bytes_of_the_frames(const std::map<FrameIndex, session::TimelineFrameState> &frames) {
    long long bytes = 0;
    for (const auto &entry : frames)
        bytes +=
            static_cast<long long>(sizeof(entry.second)) + static_cast<long long>(entry.second.identity.preview.size());
    return bytes;
}

long long the_bytes_of_the_product_evidence(const std::vector<DerivedStore::ProductEvidenceSlot> &slots) {
    long long bytes = 0;
    for (const DerivedStore::ProductEvidenceSlot &slot : slots)
        bytes += static_cast<long long>(sizeof(slot)) +
                 static_cast<long long>(slot.evidence.sha256.size() + slot.evidence.problem.size());
    return bytes;
}

//   A row costs itself, the three texts it carries and the frames it names; the roots are one text each.
long long the_bytes_of_the_rows(const DerivedStore::RowModelSlot &slot) {
    long long bytes = static_cast<long long>(sizeof(slot) + slot.assets.size());
    for (const std::string &root : slot.rows.roots)
        bytes += static_cast<long long>(sizeof(std::string) + root.size());
    for (const session::Row &row : slot.rows.rows)
        bytes +=
            static_cast<long long>(sizeof(session::Row) + row.name.size() + row.kind_text.size() + row.parent.size() +
                                   row.identity.tag.size() + row.key_frames.size() * sizeof(FrameIndex));
    return bytes;
}

long long the_bytes_of_the_rig(const DerivedStore::RigSlot &rig) {
    long long bytes = static_cast<long long>(sizeof(rig)) + static_cast<long long>(rig.profile.size());
    if (rig.machine == nullptr)
        return bytes;
    for (const ModelEvaluation &row : rig.machine->results()) {
        bytes += static_cast<long long>(sizeof(row)) + static_cast<long long>(row.bones.size() * sizeof(BonePose)) +
                 static_cast<long long>(row.morph_weights.size() * sizeof(float));
    }
    return bytes;
}

}

long long DerivedStore::held_bytes() const {
    return static_cast<long long>(sizeof(*this)) + the_bytes_of_the_frames(frames) +
           the_bytes_of_the_product_evidence(product_evidence) + static_cast<long long>(profile.name.size()) +
           static_cast<long long>(state.value.pose_sha256.size() + state.value.model_order.size()) +
           the_bytes_of_the_rows(row_model) + the_bytes_of_the_rig(rig);
}

void DerivedStore::settle() {
    //   The cheapest to rebuild goes first: a resolved profile, a walk to where the timeline ends and a row model (one
    //   pass over the value and the assets its records name) are one reading's work; then a frame notebook entry and
    //   the pose table, one evaluation each; then a product, which is an encode of a motion. The state snapshot and the
    //   parsed assets stay: the first is what a later call asks for, the second has no door of its own to be dropped.
    if (held_bytes() <= budget_bytes)
        return;
    profile.holds = false;
    timeline_end.holds = false;
    if (held_bytes() <= budget_bytes)
        return;
    row_model = RowModelSlot{};
    if (held_bytes() <= budget_bytes)
        return;
    while (!frames.empty() && held_bytes() > budget_bytes)
        frames.erase(frames.begin());
    if (held_bytes() <= budget_bytes)
        return;
    for (ProductEvidenceSlot &slot : product_evidence) {
        if (held_bytes() <= budget_bytes)
            break;
        if (!slot.holds)
            continue;
        slot = ProductEvidenceSlot{};
    }
    if (held_bytes() <= budget_bytes)
        return;
    //   The pose table is one evaluation to rebuild and the machine's own account is what a reading answers, so what
    //   settling drops is the answer and not the machine that gave it.
    rig.holds = false;
}

DerivedStore &the_derived_store() {
    static DerivedStore store;
    return store;
}

void bind_the_assets(const EditData &edit) {
    DerivedStore &derived = the_derived_store();
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelValue *model = edit.model_at(index);
        if (model == nullptr || model->record().source_path().empty())
            continue;
        if (derived.assets.the_asset_parsed_for(model->record().source_path()) != nullptr)
            continue;
        AssetKey key;
        std::string problem;
        if (!asset_key_of(model->record().source_path(), &key, &problem))
            continue;
        derived.assets.asset_for(key, &problem, nullptr);
    }
}

const ModelAsset *the_asset_of(const EditData &edit, std::size_t index) {
    return asset_of_the_model(edit, the_derived_store().assets, index);
}

FrameIndex the_end_of_the_timeline(const EditData &edit) {
    DerivedStore &derived = the_derived_store();
    if (derived.the_end_still_answers(edit.identity()))
        return derived.the_held_end();
    const FrameIndex end = the_timeline_end(edit);
    derived.hold_the_end(edit.identity(), end);
    return end;
}

const PhysicsProfile &the_resolved_profile(const EditData &edit) {
    DerivedStore &derived = the_derived_store();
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
