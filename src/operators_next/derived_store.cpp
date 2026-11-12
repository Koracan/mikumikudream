#include "operators_next/derived_store.h"

#include "io/pmx_reader.h"
#include "operators_next/the_values.h"
#include "physics/physics_profile_load.h"
#include "session/model_assets.h"

#include <array>
#include <initializer_list>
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

bool DerivedStore::the_end_still_answers(const Identity &edit_version) const {
    return timeline_end.holds && timeline_end.edit_version == edit_version;
}

void DerivedStore::hold_the_end(const Identity &edit_version, FrameIndex end) {
    timeline_end.end = end;
    timeline_end.edit_version = edit_version;
    timeline_end.holds = true;
}

namespace {

//   The ruler: a container costs its elements, a string its own bytes, an identity the bytes it is, and a cell that
//   holds nothing costs nothing. The struct a cell is declared with is not in the account: those bytes are the shape of
//   the thing that keeps the store, not the store's cost. Nothing here walks a payload it does not already hold.
long long the_bytes_of_the_frames(const std::map<FrameIndex, session::TimelineFrameState> &frames) {
    long long bytes = 0;
    for (const auto &entry : frames)
        bytes += static_cast<long long>(sizeof(entry.second)) +
                 static_cast<long long>(entry.second.identity.preview.size() + entry.second.pose_sha256.size());
    return bytes;
}

long long the_bytes_of_the_product_evidence(const std::vector<DerivedStore::ProductEvidenceSlot> &slots) {
    long long bytes = 0;
    for (const DerivedStore::ProductEvidenceSlot &slot : slots) {
        if (!slot.holds)
            continue;
        bytes += static_cast<long long>(sizeof(slot)) +
                 static_cast<long long>(slot.evidence.sha256.size() + slot.evidence.problem.size());
    }
    return bytes;
}

long long the_bytes_of_the_profile(const DerivedStore::ProfileSlot &slot) {
    if (!slot.holds)
        return 0;
    return static_cast<long long>(slot.name.size() + slot.profile.schema.size() + slot.profile.name.size() +
                                  slot.profile.version.size() + slot.profile.source_path.size() +
                                  slot.profile.allowed_substeps.size() * sizeof(int));
}

long long the_bytes_of_the_end(const DerivedStore::TimelineEndSlot &slot) {
    return slot.holds ? static_cast<long long>(sizeof(Identity) + sizeof(FrameIndex)) : 0;
}

long long the_bytes_of_the_texts(std::initializer_list<const std::string *> texts) {
    long long bytes = 0;
    for (const std::string *text : texts)
        bytes += static_cast<long long>(text->size());
    return bytes;
}

long long the_bytes_of_the_text_lists(std::initializer_list<const std::vector<std::string> *> lists) {
    long long bytes = 0;
    for (const std::vector<std::string> *list : lists) {
        bytes += static_cast<long long>(list->size() * sizeof(std::string));
        for (const std::string &text : *list)
            bytes += static_cast<long long>(text.size());
    }
    return bytes;
}

//   The state snapshot is the answer of one reading, so its cost is every cell that answer carries and not the two a
//   reader happens to ask for.
long long the_bytes_of_the_state(const DerivedStore::StateSnapshot &slot) {
    if (!slot.holds)
        return 0;
    const session::AppState &state = slot.value;
    long long bytes = 0;
    bytes += the_bytes_of_the_texts({&state.model_path, &state.motion_path, &state.model_name, &state.model_identity,
                                     &state.model_reference, &state.edit_identity, &state.history_cell_identity,
                                     &state.selected_bone_name, &state.selected_morph, &state.selected_controller,
                                     &state.project_path, &state.profile, &state.profile_origin, &state.pose_sha256,
                                     &state.preview, &state.render_device});
    bytes += the_bytes_of_the_text_lists({&state.model_order, &state.selected_bones, &state.selected_morphs,
                                          &state.gesture_bones, &state.gesture_morphs});
    bytes += static_cast<long long>(state.selected_bone_indices.size() * sizeof(int));
    bytes += static_cast<long long>(state.selected_morph_indices.size() * sizeof(int));
    return bytes;
}

//   A row model costs the assets cell it was spelled from and the three texts each row carries; the roots are one text
//   each.
long long the_bytes_of_the_rows(const DerivedStore::RowModelSlot &slot) {
    if (!slot.holds)
        return 0;
    long long bytes = static_cast<long long>(slot.assets.size());
    bytes += static_cast<long long>(slot.rows.roots.size() * sizeof(std::string));
    for (const std::string &root : slot.rows.roots)
        bytes += static_cast<long long>(root.size());
    for (const session::Row &row : slot.rows.rows)
        bytes += static_cast<long long>(sizeof(session::Row) + row.name.size() + row.kind_text.size() +
                                        row.parent.size() + row.identity.tag.size() +
                                        row.key_frames.size() * sizeof(FrameIndex));
    return bytes;
}

}

std::array<DerivedStore::CellAccount, kDerivedCellCount> DerivedStore::the_account() const {
    return {
        {CellAccount{"profile", the_bytes_of_the_profile(profile), dropped.profile},
         CellAccount{"timeline_end", the_bytes_of_the_end(timeline_end), dropped.timeline_end},
         CellAccount{"row_model", the_bytes_of_the_rows(row_model), dropped.row_model},
         CellAccount{"frames", the_bytes_of_the_frames(frames), dropped.frames},
         CellAccount{"product_evidence", the_bytes_of_the_product_evidence(product_evidence), dropped.product_evidence},
         CellAccount{"state", the_bytes_of_the_state(state), 0}}};
}

long long DerivedStore::held_bytes() const {
    long long bytes = 0;
    for (const CellAccount &cell : the_account())
        bytes += cell.bytes;
    return bytes;
}

void DerivedStore::settle() {
    //   The cheapest to rebuild goes first: a resolved profile, a walk to where the timeline ends, or a row model (one
    //   pass over the value and the assets its records name) is one reading's work, a frame notebook entry is an
    //   evaluation, and a product is an encode of a motion.
    if (held_bytes() <= budget_bytes)
        return;
    if (profile.holds) {
        profile = ProfileSlot{};
        dropped.profile += 1;
    }
    if (timeline_end.holds) {
        timeline_end = TimelineEndSlot{};
        dropped.timeline_end += 1;
    }
    if (held_bytes() <= budget_bytes)
        return;
    if (row_model.holds) {
        row_model = RowModelSlot{};
        dropped.row_model += 1;
    }
    if (held_bytes() <= budget_bytes)
        return;
    while (!frames.empty() && held_bytes() > budget_bytes) {
        frames.erase(frames.begin());
        dropped.frames += 1;
    }
    if (held_bytes() <= budget_bytes)
        return;
    for (ProductEvidenceSlot &slot : product_evidence) {
        if (held_bytes() <= budget_bytes)
            break;
        if (!slot.holds)
            continue;
        slot = ProductEvidenceSlot{};
        dropped.product_evidence += 1;
    }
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
