#include "operators_next/derived_store.h"

#include "io/pmx_reader.h"
#include "physics/physics_profile_load.h"
#include "session/model_assets.h"

#include <utility>

namespace mmdm {
namespace operators {

bool TheStateStamp::the_same_version(const TheStateStamp &other) const {
    return session_generation == other.session_generation && save_point == other.save_point &&
           render_device == other.render_device && project_path == other.project_path &&
           edit_version == other.edit_version && view == other.view && undo_depth == other.undo_depth &&
           undo_cursor == other.undo_cursor && history_cell == other.history_cell &&
           frame_recorded == other.frame_recorded && frame_identity == other.frame_identity &&
           frame_pose_sha256 == other.frame_pose_sha256 && frame_physics_advanced == other.frame_physics_advanced;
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

void bind_the_assets(DerivedStore &derived, const EditData &edit) {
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

const ModelAsset *the_asset_of(const DerivedStore &derived, const EditData &edit, std::size_t index) {
    return asset_of_the_model(edit, derived.assets, index);
}

const PhysicsProfile &the_resolved_profile(DerivedStore &derived, const EditData &edit) {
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
