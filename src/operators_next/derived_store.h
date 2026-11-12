#pragma once

#include "core/merkle.h"
#include "core/physics_profile.h"
#include "session/app_state.h"
#include "session/asset_cache.h"
#include "session/edit_seam.h"
#include "session/frame_cells.h"
#include "session/row_model.h"

#include <array>
#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The cells the state answer is computed from, one per owner: the three values' own identities and the cells of the
//   history it reads. Nothing a host or a machine holds is in here, so "does this snapshot still answer" is one
//   comparison of identities and never a second counter.
struct TheStateStamp {
    Identity edit_version;
    Identity view;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    Identity history_cell;

    bool the_same_version(const TheStateStamp &other) const;
};

//   The ceiling the store settles to once a scope closes: not a promise about how fast anything is, only a bound on
//   what one long edit may keep alive. It is this layer's cell; the reading that moves it arrives with the store's own
//   account.
constexpr long long kDefaultDerivedBudgetBytes = 256LL * 1024 * 1024;

//   How many cells the account names: one row per cell a reader may ask about.
constexpr std::size_t kDerivedCellCount = 6;

//   The derived store: what is computed from the three values and is not one of them, one copy, held by this layer.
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
    //   The row model: the panel's rows, and the two cells they were spelled from. The value's identity carries every
    //   edit the rows are spelled from; the assets cell carries the files those rows' names came out of. A row model
    //   answers while both stand where they stood.
    struct RowModelSlot {
        Identity edit_version;
        std::string assets;
        session::RowModel rows;
        bool holds = false;
        //   How many times this slot spelled the rows: a hit does not move it.
        long long builds = 0;
    };
    //   The physics profile the document's own name resolves to.
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;
    };
    //   Where the timeline ends: a walk over the keys of every motion and the camera track, so the edit data the walk
    //   was made on is the whole of its key.
    struct TimelineEndSlot {
        Identity edit_version;
        FrameIndex end = 0;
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
    TimelineEndSlot timeline_end;
    RowModelSlot row_model;

    StateSnapshot state;

    bool the_state_still_answers(const TheStateStamp &now) const;
    void hold_the_state(const TheStateStamp &now, session::AppState snapshot);
    const session::AppState &the_held_state() const { return state.value; }

    //   Whether the rows this store holds were spelled from that value and those files, and the one door that puts a
    //   freshly spelled row model in.
    bool the_rows_still_answer(const Identity &edit_version, const std::string &assets) const;
    void hold_the_rows(const Identity &edit_version, const std::string &assets, session::RowModel rows);

    const session::TimelineFrameState *the_frame_recorded_at(FrameIndex frame, const Identity &edit_version) const;
    void note_the_frame_recorded_at(FrameIndex frame, session::TimelineFrameState entry);

    const session::EditProductEvidence *the_product_evidence_for(std::size_t model, const Identity &edit_version) const;
    void note_the_product_evidence(std::size_t model, const Identity &edit_version,
                                   session::EditProductEvidence evidence);

    bool the_end_still_answers(const Identity &edit_version) const;
    void hold_the_end(const Identity &edit_version, FrameIndex end);
    FrameIndex the_held_end() const { return timeline_end.end; }

    //   What a cap has dropped so far, one counter per cell: the price a settle charged, which no answer of the three
    //   values can say.
    struct DroppedCells {
        long long profile = 0;
        long long timeline_end = 0;
        long long row_model = 0;
        long long frames = 0;
        long long product_evidence = 0;
    };
    //   One cell of the account: the name a reader sees, the bytes it holds right now, and how many times a settle
    //   dropped it.
    struct CellAccount {
        const char *name;
        long long bytes;
        long long dropped;
    };

    //   The account, one row per cell in the order a settle drops them. The ruler lives here, so "what does this store
    //   cost" and "what does a cap drop first" are read off the same six rows. The parsed assets are the asset cache's
    //   own account (session::asset_bytes) and are not one of these rows: they have no door to be dropped through.
    std::array<CellAccount, kDerivedCellCount> the_account() const;
    //   The bytes the cells hold, summed off the account: a container costs its elements, a string its own bytes, and a
    //   cell that holds nothing costs nothing.
    long long held_bytes() const;
    //   Settle the store to its budget: while it holds more than budget_bytes, drop whole cells, the cheapest to
    //   rebuild first. The state snapshot and the parsed assets stay: the first is what a later call asks for, the
    //   second has no door of its own to be dropped through.
    void settle();

    long long budget_bytes = kDefaultDerivedBudgetBytes;
    DroppedCells dropped;
};

//   The one instance: the store lives in this layer, one per process, and an implementation takes it here instead of
//   carrying it as a parameter.
DerivedStore &the_derived_store();

//   Every asset this value's model records name, bound into the store's one cache: a record's source path is the one
//   naming of "which file this model came from", and the cache is the one place that path becomes a parsed asset.
void bind_the_assets(const EditData &edit);
//   The asset one position stands for: null when its record names no file this session could parse.
const ModelAsset *the_asset_of(const EditData &edit, std::size_t index);
//   The physics profile the document's own cell names, resolved once per name it spells.
const PhysicsProfile &the_resolved_profile(const EditData &edit);
//   Where the timeline ends, walked from the value the store holds no answer for: the walk reads the keys of every
//   motion, the camera track, the start frame and the pin, so the edit data is the whole of its key.
FrameIndex the_end_of_the_timeline(const EditData &edit);

}
}
