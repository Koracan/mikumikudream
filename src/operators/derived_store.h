#pragma once

#include "core/merkle.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "eval/ik_apply.h"
#include "eval/ik_chains.h"
#include "eval/ik_constraint_graph.h"
#include "eval/skeleton_evaluator.h"
#include "session/app_state.h"
#include "session/asset_cache.h"
#include "operators/frame_cells.h"
#include "session/row_model.h"
#include "session/view.h"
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

//   The cells the state answer is computed from, one per owner: the three values' own identities and the cells of the
//   history it reads. Nothing a host or a machine holds is in here, so "does this snapshot still answer" is one
//   comparison of identities and never a second counter.
struct StateStamp {
    Identity edit_version;
    Identity view;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    Identity history_cell;

    bool same_version(const StateStamp &other) const;
};

//   The ceiling the store settles to once a scope closes: not a promise about how fast anything is, only a bound on
//   what one long edit may keep alive. It is this layer's cell; the reading that moves it arrives with the store's own
//   account.
constexpr long long kDefaultDerivedBudgetBytes = 256LL * 1024 * 1024;

//   The cells a cap may drop, and the cells the account names: the droppable ones and the two cells a cap keeps - the
//   state snapshot a later call asks for, and the world, whose rebuild is the most expensive thing this store holds.
constexpr std::size_t kDroppableCellCount = 12;
constexpr std::size_t kDerivedCellCount = kDroppableCellCount + 2;

//   The ruler every cell reports itself with: a container costs its elements at their own size plus the bytes they
//   point at, a lone cell costs what it carries, and a cell that holds nothing costs nothing. The struct a lone cell is
//   declared with is not in the account: those bytes are the shape of the thing that keeps the store, not its cost.
inline long long bytes_of_texts(const std::vector<std::string> &texts) {
    long long bytes = static_cast<long long>(texts.size() * sizeof(std::string));
    for (const std::string &text : texts)
        bytes += static_cast<long long>(text.size());
    return bytes;
}

//   A constraint graph: the model it names, and per constraint the texts it spells and the links it carries.
inline long long bytes_of_a_graph(const IkConstraintGraph &graph) {
    long long bytes = static_cast<long long>(graph.model_name.size());
    bytes += static_cast<long long>(graph.constraints.size() * sizeof(IkConstraint));
    for (const IkConstraint &constraint : graph.constraints) {
        bytes += static_cast<long long>(constraint.name.size() + constraint.end_name.size() +
                                        constraint.goal_bone_name.size() + constraint.goal_controller.size() +
                                        constraint.pole_controller.size());
        bytes += static_cast<long long>(constraint.links.size() * sizeof(IkConstraintLink));
        for (const IkConstraintLink &link : constraint.links)
            bytes += static_cast<long long>(link.bone_name.size());
    }
    return bytes;
}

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
            static_cast<long long>(chain.side.size() + chain.arm_name.size() + chain.elbow_name.size() +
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
    for (const ControllerTrack &track : plan.generated.tracks)
        bytes += static_cast<long long>(track.name.size() + track.parent_bone.size());
    return bytes;
}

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
    //   The physics profile the document's own name resolves to.
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;

        long long bytes() const;
        bool let_it_go();
    };
    //   The rig: the pose of one frame and the machine that computes it. Its key is the value, the view's frame key
    //   and the frame, so "does the resident pose answer this frame" is one comparison and never a second counter.
    //   The machine is built from the document's own profile cells: a switch of those is another machine.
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
        //   Whether the pose in hand is the one the controller half wrote. The half runs on the pose this key named, so a
        //   trip that derives that pose again (the physics write-back) clears this bit and the next read runs the half.
        bool solved = false;
        IkApplyReadings ik;

        long long bytes() const;
        //   Letting this answer go is not letting the machine go: the machine is the bones' own, and the next read hands
        //   it the same buffers a cap cannot take away.
        bool let_it_go();
    };
    //   A constraint graph parsed from a text: its key is that text's own identity, so one text is parsed once
    //   however many readers ask for it.
    struct ParsedGraphSlot {
        Identity identity;
        IkConstraintGraph graph;
        bool holds = false;

        long long bytes() const;
    };
    //   The half a model's own skeleton derives, with the text it serializes to: its key is the asset's file
    //   identity, never a pointer into a cache a later session could refill.
    struct DerivedGraphSlot {
        std::string asset_key;
        std::string text;
        std::shared_ptr<const IkConstraintGraph> graph;
        bool holds = false;

        long long bytes() const;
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
    //   The graph a controller build produced: the half the model's skeleton derives together with the constraints the
    //   plan generated, and the controller tracks that came with them. Its key is the value the plan was read on and
    //   the model position, because which tracks this model's motion already carries is part of what the build answers.
    struct ControllerGraphSlot {
        Identity edit_version;
        std::size_t model = 0;
        std::string asset_key;
        std::string text;
        std::shared_ptr<const IkConstraintGraph> graph;
        std::vector<std::string> controllers;
        //   The tracks the plan wants, so a second call on the same value writes (or re-uses) the very tracks the
        //   first one named instead of planning them again.
        std::vector<ControllerTrack> tracks;
        std::size_t derived = 0;
        std::size_t generated = 0;
        std::size_t chains = 0;
        bool holds = false;
        //   How many times this slot built the plan: a hit does not move it.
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
    //   One bone the world's write-back wrote: the model it stands in, the bone, and the row it wrote. The pose it
    //   settles on and the frame's own pose it was written from are both in that row, which is what lets a pose
    //   computed again carry the settled one along with it.
    struct WrittenBackBone {
        std::size_t model = 0;
        std::size_t bone = 0;
        BonePoseSample sample;
    };
    //   The world: the machine that steps it, the key it was built on, the rule it was walked by, and its own account.
    //   Its key is the physics inputs the document names together with the evaluation projected on the physical bone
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
        std::vector<WrittenBackBone> written_back;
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
        //   What the write-back just wrote into the channel, taken as this world's answer for that frame: one row per
        //   bone a rigid body drives. False when it wrote nothing, which is what a frame the world advanced no step on
        //   leaves behind.
        bool hold_write_back(const PoseSet &poses, FrameIndex frame);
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
    //   How many times the controller half has run in this store's life: the count a reading of it can put beside the
    //   counts of one run.
    long long ik_half_run_count = 0;
    WorldSlot world;
    //   The viewport assembly: the batch this value at this view last assembled, resident - the vertex streams the
    //   widget may be holding, the asset geometry the batch points at, and the record of which instances the last beat
    //   wrote. It is not an answer keyed by a value: the batch a frame assembles is compared to the one the widget
    //   holds against the pose's own identity and this instance's version, the asset geometry is keyed by the asset
    //   file, and the model numbers it maps its pools by are one project's (another document clears it).
    session::ViewportAssembly assembly;
    GestureSlot gesture;
    std::vector<ParsedGraphSlot> parsed_graphs;
    std::vector<DerivedGraphSlot> derived_graphs;
    std::vector<ChainPlanSlot> chain_plans;
    ControllerGraphSlot controller_graph;

    long long bytes_of_frames() const;
    bool let_a_frame_go();
    long long bytes_of_product_evidence() const;
    bool let_an_evidence_go();
    long long bytes_of_parsed_graphs() const;
    bool let_a_parsed_graph_go();
    long long bytes_of_derived_graphs() const;
    bool let_a_derived_graph_go();
    long long bytes_of_chain_plans() const;
    bool let_a_chain_plan_go();

    bool state_still_answers(const StateStamp &now) const;
    void hold_state(const StateStamp &now, values::AppState snapshot);
    const values::AppState &held_state() const { return state.value; }

    //   Whether the rows this store holds were spelled from that value and those files, and the one door that puts a
    //   freshly spelled row model in.
    bool rows_still_answer(const Identity &edit_version, const std::string &assets) const;
    void hold_rows(const Identity &edit_version, const std::string &assets, values::RowModel rows);

    const values::TimelineFrameState *frame_recorded_at(FrameIndex frame, const Identity &edit_version) const;
    void note_frame_recorded_at(FrameIndex frame, values::TimelineFrameState entry);

    const EditProductEvidence *product_evidence_for(std::size_t model, const Identity &edit_version) const;
    void note_product_evidence(std::size_t model, const Identity &edit_version, EditProductEvidence evidence);

    //   Whether the resident pose answers this value at this frame: the three cells that decide it, and nothing else.
    bool pose_stands_at(const Identity &edit_version, const Identity &frame_key, FrameIndex frame) const;
    //   The pose of one frame, one row per model: computed when the key moved, handed back otherwise. The controller
    //   half runs on that pose before it is handed back, so what a reader takes is the solved one.
    const std::vector<ModelEvaluation> &pose_at(const EditData &edit, const session::View &view, FrameIndex frame);
    //   The trip after a physics write-back derives the pose of the frame again from the motion it sampled: what the
    //   controller half wrote is not in that pose, so the next read has to run the half again.
    void pose_was_derived_again() { rig.solved = false; }
    //   What the controller half read the last time it ran on the resident pose: its own account, and how many times it
    //   has run in this store's life.
    const IkApplyReadings &ik_half() const { return rig.ik; }
    long long ik_half_runs() const { return ik_half_run_count; }
    //   Where the half runs: on the pose this call just computed, with each model's own document graph and its value on
    //   that frame, and the solved rows are published to the channel the world reads before this returns.
    void solve_controller_half(const EditData &edit, const session::View &view, FrameIndex frame);
    //   The machine that computed it: its own account is what the model usage reading answers, and null says no pose
    //   has been asked for yet (there is no account then, and nothing here invents one).
    const SkeletonEvaluator *rig_machine() const;

    const IkConstraintGraph *graph_parsed_for(const Identity &identity) const;
    void note_graph_parsed_for(const Identity &identity, IkConstraintGraph graph);
    const DerivedGraphSlot *graph_derived_from(const std::string &asset_key) const;
    void note_graph_derived_from(const std::string &asset_key, std::string text,
                                 std::shared_ptr<const IkConstraintGraph> graph);
    //   The chains this store holds for one asset, and the one door that puts a freshly planned set in.
    const ChainPlanSlot *chain_plan_for(const std::string &asset_key) const;
    void note_chain_plan(const std::string &asset_key, std::shared_ptr<const IkChainPlan> plan);
    //   Whether the controller graph this store holds was built on that value and that model, and the one door that
    //   puts a freshly built one in.
    bool controller_graph_answers(const Identity &edit_version, std::size_t model) const;
    void hold_controller_graph(const Identity &edit_version, std::size_t model, std::string asset_key, std::string text,
                               std::shared_ptr<const IkConstraintGraph> graph, std::vector<std::string> controllers,
                               std::vector<ControllerTrack> tracks, std::size_t derived, std::size_t generated,
                               std::size_t chains);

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
        long long parsed_graphs = 0;
        long long derived_graphs = 0;
        long long chain_plans = 0;
        long long controller_graph = 0;
        long long row_model = 0;
        long long frames = 0;
        long long product_evidence = 0;
        long long rig = 0;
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
    //   frame is one last-frame query per track, a parsed graph is one parse of a text, a derived graph is one
    //   pass over an asset's skeleton, the chains of one asset are that pass plus one arm plan over the same skeleton,
    //   a controller graph is that pass plus one plan over the same skeleton, a row model
    //   is one pass over the value and the files its records name, a frame notebook entry and the pose table are one
    //   evaluation each, and a product is an encode of a motion. The assembly goes before the pose table because
    //   letting it go costs one write of each instance's vertex stream and the hash of this beat's bone rows - the pose
    //   it is spelled from is a cell of its own and outlives it - and after the evidence because the widget in hand
    //   holds the batch it took until the next beat replaces it. The pose table goes last because letting it go lets
    //   go of the answer and not of the machine that gave it. Two cells are not in this table at all. The state snapshot is
    //   what a later call asks for. The world is not either: rebuilding it is the most expensive thing this store
    //   holds - every body, every snapshot and every frame between the seed and where the session stands - so a cap
    //   never takes it away. The parsed assets are not here for a third reason: they have no door of their own.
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
          &value.history_cell_identity, &value.selected_bone_name, &value.selected_morph, &value.selected_controller,
          &value.project_path, &value.profile, &value.profile_origin, &value.pose_sha256, &value.preview,
          &value.render_device})
        bytes += static_cast<long long>(text->size());
    bytes += bytes_of_texts(value.model_order) + bytes_of_texts(value.selected_bones) +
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
    long long bytes = static_cast<long long>(assets.size()) + bytes_of_texts(rows.roots);
    for (const values::Row &row : rows.rows)
        bytes += static_cast<long long>(sizeof(values::Row) + row.name.size() + row.parent.size() +
                                        row.identity.tag.size() + row.key_frames.size() * sizeof(FrameIndex));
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
    long long bytes = static_cast<long long>(profile.size() + sizeof(IkApplyReadings) + ik.worst.size());
    for (const IkApplyEntry &entry : ik.entries) {
        bytes += static_cast<long long>(sizeof(entry) + entry.constraint.size() + entry.controller.size() +
                                        entry.outcome.size() + entry.problem.size());
        for (const std::string &bone : entry.bones)
            bytes += static_cast<long long>(bone.size());
    }
    if (machine != nullptr) {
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

inline long long DerivedStore::ParsedGraphSlot::bytes() const {
    return holds ? static_cast<long long>(sizeof(*this)) + bytes_of_a_graph(graph) : 0;
}

inline long long DerivedStore::DerivedGraphSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this) + asset_key.size() + text.size());
    if (graph != nullptr)
        bytes += bytes_of_a_graph(*graph);
    return bytes;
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

inline long long DerivedStore::ControllerGraphSlot::bytes() const {
    if (!holds)
        return 0;
    long long bytes = static_cast<long long>(sizeof(*this) + asset_key.size() + text.size());
    for (const std::string &name : controllers)
        bytes += static_cast<long long>(name.size());
    for (const ControllerTrack &track : tracks)
        bytes += static_cast<long long>(sizeof(track) + track.name.size() + track.parent_bone.size());
    if (graph != nullptr)
        bytes += bytes_of_a_graph(*graph);
    return bytes;
}

inline bool DerivedStore::ControllerGraphSlot::let_it_go() {
    if (!holds)
        return false;
    *this = ControllerGraphSlot{};
    return true;
}

inline long long DerivedStore::MaxKeyFrameSlot::bytes() const {
    return holds ? static_cast<long long>(sizeof(*this)) : 0;
}

inline long long DerivedStore::WorldSlot::bytes() const {
    const long long written_back_bytes = static_cast<long long>(written_back.size() * sizeof(WrittenBackBone));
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

inline long long DerivedStore::bytes_of_parsed_graphs() const {
    long long bytes = 0;
    for (const ParsedGraphSlot &slot : parsed_graphs)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_parsed_graph_go() {
    if (parsed_graphs.empty())
        return false;
    parsed_graphs.erase(parsed_graphs.begin());
    return true;
}

inline long long DerivedStore::bytes_of_derived_graphs() const {
    long long bytes = 0;
    for (const DerivedGraphSlot &slot : derived_graphs)
        bytes += slot.bytes();
    return bytes;
}

inline bool DerivedStore::let_a_derived_graph_go() {
    if (derived_graphs.empty())
        return false;
    derived_graphs.erase(derived_graphs.begin());
    return true;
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
             CellAccount{"parsed_graphs", bytes_of_parsed_graphs(), dropped.parsed_graphs},
             CellAccount{"derived_graphs", bytes_of_derived_graphs(), dropped.derived_graphs},
             CellAccount{"chain_plans", bytes_of_chain_plans(), dropped.chain_plans},
             CellAccount{"controller_graph", controller_graph.bytes(), dropped.controller_graph},
             CellAccount{"row_model", row_model.bytes(), dropped.row_model},
             CellAccount{"frames", bytes_of_frames(), dropped.frames},
             CellAccount{"product_evidence", bytes_of_product_evidence(), dropped.product_evidence},
             CellAccount{"assembly", assembly.bytes(), dropped.assembly}, CellAccount{"rig", rig.bytes(), dropped.rig},
             CellAccount{"state", state.bytes(), 0}, CellAccount{"world", world.bytes(), dropped.world}}};
}

inline const std::array<DerivedStore::ADroppedCell, kDroppableCellCount> &DerivedStore::order_a_cap_drops_them() {
    static const std::array<ADroppedCell, kDroppableCellCount> table = {{
        {[](DerivedStore &store) { return store.gesture.let_it_go(); }, &DroppedCells::gesture},
        {[](DerivedStore &store) { return store.profile.let_it_go(); }, &DroppedCells::profile},
        {[](DerivedStore &store) { return store.let_a_max_key_frame_go(); }, &DroppedCells::max_key_frame},
        {[](DerivedStore &store) { return store.let_a_parsed_graph_go(); }, &DroppedCells::parsed_graphs},
        {[](DerivedStore &store) { return store.let_a_derived_graph_go(); }, &DroppedCells::derived_graphs},
        {[](DerivedStore &store) { return store.let_a_chain_plan_go(); }, &DroppedCells::chain_plans},
        {[](DerivedStore &store) { return store.controller_graph.let_it_go(); }, &DroppedCells::controller_graph},
        {[](DerivedStore &store) { return store.row_model.let_it_go(); }, &DroppedCells::row_model},
        {[](DerivedStore &store) { return store.let_a_frame_go(); }, &DroppedCells::frames},
        {[](DerivedStore &store) { return store.let_an_evidence_go(); }, &DroppedCells::product_evidence},
        {[](DerivedStore &store) { return store.assembly.let_it_go(); }, &DroppedCells::assembly},
        {[](DerivedStore &store) { return store.rig.let_it_go(); }, &DroppedCells::rig},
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

//   The asset one position stands for: null when its record names no file this session could parse.
const ModelAsset *asset_of(const EditData &edit, std::size_t index);
//   The physics profile the document's own cell names, resolved once per name it spells.
const PhysicsProfile &resolved_profile(const EditData &edit);
//   Where the keys of one model reach: read off that model's own motion identity through the store's cell, so a
//   write into one model recomputes that model alone and a read is one comparison per model.
FrameIndex max_key_frame_of_model(const EditData &edit, std::size_t model);

}
}
