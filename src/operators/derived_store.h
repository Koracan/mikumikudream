#pragma once

#include "core/merkle.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/display_options.h"
#include "core/viewport_site.h"
#include "eval/crossings_kernel.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/skeleton_evaluator.h"
#include "eval/world_walk.h"
#include "session/app_state.h"
#include "session/asset_cache.h"
#include "operators/frame_cells.h"
#include "operators/pose_table.h"
#include "session/row_model.h"
#include "session/view.h"
#include "operators/reading_text.h"
#include "operators/viewport_scene.h"
#include "operators/world_key.h"

#include <array>
#include <cstddef>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The product one model's motion encodes to right now: the bytes, their digest, and how many keys of each kind the
//   file it wrote carries. It is the value the evidence reading answers and the store keeps, so it lives with the cell
//   that holds it.
struct EditProductEvidence {
    bool ok = false;
    std::size_t bytes = 0;
    std::string sha256;
    //   产物里那几样键各几条（读的是写出去的那一份文件）。
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys = 0;
    std::string problem;
};

//   The cells the state answer is computed from, one per owner: the three values' own identities and the checkpoint of
//   the history it reads. Nothing a host or a machine holds is in here, so "does this snapshot still answer" is one
//   comparison of identities and never a second counter.
struct StateStamp {
    Identity edit_version;
    Identity view;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    Identity history_checkpoint;

    bool same_version(const StateStamp &other) const;
};

//   The ceiling the store settles to once a scope closes: not a promise about how fast anything is, only a bound on
//   what one long edit may keep alive. It is this layer's cell; the reading that moves it arrives with the store's own
//   account.
constexpr long long kDefaultDerivedBudgetBytes = 1024LL * 1024 * 1024;

//   The cells a cap may drop, and the cells the account names: the droppable ones and the three cells a cap keeps - the
//   state snapshot a later call asks for, the world, whose rebuild is the most expensive thing this store holds, and
//   the batch a beat assembled that nobody has drawn yet.
constexpr std::size_t kDroppableCellCount = 11;
constexpr std::size_t kDerivedCellCount = kDroppableCellCount + 3;

//   The ruler every cell reports itself with: a container costs its elements at their own size plus the bytes they
//   point at, a lone cell costs what it carries, and a cell that holds nothing costs nothing. The struct a lone cell is
//   declared with is not in the account: those bytes are the shape of the thing that keeps the store, not its cost.
inline long long bytes_of_texts(const std::vector<std::string> &texts) {
    long long bytes = static_cast<long long>(texts.size() * sizeof(std::string));
    for (const std::string &text : texts)
        bytes += static_cast<long long>(text.size());
    return bytes;
}

inline long long bytes_of_model_rows(const std::vector<session::ModelRow> &rows) {
    long long bytes = static_cast<long long>(rows.size() * sizeof(session::ModelRow));
    for (const session::ModelRow &row : rows)
        bytes += static_cast<long long>(row.identity.size() + row.name.size() + row.master_bone.size());
    return bytes;
}

//   One asset's surface: the per-bone triangles and the two trees over them, the vertices they file, the hierarchy they
//   hang in, and the still mesh every frame's skin is laid from.
inline long long bytes_of_a_crossings_geometry(const CrossingsGeometry &geometry) { return geometry.bytes; }

//   A chain plan: per derived constraint the texts it names, per generated chain the names it recognized and the two
//   controllers it plans, and the tracks and constraints that came with them.
inline long long bytes_of_a_chain_plan(const IkChainPlan &plan) {
    long long bytes = 0;
    for (const IkConstraint &constraint : plan.derived) {
        bytes += static_cast<long long>(constraint.name.size() + constraint.end_name.size() +
                                        constraint.goal_bone_name.size() + constraint.goal_controller.size() +
                                        constraint.pole_controller.size());
        for (const IkConstraintLink &link : constraint.links)
            bytes += static_cast<long long>(link.bone_name.size());
    }
    for (const GeneratedArmChain &chain : plan.generated.chains) {
        bytes +=
            static_cast<long long>(sizeof(chain.side) + chain.arm_name.size() + chain.elbow_name.size() +
                                   chain.wrist_name.size() + chain.parent_bone.size() + chain.constraint_name.size() +
                                   chain.goal_controller.size() + chain.pole_controller.size() + chain.refusal.size());
        bytes += bytes_of_texts(chain.twist_names);
    }
    for (const IkConstraint &constraint : plan.generated.constraints) {
        bytes += static_cast<long long>(constraint.name.size() + constraint.end_name.size() +
                                        constraint.goal_bone_name.size() + constraint.goal_controller.size() +
                                        constraint.pole_controller.size());
        for (const IkConstraintLink &link : constraint.links)
            bytes += static_cast<long long>(link.bone_name.size());
    }
    for (const IkChainCovered &row : plan.covered) {
        bytes += static_cast<long long>(row.constraint.size()) +
                 static_cast<long long>(row.bones.size() * sizeof(BoneIndex));
    }
    bytes += bytes_of_texts(plan.overlaps);
    return bytes;
}

//   The batch one beat assembled: the scene it spelled, the display switches it carries, the handle wires over the
//   selection, the key those bytes are and the canvas they were laid out for. The front end that draws takes it away,
//   so a cell that still holds one is a batch nobody has drawn - and that is why a cap never drops it.
struct BeatBatchSlot {
    bool holds = false;
    std::string key;
    ViewportSite site;
    session::ViewportScene scene;
    cpu_render::DisplayOptions display;
    std::vector<HandleWire> handles;

    long long bytes() const;
};

//   The derived store: what is computed from the three values and is not one of them, one copy, held by this layer.
//   Every slot names the cells it was computed from, so a slot that still answers is one comparison. Every slot also
//   reports the bytes it holds and, when a cap may drop it, the one door that lets it go.
struct DerivedStore {
    //   The state: the answer, the stamp it was computed from, and how many times this slot computed it.
    struct StateSnapshot {
        values::AppState value;
        StateStamp stamp;
        bool holds = false;
        long long changes = 0;

        long long bytes() const;
    };
    //   A model's product evidence: the product is a function of that model's motion and its asset, so the value it
    //   was encoded from is its whole key.
    struct ProductEvidenceSlot {
        Identity edit_version;
        EditProductEvidence evidence;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The row model: the panel's rows, and the two cells they were spelled from. The value's identity carries every
    //   edit the rows are spelled from; the assets cell carries the files those rows' names came out of. A row model
    //   answers while both stand where they stood.
    struct RowModelSlot {
        Identity edit_version;
        std::string assets;
        values::RowModel rows;
        bool holds = false;
        //   How many times this slot spelled the rows: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   The physics profile the edit data's own name resolves to.
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The rig: the pose of one frame and the machine that computes it. Its key is the value, the view's frame key
    //   and the frame, so "does the resident pose answer this frame" is one comparison and never a second counter.
    //   The machine is built from the edit data's own profile cells: a switch of those is another machine.
    struct RigSlot {
        Identity edit_version;
        Identity frame_key;
        FrameIndex frame = -1;
        bool holds = false;
        long long changes = 0;
        std::string profile;
        int substeps = 1;
        std::unique_ptr<SkeletonEvaluator> machine;
        PoseSet poses;
        //   Whether the pose in hand is the one the controller half wrote. The half is the last step of the evaluation
        //   that made this pose, so a trip that derives that pose again (the physics write-back) clears this bit and the
        //   next read runs the half once more.
        bool solved = false;

        long long bytes() const;
        //   Letting this answer go is not letting the machine go: the machine is the bones' own, and the next read hands
        //   it the same buffers a cap cannot take away.
        bool let_it_go();
    };
    //   The chains one asset carries: the half its own PMX IK derives and the arm chains this tool plans for it. Its
    //   key is the asset's file identity, because both halves are a function of that skeleton and of nothing else.
    struct ChainPlanSlot {
        std::string asset_key;
        std::shared_ptr<const IkChainPlan> plan;
        bool holds = false;
        //   How many times this slot planned those chains: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   One asset's surface, as the crossing reads it: which bone owns which vertex and which triangle, and one tree of
    //   triangles per bone. Its key is the asset's file identity, because every part of it is read off that asset and
    //   nothing else, so two models of one file share one surface and no pose or candidate is part of the key.
    struct CrossingsSlot {
        std::string asset_key;
        std::shared_ptr<const CrossingsGeometry> geometry;
        bool holds = false;
        //   How many times this slot built that surface: a hit does not move it.
        long long builds = 0;

        long long bytes() const;
        bool let_it_go();
    };
    //   Where one leaf's keys reach: the last frame of a motion's four track lists, or of the camera track, memoised
    //   by the identity of that leaf. A key written into another model leaves this cell alone, and the cell is a
    //   last-frame query per track rather than a walk over the keys.
    struct MaxKeyFrameSlot {
        Identity leaf;
        FrameIndex frame = 0;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The world: the machine that steps it, the key it was built on, the rule it was walked by, and its own account.
    //   Its key is the physics inputs the edit data names together with the evaluation projected on the physical bone
    //   set, so "does this world answer this value" is one comparison of two values and never a record of what was
    //   written when. The stepper is the machine and outlives the world it built: the number it counts its builds with
    //   is the world's whole life, not one build.
    struct WorldSlot {
        std::unique_ptr<PhysicsStepper> stepper;
        values::WorldKey built_on;
        bool walked_from_start_frame = false;
        //   Which rule the pre-roll and the snapshot ring on the stepper were last set for: the export rule seeds the
        //   world, the real-time one carries what it has, and a world still seeded for the other rule is not the world a
        //   read asks for.
        bool seeded_from_start_frame = false;
        //   The frame the write-back settled and the rows it wrote there. A pose this store computes again for that
        //   frame is folded onto those rows, so a reader of the pose reads the settled one and never the animation one.
        //   They go with the world: a world built again or thrown away has settled nothing.
        FrameIndex settled_frame = -1;
        //   One row per bone a rigid body drove, carrying the pose it settled on and the frame's own pose it was written
        //   from: that is what lets a pose computed again carry the settled one along with it.
        std::vector<WorldWrittenRow> written_back;
        //   How many substeps this store's world has taken over its whole life, plus one per world it built: a number
        //   that only grows. The stepper's own step count belongs to the world in hand and starts over with a build, so
        //   it cannot say "the world moved" across one.
        long long moves = 0;
        //   The account of the world this cell holds: whether the last read was a hit, and what the reads cost.
        bool hit = false;
        long long snapshot_restores = 0;
        long long replayed_frames = 0;
        long long substeps = 0;
        double elapsed_ms = 0.0;

        long long bytes() const;
        //   What the write-back just wrote into the channel, taken as this world's answer for that frame.
        void hold_write_back(const std::vector<WorldWrittenRow> &rows, FrameIndex frame);
        //   The rows go with the world: a world built again, thrown away or stepped past that frame has no settled pose.
        void let_write_back_go();
    };
    //   The gesture step: what one pointer position of a held drag computes - the candidate pose that step holds and
    //   every cell the gesture takes from it. Its key is the gesture's own stable inputs (the drag request, the bones it
    //   grabbed, the frame and the pointer), never the view's identity: the step writes the view, so the identity it
    //   would be keyed by has already moved when a replay of the same pointer position asks again.
    struct GestureSlot {
        Identity edit_version;
        Identity drag;
        FrameIndex frame = -1;
        bool holds = false;
        //   Whether the last step asked was answered from this cell instead of computed.
        bool hit = false;
        long long builds = 0;
        long long hits = 0;
        session::GizmoGesture step;

        long long bytes() const;
        bool let_it_go();
    };

    //   The assets this value's records name. The cache's own key is the file on disk, not a value's identity.
    values::ParsedAssetCache assets;
    //   One entry per frame this session reached: the version it was reached under and the two cells a reader asks of
    //   a frame. A frame nobody reached is not here.
    std::map<FrameIndex, values::TimelineFrameState> frames;
    //   One slot per model, in scene order.
    std::vector<ProductEvidenceSlot> product_evidence;
    ProfileSlot profile;
    //   One slot per model, in scene order, and one for the scene's camera track: the two kinds of leaf the last frame
    //   a key stands on is read from.
    std::vector<MaxKeyFrameSlot> model_max_key_frames;
    MaxKeyFrameSlot camera_max_key_frame;
    RowModelSlot row_model;

    StateSnapshot state;
    RigSlot rig;
    //   The pose table stands beside the two of them and not inside either: it answers a whole range of frames, the rig
    //   answers one, and a cap may drop it without the machine that posed the frames going with it.
    PoseTableSlot pose_table;
    WorldSlot world;
    //   The viewport assembly: the batch this value at this view last assembled, resident - the vertex streams the
    //   widget may be holding, the asset geometry the batch points at, and the record of which instances the last beat
    //   wrote. It is not an answer keyed by a value: the batch a frame assembles is compared to the one the widget
    //   holds against the pose's own identity and this instance's version, the asset geometry is keyed by the asset
    //   file, and the model numbers it maps its pools by are one project's (another edit data clears it).
    session::ViewportAssembly assembly;
    //   The batch the last beat assembled and the drawing layer has not taken: one cell, because a beat hands over one
    //   picture at a time.
    BeatBatchSlot beat_batch;
    GestureSlot gesture;
    std::vector<ChainPlanSlot> chain_plans;
    std::vector<CrossingsSlot> crossings_geometry;

    long long bytes_of_frames() const;
    bool let_a_frame_go();
    long long bytes_of_product_evidence() const;
    bool let_an_evidence_go();
    long long bytes_of_chain_plans() const;
    bool let_a_chain_plan_go();
    long long bytes_of_crossings_geometry() const;
    long long builds_of_crossings_geometry() const;
    bool let_a_crossings_geometry_go();

    bool state_still_answers(const StateStamp &now) const;
    void hold_state(const StateStamp &now, values::AppState snapshot);
    const values::AppState &held_state() const { return state.value; }

    //   Whether the rows this store holds were spelled from that value and those files, and the one door that puts a
    //   freshly spelled row model in.
    bool rows_still_answer(const Identity &edit_version, const std::string &assets) const;
    void hold_rows(const Identity &edit_version, const std::string &assets, values::RowModel rows);

    const values::TimelineFrameState *frame_recorded_at(FrameIndex frame, const Identity &edit_version) const;

    const EditProductEvidence *product_evidence_for(std::size_t model, const Identity &edit_version) const;
    void note_product_evidence(std::size_t model, const Identity &edit_version, EditProductEvidence evidence);

    //   Whether the resident pose answers this value at this frame: the three cells that decide it, and nothing else.
    bool pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const;
    //   The pose in hand stops being an answer to anything: a machine that was replaced no longer posed it, and a world
    //   a writer threw away had already written its bodies into it, so the next reader has to pose the frame again.
    void the_pose_no_longer_stands();
    //   The pose of one frame, one row per model: computed when the key moved, handed back otherwise. The controller
    //   half runs on that pose before it is handed back, so what a reader takes is the solved one.
    const std::vector<ModelEvaluation> &pose_at(const EditData &edit, const session::View &view, FrameIndex frame);
    //   One of this model's own chains solved on the pose this frame hands out, towards a world point of the caller's own:
    //   the machine that posed the frame runs it and puts the chain back, so the pose this store hands out next is the one
    //   it handed out before the call and nothing of the frame moves.
    IkTrialSolve trial_solve_chain(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                                   BoneIndex ik_bone, const Vec3 &goal);
    //   The trip after a physics write-back derives the pose of the frame again from the motion it sampled: what the
    //   controller half wrote is not in that pose, so the next read has to run the half again.
    void pose_was_derived_again() { rig.solved = false; }
    //   What the controller half read the last time it ran on the resident pose: its own account, and how many times it
    //   has run. Both are the machine's: the half is one of its steps.
    const IkApplyReadings &ik_half() const;
    long long ik_half_runs() const;
    //   The half run again on the pose in hand, for a trip that derived that pose after the evaluation that solved it;
    //   the solved rows are published to the channel the world reads before this returns.
    void solve_controller_half(const EditData &edit, const session::View &view, FrameIndex frame);
    //   The machine that computed it: its own account is what the model usage reading answers, and null says no pose
    //   has been asked for yet (there is no account then, and nothing here invents one).
    const SkeletonEvaluator *rig_machine() const;

    //   The chains this store holds for one asset, and the one door that puts a freshly planned set in.
    const ChainPlanSlot *chain_plan_for(const std::string &asset_key) const;
    void note_chain_plan(const std::string &asset_key, std::shared_ptr<const IkChainPlan> plan);

    //   The surface this store holds for one asset, and the one door that puts a freshly built one in.
    const CrossingsSlot *crossings_for(const std::string &asset_key) const;
    void note_crossings_geometry(const std::string &asset_key, std::shared_ptr<const CrossingsGeometry> geometry);

    //   Whether this gesture step still answers that value at that frame with those drag inputs, and the two doors that
    //   put a computed step in or count a replay of one.
    bool gesture_step_answers(const Identity &edit_version, const Identity &drag, FrameIndex frame) const;
    const session::GizmoGesture *held_gesture_step() const;
    void hold_gesture_step(const Identity &edit_version, const Identity &drag, FrameIndex frame,
                           session::GizmoGesture step);
    void note_gesture_step_hit();

    //   One leaf's last key frame: the cell answers while that leaf's identity stands, and a read of the leaf is a
    //   last-frame query per track.
    FrameIndex max_key_frame_of_a_motion(std::size_t model, const MotionValue &motion);
    FrameIndex max_key_frame_of_camera(const PersistentKeyMap<CameraKeyframe> &keys);
    long long bytes_of_max_key_frames() const;
    bool let_a_max_key_frame_go();

    //   What a cap has dropped so far, one counter per cell: the price a settle charged, which no answer of the three
    //   values can say.
    struct DroppedCells {
        long long profile = 0;
        long long max_key_frame = 0;
        long long chain_plans = 0;
        long long crossings_geometry = 0;
        long long row_model = 0;
        long long frames = 0;
        long long product_evidence = 0;
        long long rig = 0;
        long long pose_table = 0;
        long long world = 0;
        long long gesture = 0;
        long long assembly = 0;
    };
    //   One row of the account: the name a reader sees, the bytes the cell holds right now, and how many times a cap
    //   dropped it.
    struct CellAccount {
        const char *name;
        long long bytes;
        long long dropped;
    };
    //   The store's own account: one row per cell, the droppable ones in the order a cap drops them and the two cells a
    //   cap keeps last, plus the sum of the rows. Parsing this fills nothing and drops nothing.
    struct Account {
        std::array<CellAccount, kDerivedCellCount> cells;
        long long total() const;
    };
    Account account() const;
    //   The bytes the cells hold: the account's own sum, so a cell is counted in one place only.
    long long held_bytes() const { return account().total(); }

    //   One cell a cap may drop: the one door that lets a unit of it go, and the counter a drop is counted on. A slot
    //   that holds one answer answers true once and false after that; a notebook lets one entry go per call. So the
    //   ladder a settle used to be is a loop over one table.
    struct ADroppedCell {
        bool (*let_one_go)(DerivedStore &);
        long long DroppedCells::*dropped;
    };
    //   The order a cap drops cells in, the cheapest to rebuild first. This table is the only place that order is
    //   written: a gesture step is one drag and one candidate, a name resolves in one lookup, a leaf's last key
    //   frame is one last-frame query per track, the chains of one asset are one derive pass plus one arm plan over
    //   the same skeleton, a row model is one pass over the value and the files its records name, a frame notebook entry
    //   and the pose of one frame are one evaluation each, and a product is an encode of a motion. The assembly goes before that pose
    //   because letting it go costs one write of each instance's vertex stream and the hash of this beat's bone rows -
    //   the pose it is spelled from is a cell of its own and outlives it - and after the evidence because the widget in
    //   hand holds the batch it took until the next beat replaces it. The pose of one frame goes next because letting it
    //   go lets go of the answer and not of the machine that gave it. One asset's surface goes before the pose table
    //   because rebuilding it is one pass over that asset's triangles: cheaper than a walk of the world, and not free.
    //   The pose table goes last because walking it again is one walk of the world, and every cell before it is cheaper to
    //   rebuild than that. Two cells are not in this
    //   table at all. The state snapshot is what a later call asks for. The world is not either: rebuilding it is the
    //   most expensive thing this store holds - every body, every snapshot and every frame between the seed and where
    //   the session stands - so a cap never takes it away. The parsed assets are not here for a third reason: they have
    //   no door of their own.
    static const std::array<ADroppedCell, kDroppableCellCount> &order_a_cap_drops_them();

    //   Settle the store to its budget: while it holds more than budget_bytes, walk that table and let cells go.
    void settle();

    long long budget_bytes = kDefaultDerivedBudgetBytes;
    DroppedCells dropped;
};

inline long long DerivedStore::StateSnapshot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = 0;
    for (const std::string *text :
         {&value.model_path, &value.model_name, &value.model_identity, &value.model_reference, &value.edit_identity,
          &value.history_checkpoint_identity, &value.selected_bone_name, &value.selected_morph,
          &value.selected_controller, &value.project_path, &value.profile, &value.profile_origin, &value.preroll_seed,
          &value.pose_sha256, &value.preview, &value.render_device})
        bytes += static_cast<long long>(text->size());
    bytes += bytes_of_model_rows(value.models) + bytes_of_texts(value.selected_bones) +
             bytes_of_texts(value.selected_morphs) + bytes_of_texts(value.gesture_bones) +
             bytes_of_texts(value.gesture_morphs);
    bytes += static_cast<long long>((value.selected_bone_indices.size() + value.selected_morph_indices.size()) *
                                    sizeof(int));
    return bytes;
}

inline long long DerivedStore::ProductEvidenceSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(sizeof(*this) + evidence.sha256.size() + evidence.problem.size());
}

inline bool DerivedStore::ProductEvidenceSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ProductEvidenceSlot{};
    return true;
}

inline long long DerivedStore::RowModelSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(assets.size());
    for (const values::Row &row : rows.rows)
        bytes +=
            static_cast<long long>(sizeof(values::Row) + row.name.size() + row.key_frames.size() * sizeof(FrameIndex));
    bytes += static_cast<long long>(rows.at_row.size()) *
             static_cast<long long>(sizeof(values::RowIdentity) + sizeof(int) + 2 * sizeof(void *));
    return bytes;
}

inline bool DerivedStore::RowModelSlot::let_it_go() {
    if (!holds)
        return false;
    *this = RowModelSlot{};
    return true;
}

inline long long DerivedStore::ProfileSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(name.size() + profile.name.size() + profile.source_path.size() +
                                  profile.allowed_substeps.size() * sizeof(int));
}

inline bool DerivedStore::ProfileSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ProfileSlot{};
    return true;
}

inline long long DerivedStore::RigSlot::bytes() const {
    long long bytes = static_cast<long long>(profile.size());
    if (machine != nullptr) {
        bytes += bytes_of_ik_readings(machine->ik_half());
        for (const ModelEvaluation &row : machine->results())
            bytes += static_cast<long long>(sizeof(row) + row.bones.size() * sizeof(BonePose) +
                                            row.morph_weights.size() * sizeof(float) +
                                            (row.skinned_positions.size() + row.skinned_normals.size()) * sizeof(Vec3));
    }
    for (std::size_t model = 0; model < poses.size(); model++) {
        const PoseChannel &channel = poses.at(model);
        bytes += static_cast<long long>(sizeof(PoseChannel) + channel.bones.size() * sizeof(BonePoseSample));
    }
    return bytes;
}

inline bool DerivedStore::RigSlot::let_it_go() {
    if (!holds)
        return false;
    holds = false;
    solved = false;
    return true;
}

inline long long DerivedStore::ChainPlanSlot::bytes() const {
    if (!holds)
        return 0;
    return plan == nullptr ? static_cast<long long>(sizeof(*this) + asset_key.size())
                           : static_cast<long long>(sizeof(*this) + asset_key.size()) + bytes_of_a_chain_plan(*plan);
}

inline bool DerivedStore::ChainPlanSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ChainPlanSlot{};
    return true;
}

inline long long DerivedStore::CrossingsSlot::bytes() const {
    if (!holds)
        return 0;
    return static_cast<long long>(sizeof(*this) + asset_key.size()) +
           (geometry == nullptr ? 0 : bytes_of_a_crossings_geometry(*geometry));
}

inline bool DerivedStore::CrossingsSlot::let_it_go() {
    if (!holds)
        return false;
    *this = CrossingsSlot{};
    return true;
}

inline long long DerivedStore::MaxKeyFrameSlot::bytes() const {
    return holds ? static_cast<long long>(sizeof(*this)) : 0;
}

inline long long DerivedStore::WorldSlot::bytes() const {
    const long long written_back_bytes = static_cast<long long>(written_back.size() * sizeof(WorldWrittenRow));
    if (stepper == nullptr)
        return written_back_bytes;
    //   The stepper's own byte count is the ring it last measured, so a ring that holds no snapshot costs nothing again:
    //   the count of snapshots is what says whether that measurement still stands.
    const PhysicsSnapshotReadings readings = stepper->snapshot_readings();
    return written_back_bytes + (readings.count == 0 ? 0 : static_cast<long long>(readings.bytes_retained));
}

inline long long DerivedStore::GestureSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this));
    bytes += static_cast<long long>(step.move_axis_name.size() + step.candidate_seed_pose_sha256.size() +
                                    step.candidate_seed_bone_world.size() + step.drag_controller.name.size());
    bytes += static_cast<long long>(step.drag_bones.size() * sizeof(session::GizmoDragBone));
    for (const session::GizmoBoneKey &key : step.group)
        bytes += static_cast<long long>(sizeof(key) + key.bone_name.size());
    return bytes;
}

inline bool DerivedStore::GestureSlot::let_it_go() {
    if (!holds)
        return false;
    *this = GestureSlot{};
    return true;
}

//   The batch's own bytes: the arrays it spells, and the instances it hands over at the size every instance is counted
//   at. The vertex streams it points into are the assembly's and are counted there.
inline long long BeatBatchSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this) + key.size() + handles.size() * sizeof(HandleWire));
    for (const session::ViewportInstanceData &instance : scene.instances)
        bytes += static_cast<long long>(session::viewport_instance_bytes(instance));
    return bytes;
}

inline bool DerivedStore::MaxKeyFrameSlot::let_it_go() {
    if (!holds)
        return false;
    *this = MaxKeyFrameSlot{};
    return true;
}

inline long long DerivedStore::bytes_of_max_key_frames() const {
    long long bytes = camera_max_key_frame.bytes();
    for (const MaxKeyFrameSlot &slot : model_max_key_frames)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_max_key_frame_go() {
    for (MaxKeyFrameSlot &slot : model_max_key_frames) {
        if (slot.let_it_go())
            return true;
    }
    return camera_max_key_frame.let_it_go();
}

inline long long DerivedStore::bytes_of_frames() const {
    long long bytes = 0;
    for (const auto &entry : frames)
        bytes += static_cast<long long>(sizeof(entry.second)) +
                 static_cast<long long>(entry.second.identity.preview.size() + entry.second.pose_sha256.size());
    return bytes;
}

inline bool DerivedStore::let_a_frame_go() {
    if (frames.empty())
        return false;
    frames.erase(frames.begin());
    return true;
}

inline long long DerivedStore::bytes_of_product_evidence() const {
    long long bytes = 0;
    for (const ProductEvidenceSlot &slot : product_evidence)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_an_evidence_go() {
    for (ProductEvidenceSlot &slot : product_evidence) {
        if (slot.let_it_go())
            return true;
    }
    return false;
}

inline long long DerivedStore::bytes_of_chain_plans() const {
    long long bytes = 0;
    for (const ChainPlanSlot &slot : chain_plans)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_chain_plan_go() {
    if (chain_plans.empty())
        return false;
    chain_plans.erase(chain_plans.begin());
    return true;
}

inline long long DerivedStore::bytes_of_crossings_geometry() const {
    long long bytes = 0;
    for (const CrossingsSlot &slot : crossings_geometry)
        bytes += slot.bytes();
    return bytes;
}

inline long long DerivedStore::builds_of_crossings_geometry() const {
    long long builds = 0;
    for (const CrossingsSlot &slot : crossings_geometry)
        builds += slot.builds;
    return builds;
}

inline bool DerivedStore::let_a_crossings_geometry_go() {
    if (crossings_geometry.empty())
        return false;
    crossings_geometry.erase(crossings_geometry.begin());
    return true;
}

inline long long DerivedStore::Account::total() const {
    long long bytes = 0;
    for (const CellAccount &cell : cells)
        bytes += cell.bytes;
    return bytes;
}

inline DerivedStore::Account DerivedStore::account() const {
    return {{CellAccount{"gesture", gesture.bytes(), dropped.gesture},
             CellAccount{"profile", profile.bytes(), dropped.profile},
             CellAccount{"max_key_frame", bytes_of_max_key_frames(), dropped.max_key_frame},
             CellAccount{"chain_plans", bytes_of_chain_plans(), dropped.chain_plans},
             CellAccount{"row_model", row_model.bytes(), dropped.row_model},
             CellAccount{"frames", bytes_of_frames(), dropped.frames},
             CellAccount{"product_evidence", bytes_of_product_evidence(), dropped.product_evidence},
             CellAccount{"assembly", assembly.bytes(), dropped.assembly}, CellAccount{"rig", rig.bytes(), dropped.rig},
             CellAccount{"crossings_geometry", bytes_of_crossings_geometry(), dropped.crossings_geometry},
             CellAccount{"pose_table", pose_table.bytes(), dropped.pose_table}, CellAccount{"state", state.bytes(), 0},
             CellAccount{"world", world.bytes(), dropped.world}, CellAccount{"beat_batch", beat_batch.bytes(), 0}}};
}

inline const std::array<DerivedStore::ADroppedCell, kDroppableCellCount> &DerivedStore::order_a_cap_drops_them() {
    static const std::array<ADroppedCell, kDroppableCellCount> table = {{
        {[](DerivedStore &store) { return store.gesture.let_it_go(); }, &DroppedCells::gesture},
        {[](DerivedStore &store) { return store.profile.let_it_go(); }, &DroppedCells::profile},
        {[](DerivedStore &store) { return store.let_a_max_key_frame_go(); }, &DroppedCells::max_key_frame},
        {[](DerivedStore &store) { return store.let_a_chain_plan_go(); }, &DroppedCells::chain_plans},
        {[](DerivedStore &store) { return store.row_model.let_it_go(); }, &DroppedCells::row_model},
        {[](DerivedStore &store) { return store.let_a_frame_go(); }, &DroppedCells::frames},
        {[](DerivedStore &store) { return store.let_an_evidence_go(); }, &DroppedCells::product_evidence},
        {[](DerivedStore &store) { return store.assembly.let_it_go(); }, &DroppedCells::assembly},
        {[](DerivedStore &store) { return store.rig.let_it_go(); }, &DroppedCells::rig},
        {[](DerivedStore &store) { return store.let_a_crossings_geometry_go(); }, &DroppedCells::crossings_geometry},
        {[](DerivedStore &store) { return store.pose_table.let_it_go(); }, &DroppedCells::pose_table},
    }};
    return table;
}

//   The one instance: the store lives in this layer, one per process, and an implementation takes it here instead of
//   carrying it as a parameter.
DerivedStore &derived_store();

//   Every asset this value's model records name, bound into the store's one cache: a record's source path is the one
//   naming of "which file this model came from", and the cache is the one place that path becomes a parsed asset.
void bind_assets(const EditData &edit);

//   The chains one asset carries, read through the store's own cell: planned now when that cell does not answer yet.
//   Whether this call found the cell and how many times it planned come with the plan, and a model whose own PMX IK
//   cannot be read as chains answers no plan with the reason.
struct ChainPlanLookup {
    const IkChainPlan *plan = nullptr;
    bool hit = false;
    long long builds = 0;
    std::string problem;
};
ChainPlanLookup chains_planned_for(const ModelAsset &asset);

//   The surface one asset carries, read through the store's own cell: built now when that cell does not answer yet, so a
//   second model of the same file and a second call pay one comparison. Empty when the store could not hold it.
const CrossingsGeometry &crossings_geometry_of(const ModelAsset &asset);

//   The non-bone controllers that asset's plan names, as the one list every reading of them consults: rows, markers,
//   pick candidates and the two doors that answer where a controller stands. Empty when its plan cannot be read at all.
PlannedControllers planned_controllers_of(const ModelAsset &asset);

//   The asset one position stands for: null when its record names no file this session could parse.
const ModelAsset *asset_of(const EditData &edit, std::size_t index);
//   The physics profile the edit data's own cell names, resolved once per name it spells.
const PhysicsProfile &resolved_profile(const EditData &edit);
//   Where the keys of one model reach: read off that model's own motion identity through the store's cell, so a
//   write into one model recomputes that model alone and a read is one comparison per model.
FrameIndex max_key_frame_of_model(const EditData &edit, std::size_t model);

}
}
