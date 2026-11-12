#pragma once

#include "core/merkle.h"
#include "core/physics_profile.h"
#include "session/app_state.h"
#include "session/asset_cache.h"
#include "session/edit_seam.h"
#include "session/frame_cells.h"

#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The cells the state answer is computed from, one per owner. Every cell the answer reads is named here, so "does
//   this snapshot still answer" is one comparison and never a second counter.
struct TheStateStamp {
    //   The host's cells.
    long long session_generation = 0;
    Identity save_point;
    std::string render_device;
    std::string project_path;
    //   The three values, each named by its own identity: every cell of theirs the answer reads is under one of these.
    Identity edit_version;
    Identity view;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    Identity history_cell;
    //   The frame the answer stands on as the notebook answered it: whether that frame was ever reached, under which
    //   version, and the two cells the answer reads off it.
    bool frame_recorded = false;
    std::string frame_identity;
    std::string frame_pose_sha256;
    bool frame_physics_advanced = false;

    bool the_same_version(const TheStateStamp &other) const;
};

//   The derived store: what is computed from the three values and is not one of them, one copy, held by the host.
//   Every slot names the cells it was computed from, so a slot that still answers is one comparison.
struct DerivedStore {
    //   The state: the answer, the stamp it was computed from, and how many times this slot computed it.
    struct StateSnapshot {
        session::AppState value;
        TheStateStamp stamp;
        bool holds = false;
        long long changes = 0;
    };
    //   A model's product evidence: the product is a function of that model's motion and its asset, so the value it
    //   was encoded from is its whole key.
    struct ProductEvidenceSlot {
        Identity edit_version;
        session::EditProductEvidence evidence;
        bool holds = false;
    };
    //   The physics profile the document's own name resolves to.
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;
    };

    //   The assets this value's records name. The cache's own key is the file on disk, not a value's identity.
    session::ParsedAssetCache assets;
    //   One entry per frame this session reached: the version it was reached under and the two cells a reader asks of
    //   a frame. A frame nobody reached is not here.
    std::map<FrameIndex, session::TimelineFrameState> frames;
    //   One slot per model, in scene order.
    std::vector<ProductEvidenceSlot> product_evidence;
    ProfileSlot profile;

    StateSnapshot state;

    bool the_state_still_answers(const TheStateStamp &now) const;
    void hold_the_state(const TheStateStamp &now, session::AppState snapshot);
    const session::AppState &the_held_state() const { return state.value; }

    const session::TimelineFrameState *the_frame_recorded_at(FrameIndex frame, const Identity &edit_version) const;
    void note_the_frame_recorded_at(FrameIndex frame, session::TimelineFrameState entry);

    const session::EditProductEvidence *the_product_evidence_for(std::size_t model, const Identity &edit_version) const;
    void note_the_product_evidence(std::size_t model, const Identity &edit_version,
                                   session::EditProductEvidence evidence);
};

//   Every asset this value's model records name, bound into the store's one cache: a record's source path is the one
//   naming of "which file this model came from", and the cache is the one place that path becomes a parsed asset.
void bind_the_assets(DerivedStore &derived, const EditData &edit);
//   The asset one position stands for: null when its record names no file this session could parse.
const ModelAsset *the_asset_of(const DerivedStore &derived, const EditData &edit, std::size_t index);
//   The physics profile the document's own cell names, resolved once per name it spells.
const PhysicsProfile &the_resolved_profile(DerivedStore &derived, const EditData &edit);

}
}
