#pragma once

#include "core/edit_data.h"
#include "core/edit_data_write.h"
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include "core/physics_stepper.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/model_asset.h"
#include "eval/gesture_override.h"
#include "eval/ik_apply.h"
#include "eval/skeleton_evaluator.h"
#include "session/asset_cache.h"
#include "session/edit_seam.h"
#include "session/scene_camera.h"
#include "eval/ik_constraint_graph.h"
#include "session/undo.h"
#include "session/project_file.h"
#include "session/model_assets.h"
#include "session/model_usage_cells.h"
#include "session/derived_store.h"
#include "session/frame_cache.h"
#include "session/frame_cells.h"
#include "session/session_cache.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

namespace session {

constexpr const char *kTimelineSchema = "mmdm_gui.timeline.dump/1";

enum class WorldStartPoint {
    StartFrame,
    CurrentState,
};

bool world_start_point_for(const std::string &preview, WorldStartPoint *out);

std::string world_start_point_text(WorldStartPoint point);

struct SeedPreroll {
    int blend_steps = 0;
    int hold_steps = 0;
};

SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile);

constexpr const char *kIkGraphOriginNone = "none";
constexpr const char *kIkGraphOriginModel = "model";
constexpr const char *kIkGraphOriginProject = "project";
constexpr const char *kIkGraphOriginFile = "file";
//   图里既有从模型派生出来的那几条，也有按骨名与层级合成出来的那几条：来源说的是「这一次是谁把它装进来的」。
constexpr const char *kIkGraphOriginController = "controller";

struct IkGraphBuildReport {
    std::size_t ik_bones = 0;
    std::size_t constraints = 0;
    std::size_t links = 0;
    std::size_t limit_boxes = 0;
    // 手上那份图与这次派生出来的那一份不是同一份文本（或者手上根本没有图）：派生会覆盖它。
    bool replaced_a_different_graph = false;
    bool forced = false;
    std::string source;
};

struct IkControllerBuildReport {
    std::size_t constraints = 0;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t chains = 0;
    // 一侧一行：认出来的链与它的末端（骨名来自模型自己）。
    std::vector<std::string> chain_lines;
    // 点名的每一侧：认不出什么、或者模型自带的东西挡住了哪一根骨。
    std::vector<std::string> refused;
    // 这一次造出来的控制器名（目标与极向量）。已经在那里、捕获位置一模一样的不算造。
    std::vector<std::string> controllers;
    bool replaced_a_different_graph = false;
    bool forced = false;
    std::string source;
};

//   一次折叠（会话动作 collapse_controllers）自己那一份读数：这一段里有几条约束被解、写了几个键、
//   丢掉了几个控制器的键，以及解算给不出的那个残差（产品自报，判据不必自己算几何）。
struct ControllerFoldReport {
    bool ok = false;
    std::string problem;
    std::size_t constraints = 0;
    // 折叠前这一份动作里有几帧由这张图的控制器驱动（= 那一帧有没有那个控制器的键）。
    std::size_t driven_frames = 0;
    // 真的解了并写了键的那几帧。
    std::size_t folded_frames = 0;
    std::size_t solves = 0;
    std::size_t bone_keys = 0;
    std::size_t controller_keys = 0;
    // 折叠写下去的模型自带 IK 开关键（「这一帧关掉」与「区间之后恢复」各算一条骨的一帧）。
    std::size_t ik_switches = 0;
    std::vector<std::string> bones;
    std::vector<std::string> controllers;
    std::vector<std::string> ik_bones;
    float worst_residual = 0.0f;
    //  作者拖到的那个目标与末端到它的距离：夹只发生在解算里，这一格就是「还差多远」。
    Vec3 requested_goal;
    float worst_requested_distance = 0.0f;
    // 写下去的那些键照着求值器重放：链末端到它那个目标差多远（与 collapse 的自证同一条纪律）。
    std::size_t replay_samples = 0;
    float worst_replay = 0.0f;
    // 原地不动的那几帧与理由（模型自带 IK 关着、目标不是控制器……），一行一条。
    std::vector<std::string> skipped;
};

struct PreviewSwitchReadings {
    bool ok = false;
    std::string problem;
    std::string from, to;
    FrameIndex frame = 0;
    bool has_world = false;
    bool world_existed_before = false;
    bool rebuilt = false;
    long long rebuild_requests = 0;
    std::string rebuild_reason = "none";
    bool replayed = false;
    FrameIndex replay_from = -1;
    FrameIndex replay_to = -1;
    int world_frame_before = -1, world_frame_after = -1;
    long long steps_before = 0, steps_after = 0;
    long long evaluations_before = 0, evaluations_after = 0;
    long long rewinds_before = 0, rewinds_after = 0;
    std::string text;
};

struct PhysicsResetReadings {
    bool ok = false;
    std::string problem;
    FrameIndex frame = 0;
    bool requests = false;
    long long rebuild_requests = 0;
    long long requests_total = 0;
    int world_frame_before = -1, world_frame_after = -1;
    long long steps_before = 0, steps_after = 0;
    long long evaluations_before = 0, evaluations_after = 0;
    std::string text;
};

constexpr const char *kWorldRebuildReasonNone = "none";

enum class WorldRebuildReason {
    None,
    // No snapshot lies before the frame the scrub goes back to: the world has to be discarded and run again from
    // the start frame.
    NoSnapshot,
    // A snapshot was put back and the tail it replayed did not reproduce a frame this session had already
    // computed: the world is discarded and the seek is run again from the start frame.
    SnapshotMismatch,
    InputsChanged,
    SameFrameRerun,
};

std::string world_rebuild_reason_text(WorldRebuildReason reason);

//   What the world has to be built with now: the digest that names those inputs (the profile, the substeps and
//   the gravity, together with the models it holds), and the one input the stepper does not carry -- the gravity,
//   which is the document's own cell.
struct WantedWorldInputs {
    std::uint64_t digest = 0;
    Vec3 gravity;
};

class ExportWorldPolicy {
  public:
    explicit ExportWorldPolicy(WorldStartPoint start);

    WorldStartPoint start() const { return start_; }
    bool starts_over() const { return start_ == WorldStartPoint::StartFrame; }

    //   The tail a snapshot replayed did not reproduce a frame this session had already computed: a raised flag
    //   answers that reason once and is put back down. The wanted inputs are the ones the session asks the world
    //   for now; a world built on others is discarded and built again on these.
    WorldRebuildReason rebuild_reason(const PhysicsStepper &stepper, FrameIndex target, const WantedWorldInputs &wanted,
                                      bool *tail_rejected) const;

    WorldRebuildReason apply(PhysicsStepper &stepper, FrameIndex target, const WantedWorldInputs &wanted,
                             bool *tail_rejected);

  private:
    WorldStartPoint start_;
};

struct FrameTime {
    long long numerator = 0;
    int denominator = kTimelineFPS; // MMD 时间基：整数帧 + 30fps（core/scene.h 的 kTimelineFPS）。
};

FrameTime frame_time(FrameIndex frame);

constexpr const char *kTimeBaseInteger = "integer-frame-over-integer-fps";
constexpr const char *kTimeBaseFloat = "float-fps";
double frame_time_seconds_value(FrameIndex frame, const std::string &time_base);
std::string reading_text(double value);
std::string display_text(double value);
std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base);

constexpr std::int64_t kBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kBeatNsPerMs = 1000000LL;

//   The one reading of "now" the schedule is measured against: the arithmetic below and the clock that
//   calls it read the same one, so moving the clock from one holder to another moves nothing else.
std::int64_t beat_now_ns();

std::int64_t beat_due_ns(std::int64_t anchor_ns, std::int64_t ordinal);

int beat_interval_ms(std::int64_t due_ns, std::int64_t now_ns);

int beat_schedule_lag_ms(std::int64_t now_ns, std::int64_t due_ns);

std::string nominal_beat_period_ms_text();

//   缓存那一格答的四句话：这一帧从缓存来的、算出来的、缓存关着、这一跑没有缓存可问。
constexpr const char *kCacheHit = "hit";
constexpr const char *kCacheMiss = "miss";
constexpr const char *kCacheOff = "off";
constexpr const char *kCacheNone = "none";
constexpr const char *kCacheOutOfRange = "out-of-range";

enum class TimelineStepKind { Scrub, Play };

struct TimelineRequestStep {
    TimelineStepKind kind = TimelineStepKind::Scrub;
    FrameIndex first = 0;
    FrameIndex last = 0;
};

//   The one edit a headless run can be asked for: the frame it stands on when the key is written, the frame the key
//   lands on, the bone it names and how far that key moves the bone.
struct TimelineEditKey {
    bool present = false;
    FrameIndex at = 0;
    FrameIndex frame = 0;
    std::string bone;
    Vec3 translation;
};

struct TimelineRequest {
    int start_frame = 0;
    int end_frame = -1;
    //   这一格为真：上面那个末尾是会话自己的事实（时间轴属于会话），装一份动作只重算这一份模型的最大键帧，
    bool end_pinned = false;
    //   The gravity the document this request opens on carries: an empty project opens with it (a project file
    //   brings its own).
    Vec3 gravity = kDefaultGravity;
    std::string profile = "stable";
    int substeps = 0;
    bool frame_cache = true;
    std::string preview = kPreviewExport;
    std::string ik_graph_path;
    std::vector<TimelineRequestStep> steps;

    std::string project_load_path;
    //   一份还没有模型、也没有文件的工程（启动窗口与新建工程开的就是它）：空场景是能站住的状态。
    bool empty_project = false;
    std::string profile_override;
    std::string project_save_path;
    std::string project_motion_out;
    std::string project_graph_out;

    std::string time_base = kTimeBaseInteger;
    //   Whether the world keeps snapshots of itself so that a scrub that goes back only replays the tail.
    bool world_snapshots = true;
    //   The edit this run was asked for: absent means this run edits nothing.
    TimelineEditKey edit_key;
    //   这一趟点名要哪几帧的内容摘要（空 = 一份也不算）。
    std::vector<FrameIndex> digest_frames;

    float camera_aspect = 1.6f;
};

struct TimelineFrameSample {
    int request_index = 0;
    std::string kind;
    FrameIndex frame = 0;
    std::string cache;
    FrameIndex cache_key_frame = 0;
    FrameIndex world_frame_after = 0;
    std::string world_rebuild_reason = kWorldRebuildReasonNone;
    //   The snapshot this request put the world back on (-1: none) and how many frames were replayed because of it.
    FrameIndex world_restored_frame = -1;
    long long world_replayed = 0;
    //   The world's own account as it stands after this request: its inputs, its steps, its discretisation and
    //   whether the frame really advanced.
    std::uint64_t world_inputs_digest = 0;
    long long world_steps = 0;
    long long world_steps_at_frame_begin = 0;
    int world_substeps = 0;
    //   同一帧第二次到达时姿态水印与第一次不同：这一帧的字节不是帧号的函数。身份答不了"字节一样没有"，
    //   水印能 —— 那条"任何一帧 == 从头跑到那一帧"的现场自证就立在它上面。
    bool frame_mismatch = false;
    bool cache_mismatch = false;
    FrameIndex cached_frame = -1;
    std::string cached_identity;
    bool physics_advanced = false;
    FrameIndex phys_world_frame = -1;
    TimelineFrameDigests frames;
    std::string edit_identity;
    TimelineFrameIdentity identity;
    FrameTime time;
    std::string seconds_text;

    SceneCamera camera;
    std::string camera_matrix_sha256;
    long long evaluations = 0;
    //   Whether the world was discarded and built again by this request: the reason above is the one answer, this
    //   is only its projection for the readers that want a flag.
    bool rewound() const { return world_rebuild_reason != kWorldRebuildReasonNone; }
    //   这一刻求值器的结果集里有几份（= Scene::models 里有几份）：0 份模型的会话上它是 0，
    //   与"没有求值"（evaluations 不长）是两件事。
    std::size_t results = 0;
};

struct ProjectEvidence {
    bool loaded = false;
    bool saved = false;
    std::string load_path, save_path;
    std::string load_format;
    std::vector<std::string> model_references;
    std::string motion_reference;
    int record_end = 0;
    int live_end = 0;
    std::size_t document_bytes = 0;
    std::string document_sha256;
    std::size_t stack_depth_before = 0, stack_depth_after = 0;
    std::size_t stack_cursor_before = 0, stack_cursor_after = 0;
    std::size_t stack_top_bytes_before = 0, stack_top_bytes_after = 0;
    std::string stack_top_sha256_before, stack_top_sha256_after;
    std::size_t preserved_unknown_members = 0;
    std::size_t graph_bytes = 0;
    std::string graph_sha256;
    std::string graph_carrier;
    std::string graph_source;
    std::size_t bone_keys = 0, morph_keys = 0, ik_keys = 0, camera_keys = 0;
    std::size_t raw_name_fields = 0, raw_interpolations = 0;
    std::string motion_out_path, graph_out_path;
    std::size_t motion_out_bytes = 0;
    std::string motion_out_sha256, graph_out_sha256;
    std::string write_error;
    std::string error;
};

struct TimelineRun {
    bool ok = false;
    std::string error;
    std::string model_path, motion_path;
    //   这一跑说的是那一份模型的名字（装载/追加时是刚装进来的那一份，拾取那一跑是它点名的那一份）：它不由第几号反推。
    std::string model_name;
    //   装载进这一份场景的模型实例数（= Scene::models 的大小）与物理世界装配进去的刚体数（= 步进器自己那份报告）。
    std::size_t instances = 0;
    std::size_t physics_bodies = 0;
    int start_frame = 0;
    int end_frame = 0;
    int fps = kTimelineFPS;
    bool frame_cache = true;
    std::string profile;
    std::string profile_origin;
    std::string profile_handover;
    std::string profile_sha256;
    std::uint64_t world_inputs_digest = 0;
    int world_substeps = 0;
    int world_snapshots = 0;
    int world_snapshot_interval = 0;
    long long world_restores = 0;
    FrameIndex world_restored_frame = -1;
    long long world_replayed_frames = 0;
    //   The size of one snapshot of this world and of the ones it still holds. Only a world that carries the contact
    //   state set measures them: a snapshot without it holds another state.
    bool world_snapshot_measured = false;
    PhysicsSnapshotBytes world_snapshot_bytes;
    long long world_snapshot_retained = 0;
    double world_snapshot_capture_ms = 0.0;
    double world_snapshot_restore_ms = 0.0;
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics_advanced = false;
    std::string preview;
    std::string world_start;
    std::string time_base;
    std::string camera_track_source;
    std::size_t camera_keyframes = 0;
    float camera_aspect = 1.6f;
    long long evaluations = 0;
    long long world_steps = 0;
    int seed_preroll_blend_steps = 0;
    int seed_preroll_hold_steps = 0;
    long long cache_hits = 0;
    long long cache_misses = 0;
    //   逐模型的命中与失效，按场景次序各一格（与上面那两格同一个来源，不是它们的副本：一次作答对条目里
    //   每一份模型都成立，所以它们的和是整批那两格乘以模型数）。
    std::vector<long long> cache_hits_by_model;
    std::vector<long long> cache_invalidations_by_model;
    long long rewinds = 0;
    //   How many times this run's world was built at all (the first build counts, and so does every rebuild), how many
    //   times each family of its run report was built, and how many of the edits this session made were judged as
    //   reaching the world against those judged as not reaching it.
    long long world_builds = 0;
    PhysicsReportBuilds report_builds;
    //   The joint box snapshots this run's world built, and the joint geometry they are made of: a preview never asks
    //   for a named reading, so it builds no snapshot and no geometry.
    long long box_snapshots = 0;
    long long joint_geometry_builds = 0;
    long long joint_geometry_reuses = 0;
    long long world_edits_touched = 0;
    long long world_edits_untouched = 0;
    //   The edit this run was asked for (the text the request named, empty when it was asked for none): the edit data
    //   of this run moved because of it.
    std::string edit_key;
    std::size_t cache_size = 0;
    std::string edit_before_sha256;
    std::string edit_after_sha256;
    bool edit_unchanged = false;
    long long edit_records_before = 0;
    long long edit_records_after = 0;
    std::string edit_graph;
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_driven_frames = 0;
    std::size_t ik_graph_text_bytes = 0;
    std::string ik_graph_text_sha256;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    std::size_t undo_top_bytes = 0;
    std::string undo_top_sha256;
    CarrierVerdict carrier;
    int live_end_frame = 0;
    int live_max_frame = 0;
    ProjectEvidence project;
    std::vector<TimelineFrameSample> samples;
    std::map<int, std::string> named_digests;
    long long digests_computed = 0;
    //   What each model of this run cost (the evaluator's own rows) and the three batch sums of them; the
    //   counts belong to the models, and a run of N models answers with N rows.
    std::vector<ModelUsageRow> model_usage;
    ModelUsageTotals usage_totals;
    //   How many model files this process parsed for this run (the parse door's own count).
    long long asset_parses = 0;
    //   How many of those requests this session answered from the asset it had already parsed.
    long long asset_parse_hits = 0;
    //   What the IK half paid for over this run: the whole poses it copied, the samplers it built to read a
    //   controller, the controller values it sampled, and what the internal solver cost on the way (the hierarchies
    //   it built, the poses it copied).
    long long ik_half_pose_copies = 0;
    long long ik_half_sampler_builds = 0;
    long long ik_half_controller_samples = 0;
    long long internal_ik_hierarchy_builds = 0;
    long long internal_ik_pose_copies = 0;
    //   The model memory split in two: the asset halves (each one once) and what the instances hold themselves.
    std::size_t asset_bytes_shared = 0;
    std::size_t asset_bytes_exclusive = 0;
    std::vector<AssetSlotRow> asset_slots;
    std::vector<ModelAssetRow> model_assets;
    std::vector<std::string> log;
};

struct MotionRange {
    FrameIndex max_frame_before = 0;
    FrameIndex max_frame_after = 0;
    FrameIndex timeline_end_before = 0;
    FrameIndex timeline_end_after = 0;
    bool changed = false;
    std::size_t cache_entries_dropped = 0;
};

struct UndoOutcome {
    bool attempted = false;
    bool ok = false;
    std::string problem;
    std::string label;
    std::size_t deltas = 0;
    std::size_t depth_before = 0, depth_after = 0;
    std::size_t cursor_before = 0, cursor_after = 0;
    std::string top_before, top_after;
    std::size_t model = 0;
    std::string bone;
    int frame = 0;
    MotionRange range;
    //   这一步之后会话该按哪一个模型回答：撤销一次追加之后，被拿掉的那一份不再是当前模型。
    std::size_t landed_model = 0;
    bool graph_restored = false;
    //   这一笔的图落在哪一份模型上（没有图那一笔时它是 0，而 before/after 报的是调用者站着的那一份）。
    std::size_t graph_model = 0;
    std::string graph_sha256_before, graph_sha256_after;
    std::string graph_problem;
    std::string restore_problem;
    std::string log;
};

struct UndoSubject {
    bool present = false;
    std::size_t model = 0;
    std::string bone;
    //   一笔形态键的撤销项说的是那一个形态：骨那一格此时是空的（两者不同时出现）。
    std::string morph;
    FrameIndex frame = 0;
};
UndoSubject undo_subject(const UndoEntry &entry);

struct MotionInstall {
    std::size_t bone_keys = 0;
    std::size_t morph_keys = 0;
    std::size_t camera_keys_left_out = 0;
};

struct CameraTrackInstall {
    std::size_t camera_keys = 0;
    std::size_t bone_keys_left_out = 0;
    std::size_t morph_keys_left_out = 0;
};

//  时间线是一次会话的编辑状态那一半：它也是一份会话，于是库内那些要一张借条的地方就从它借。
class TimelineSession : public mmdm::Session {
  public:
    //   派生量不住在会话里：宿主那一份存储随会话出生一起进来，每一格都以值的身份为键。
    explicit TimelineSession(DerivedStore &derived);
    ~TimelineSession();

    bool open(const TimelineRequest &request, std::string *error);
    bool load_motion_into(std::size_t model, const std::string &path, MotionInstall *installed, std::string *error);
    bool finish_the_load(std::string *problem);
    bool load_camera_track(const std::string &path, CameraTrackInstall *installed, std::string *error);
    bool switch_profile(const std::string &profile, std::string *error);
    const TimelineRun &meta() const { return meta_; }

    //   The edit data of this session: every fact an edit can change, and nothing an edit can only derive. Every
    //   write replaces it whole; two namings are the same version exactly when their identities are equal.
    const EditData &edit() const { return edit_; }
    //   The identity of the value this session holds. The history answers the identity of the cell its cursor stands
    //   on, and the two are the same version: a value that moved without a cell (or a cell without its value) is
    //   the one thing this pair exists to name.
    Identity edit_identity() const { return edit_.identity(); }
    std::size_t models() const { return edit_.models(); }
    const ModelValue *model_at(std::size_t position) const { return edit_.model_at(position); }
    const MotionValue *motion_of(std::size_t position) const { return edit_.motion_of(position); }
    const GraphValue *graph_of(std::size_t position) const { return edit_.graph_of(position); }
    //   The one place a model's asset is taken: the source path its record carries, answered by this session's cache.
    //   A model whose record names no file this session parsed has no asset, and the readers that need one refuse.
    const ModelAsset *asset_of(std::size_t position) const { return asset_of_the_model(edit_, assets_, position); }
    //   The one place an edit lands: a write door handed over the new value and this edit's delta. A call inside an
    //   edit gesture hands the delta to the undo history; a restore runs outside one and records nothing.
    void take_the_edit(EditData edit, const EditDelta &delta) override;
    //   The one place an old value lands: the history handed it back whole, so no delta is recorded and no write door
    //   runs. Undo and redo both land here.
    void take_the_old_value(EditData value) { edit_ = std::move(value); }
    //   加载那一路把一份工程建成一份值：它不是一笔编辑，于是那一路上撤销栈不长。
    void close_the_history() { history_closed_ = true; }
    void open_the_history() { history_closed_ = false; }
    bool the_history_is_closed() const { return history_closed_; }

    //   The edit data's digest of this version. Two namings of one version hand over the same 64 hex digits and only
    //   the first of them computes: the value is a function of the edit data itself, so nothing can make it stale.
    std::string edit_digest_now() const;
    //   The product evidence of one model. Two namings of one version hand over the same byte count and the same
    //   sha256 and only the first of them encodes: the value is a function of the edit data that model carries, and
    //   the key it is remembered by is the edit digest's key plus which model.
    EditProductEvidence product_evidence_now(std::size_t model) const;
    std::string frame_identity(FrameIndex frame) const;
    long long session_sequence() const { return session_sequence_; }
    long long session_generation() const override { return session_sequence_; }

    std::string preview_text() const { return world_start_point_text(world_policy_.start()); }

    //   A model's constraint graph as a reader gets it: the document's own cell when it holds one, otherwise the
    //   half derived from that model's asset. Deriving is not an edit, so the derived half lives in the store below
    //   and is never written back into the edit data; the parse of the document's text is remembered against that
    //   text's own identity, so an old graph cannot answer for a new text.
    bool has_ik_graph(std::size_t model) const;
    const IkConstraintGraph *ik_graph_of(std::size_t model) const;
    std::string ik_graph_text(std::size_t model) const;
    //   一份图读不出来时这一句读者自己说一声（读的是一份值，它没变，所以这一格是可变的）。
    void note_the_graph_parse_problem(std::size_t model, const std::string &problem) const {
        log_parse_problems_.push_back(std::pair<std::size_t, std::string>(model, problem));
    }
    std::string ik_graph_sha256(std::size_t model) const;
    //   The one graph write point: it parses the text, reconciles it against the model it names, and writes the value.
    bool set_ik_graph_text(std::size_t model, const std::string &text, const std::string &source,
                           const std::string &origin, std::string *error);
    void clear_ik_graph(std::size_t model);
    std::string ik_graph_source(std::size_t model) const;
    std::string ik_graph_origin(std::size_t model) const;
    bool install_the_graph_the_request_named(std::size_t model, std::string *error);
    bool check_the_injected_frames(std::string *problem) const;
    bool build_ik_graph_from_model(std::size_t model, bool force, IkGraphBuildReport *report, std::string *problem);
    bool build_controllers_from_model(std::size_t model, bool force, IkControllerBuildReport *report,
                                      std::string *problem);
    //   折叠：一次事务里把控制器这一帧的值解成链上的 FK 骨键，并删掉这一段里那些控制器的键。幂等。
    bool collapse_controllers_into_plain_fk(std::size_t model, ControllerFoldReport *report, std::string *problem);
    //   编辑数据的图那一格：每一份模型的图都算进去（摘要答的是"这份会话的编辑数据"）。
    std::string edit_graph_slot() const;

    //   求值之后、蒙皮之前那一半的读数（控制器那几条约束解到哪、残差多少）。默认路径每一帧都跑它，
    //   没有图时它报 ran=false。
    const IkApplyReadings &ik_half() const { return ik_half_; }
    //   What the IK half has paid for over this session, one cell per kind: the whole poses it copied, the
    //   samplers it built to read a controller, the controller values it sampled, and what the internal solver cost
    //   on the way.
    struct IkHalfTotals {
        long long pose_copies = 0;
        long long sampler_builds = 0;
        long long controller_samples = 0;
        long long hierarchy_builds = 0;
        long long internal_pose_copies = 0;
    };
    const IkHalfTotals &ik_half_totals() const { return ik_half_totals_; }
    //   点名求这一帧的内容摘要（六个 sha256 与它们的合并）：唯一按请求算摘要的入口，调用方是
    //   content_digest 算子（scope=frame）。默认路径从不走到这里。
    TimelineFrameDigests named_frame_digest();

    //   把世界带到这一帧：游标站过去（一条手势覆盖到这里就结束），缓存答得了这一帧时世界不动，答不了时世界
    //   跑到它上面。移动游标只有这一个入口，两条移动帧的算子、播放那一格、读与装配都走它；失败看 last_error()。
    const TimelineFrameSample &go_to(FrameIndex frame);
    const TimelineFrameSample &advance();
    TimelineFrameState frame_state(FrameIndex frame) const;
    void set_named_frame_checks(bool on) { named_frame_checks_ = on; }
    int display_frame() const { return display_frame_; }
    int world_frame() const { return world_frame_; }
    bool world_starts_over() const { return world_policy_.starts_over(); }
    const ExportWorldPolicy &world_policy() const { return world_policy_; }
    WantedWorldInputs wanted_world_inputs() const;
    WorldRebuildReason advance_world_policy(FrameIndex seed_frame);
    PhysicsWorldReadings world_readings() const;
    PhysicsReportBuilds physics_report_builds() const;
    //   How many of the edits this session made were judged as reaching its world, and as not reaching it.
    long long world_edits_touched() const { return world_edits_touched_; }
    long long world_edits_untouched() const { return world_edits_untouched_; }
    //   What the edit that is being written names, so the world can answer whether it reaches it. One note, consumed
    //   by the refresh it belongs to: an edit nobody named is an edit of the whole model, and it reaches the world.
    void note_the_edit(PhysicsEditTouch touch) { the_edit_being_refreshed_ = std::move(touch); }
    //  镜头轨是场景自己的编辑数据：写它、删它、撤销重做它，物理世界那一格答的都是"碰不到"。
    void note_the_camera_track_edit(FrameIndex frame) override {
        PhysicsEditTouch touch;
        touch.scene_camera = true;
        touch.key_frame = frame;
        note_the_edit(touch);
    }
    PhysicsSnapshotReadings snapshot_readings() const;
    //   这一趟里"恢复了快照之后重放的帧数"之和：快照路径与逐帧重放的代价差由这一格说。
    long long replayed_after_snapshot() const { return derived_.world_rebuild.replayed_after_snapshot; }
    PreviewSwitchReadings switch_preview(WorldStartPoint point);
    PhysicsResetReadings reset_physics();
    bool continue_the_world_one_beat();

    //   手势覆盖：拖动与数值输入期间的那一条候选姿态。求值读它（动作之后、IK 与付与之前），它不进撤销栈、
    //   不进工程文件、导出里看不见。取消、切帧、切模型、切选择都清空它。
    void set_gesture_override(const GestureOverride &candidate);
    //   覆盖没了以后这一帧回到编辑数据的那一份姿态（取消与切选择都会走到这里），代价只有这一帧的一次重算：
    //   不推世界、不重放历史。
    void clear_gesture_override();
    //   把这一帧照着此刻的那一份姿态再算一遍（不推世界、不重放）。False = 这一帧没有可重算的驻留状态。
    bool republish_the_frame(FrameIndex frame);
    bool has_gesture_override() const { return gesture_.holds(); }
    const GestureOverride &gesture_override() const { return gesture_; }
    long long gesture_version() const { return gesture_version_; }
    //   拖动的一个显示帧：这一帧重算成候选姿态那一份。世界就站在这一帧时只把这一帧再算一遍（不推世界、
    //   不重放历史：实时预览的物理由节拍推进，导出预览的世界本来就不动）；不站在这一帧时走读到这一帧的
    //   那一条路。False = 这一帧没有可用的状态，理由进 problem。
    bool beat_the_gesture(FrameIndex frame, std::string *problem);

    //   The three conditions the same-frame fast path is legal under, one answer each. The frame is an
    //   argument so that a caller can ask about a frame the world is not on.
    struct SameFrameConditions {
        bool same_frame = false;
        bool edit_version_unchanged = false;
        //   手势覆盖换过一份，编好草的那一份驻留状态就不再是这一帧要的画面。
        bool gesture_unchanged = true;
        bool on_the_cursor = false;
        bool all_hold() const { return same_frame && edit_version_unchanged && gesture_unchanged && on_the_cursor; }
    };
    SameFrameConditions same_frame_conditions(FrameIndex frame) const;
    //   The models whose pose cannot come out of the resident state: that state was sampled at another frame, or
    //   that model's own edit data moved, or its IK half writes into its row. One entry per model, in scene
    //   order, 1 for "run its pose again"; an edit that names no model is answered with 1 for every model.
    std::vector<char> the_models_whose_pose_moved(FrameIndex frame) const;

    bool world_stands_on_the_cursor() const;
    //   世界那一侧的账：编辑数据或跨度在它跑过之后动过，它这一份结果就是旧的（与"世界站在哪一帧"是两件事）。
    //   世界那一份结果还答不答得了手上这份值：键是世界的投影发生了什么，不是"写完时有没有人替它标过一笔"。
    bool world_results_are_stale() const;
    //   这一帧此刻能不能由缓存作答（于是不必推世界）：身份还是今天这一个、世界结果不陈旧、它也对得上这份场景。
    bool the_frame_is_cached(FrameIndex frame) const;
    //   这一帧与世界的三种关系：世界算的就是这一帧、缓存答得了这一帧、还没算过。说"世界与游标"的那一句读它。
    enum class FrameStanding { TheWorldProducedIt, TheCacheAnswersIt, NotRunYet };
    FrameStanding standing_of(FrameIndex frame) const;
    //   世界与游标的关系只有一句话：移动帧的每一处判词都从这一处说，不各自写一份。
    std::string the_world_and_the_cursor_text() const;
    bool cache_enabled() const { return request_.frame_cache; }
    std::size_t cache_size() const { return derived_.frames.size(); }
    long long evaluations() const { return evaluations_; }
    long long world_steps() const;
    SeedPreroll seed_preroll() const { return seed_preroll_for(world_policy_.start(), world_profile_); }
    long long cache_hits() const { return cache_hits_; }
    long long cache_misses() const { return cache_misses_; }
    //   逐模型的命中与逐模型的失效，按场景次序各一格：一次作答对条目里每一份模型都成立，一次丢掉也是，
    //   于是这几行不是整批那两格的副本，它们答的是"哪一份模型"。log 非空时注入那一行写进它。
    std::vector<long long> cache_hits_by_model(std::vector<std::string> *log = nullptr) const;
    std::vector<long long> cache_invalidations_by_model(std::vector<std::string> *log = nullptr) const;
    long long rewinds() const { return derived_.world_rebuild.rewinds; }
    long long edit_records_written() const { return edit_records_written_; }
    const std::string &last_error() const { return last_error_; }
    const std::string &violation() const { return violation_; }
    const std::vector<std::string> &log() const { return log_; }
    //   这一份会话的姿态表：求值发布的那一份就住在这里。
    const PoseSet &poses() const { return poses_; }
    PoseSet &poses() { return poses_; }
    const SkeletonEvaluator &evaluator() const { return *evaluator_; }
    //   物理世界自己那一份报告（装配进去的刚体与关节）：没有步进器时是一份空报告。
    const PhysicsRunReport &physics_report() const {
        return owned_stepper_ != nullptr ? owned_stepper_->report(physics_model_sources_of(edit_, assets_), poses_)
                                         : empty_physics_run_report();
    }

    void skin_for_render(std::size_t instance) {
        if (evaluator_ != nullptr)
            evaluator_->skin(evaluation_model_sources_of(edit_, assets_), poses_, instance);
    }

    SceneCamera camera_at(FrameIndex frame) const;
    std::string camera_matrix_sha256(FrameIndex frame, float aspect) const;
    const std::string &camera_source() const { return edit_.camera_source(); }

    const EditorCamera &editor_camera() const { return editor_camera_; }
    void set_editor_camera(const EditorCamera &editor) { editor_camera_ = editor; }
    //   视角附着是这台机器的偏好，它住在机器层：会话只拿一个读者，不留第二份。附着着的时候视口用的就是
    //   场景相机这一帧的取景（键与候选那一处答案），关掉它就把取景交回编辑器相机。
    void set_the_view_attachment(std::function<bool()> reads) { view_attachment_ = std::move(reads); }
    bool the_view_is_attached() const { return view_attachment_ ? view_attachment_() : false; }
    //   取消附着那一刻把这一刻的取景（候选也在内）种进编辑器相机，于是画面不跳；候选随之丢掉，一个字节都不写。
    void hand_the_view_back_to_the_editor_camera();
    //   场景相机在这一帧的取景，只有这一处答案：镜头轨（没有键时是默认相机）之上盖着一条手势握着的候选。
    //   装配、拾取与相机图形那一条读数都读它，所以候选与键分家这种事没有第二个地方可以发生。
    SceneCamera scene_camera_only(FrameIndex frame) const {
        if (const GestureOverrideCamera *candidate = gesture_.camera_at();
            candidate != nullptr && candidate->camera.frame == frame)
            return SceneCamera{candidate->camera, false, "candidate"};
        return scene_camera_at(edit_.camera_keys(), camera_source(), frame);
    }
    std::size_t camera_keyframes() const { return edit_.camera_keys().size(); }
    float camera_aspect() const { return request_.camera_aspect; }

    EditStack &undo_stack() { return undo_stack_; }
    const EditStack &undo_stack() const { return undo_stack_; }
    std::size_t undo_depth() const { return undo_stack_.depth(); }
    std::size_t undo_cursor() const { return undo_stack_.cursor(); }
    std::string undo_top_serialized() const { return undo_stack_.top_serialized(); }
    long long undo_record_calls() const { return undo_stack_.record_calls(); }
    long long undo_dangling_deltas() const { return undo_stack_.dangling_deltas(); }

    //   这几个派生量按「哪一个模型」回答：当前模型就是选择里那一格，由调用者（GizmoSession / AppSession）
    //   把它传进来，会话不另存一格。撤销改的是这一笔自己点名的那一份，这一格只点名报哪一份模型的图变了
    //   没有（两份模型各自的图之间没有第二处账）。
    UndoOutcome undo(std::size_t model);
    UndoOutcome redo(std::size_t model);

    //   The post-edit door: the edit data of this model moved (the_edit_data_changed says whether the operator
    //   that ran names it as a change), so the derived quantities, the frame cache and the world are recomputed
    //   and this model's edit version moves with them.
    MotionRange refresh_after_edit(std::size_t model, bool the_edit_data_changed = true);

    //   The one edit a headless run can be asked for: one key, written through the same write-back seam the window
    //   writes through, on the first model whose skeleton has that bone. False = nothing was written (problem says
    //   why), and the session is left as it was.
    bool write_the_asked_edit(const TimelineEditKey &key, std::string *problem);

    void follow_the_current_model(std::size_t model);

    FrameIndex motion_end(std::size_t model) const {
        const MotionValue *motion = edit_.motion_of(model);
        return motion != nullptr ? motion->max_frame() : 0;
    }
    //   any key of any model or of the camera track carries, never earlier than the start. It is derived on every
    //   read, so nothing can store a second one.
    FrameIndex timeline_end() const;

    //   一份模型进场景的落点（装载、追加、重做都从这里过，落的是末尾）：它自己的 max_frame 由它自己的键算，
    //   没有身份的那一份（追加进来的）在这里拿到一个。撤销一次删除落的是记录里的那个下标，走 restore_the_model。
    //   请求点名的那份图也在这里装：图对账到一份模型上，所以"模型落进来"就是"图装上去"的那一个时刻。
    //   Where a model lands: the end of the order. The number is the pool's next one unless the value brings one
    //   (a model coming back from an undo carries its own). The graph the request named is installed by the same
    //   call: a graph is reconciled against the model it names, so "the model landed" is "the graph went on it".
    bool append_the_model(ModelValue model, std::size_t *index, EditDelta *delta, std::string *error);
    //   The loading door of one model file: read it, give it a number, land it at the end. Its source is written on
    //   its record; the session keeps no second cell saying which file this session's model came from.
    bool load_the_model(const std::string &file, std::size_t *index, std::string *error);
    //   The asset door: the same file loaded a second time in this session is not read, parsed or held twice.
    std::shared_ptr<const ModelAsset> bind_the_model_file(const std::string &file, std::string *error,
                                                          LoadStats *stats = nullptr);
    const ParsedAssetCache &assets() const { return assets_; }
    long long asset_parse_hits() const { return assets_.hits(); }
    AssetByteAccount asset_bytes_now() const { return asset_bytes_of(edit_, assets_, poses_); }
    std::vector<AssetSlotRow> asset_slots() const;
    std::vector<ModelAssetRow> model_asset_rows_now() const { return model_asset_rows(edit_, assets_); }
    //   The one place a model goes out (the delete gesture, undoing an append, redoing a delete): it names the
    //   position the caller named, and hands the whole value it took out to the caller when asked.
    bool remove_the_model(std::size_t model, ModelRemoveDelta *taken, std::string *problem);
    //   That value put back at the position it stood at (undoing a delete): its number, motion, static half, graph
    //   and record are its own; the asset comes back through the record's source path.
    std::size_t restore_the_model(const ModelRemoveDelta &taken);

    //   The order is edit data: one model moves to another position and nothing else about it moves. One call is one
    //   record (a gesture that changes nothing is refused by name).
    bool move_the_model(int identity, std::size_t to, std::string *problem);
    //   The one reading of the order: every model's number, in position order.
    std::vector<std::string> model_order() const;
    //   Where the model carrying that number stands; when none carries it, answers models().
    std::size_t index_of_the_model(int identity) const;
    //   The number of the model at that position ("#3"), which the status line and the order read.
    std::string model_identity_cell(std::size_t index) const;
    //   The identity of every model's own value, in position order: what a reading that says "which version of this
    //   model" means.
    std::vector<Identity> model_identities() const {
        std::vector<Identity> rows;
        rows.reserve(edit_.models());
        for (std::size_t at = 0; at < edit_.models(); at++) {
            const ModelValue *model = edit_.model_at(at);
            rows.push_back(model == nullptr ? Identity{} : model->identity());
        }
        return rows;
    }

    const CarrierVerdict &carrier() const { return carrier_; }

    //   工程文件里每一份模型各写自己那一张图（下标就是它住哪一格）。
    bool save_project(const std::string &path, std::size_t model, ProjectEvidence *evidence);
    //   这一份会话是从一份工程文件开出来的：那一格就是装载请求自己，不由工程里记了几份模型回答。
    bool from_project() const { return !request_.project_load_path.empty(); }
    //   第 index 个模型的身份：工程里写下的那一段，或者没有工程时读进来的那个文件。
    std::string model_reference(std::size_t index) const;
    const std::string &project_format() const { return edit_.project().format(); }
    int project_record_end() const { return edit_.project().end_record(); }
    int project_frame() const { return edit_.project().viewport().frame; }

    //   这一份模型自己的动作落成 VMD 字节：那一份的骨与形态，镜头轨不在里面（它是场景的，另有 write_camera_bytes）。
    bool write_motion_bytes(std::size_t model, std::vector<std::uint8_t> *out, std::string *error);
    //   场景自己那一条镜头轨落成 VMD 字节：只有镜头键，骨与形态 0 条。
    bool write_camera_bytes(std::vector<std::uint8_t> *out, std::string *error);
    ProjectEvidence project_evidence(std::size_t model) const;

  private:
    //   The graph half a reader gets when the document carries none: what that model's own PMX IK derives, kept by
    //   the model value's identity and the asset the derivation read. It is derived data, never edit data.
    struct DerivedGraph {
        Identity model_identity;
        const ModelAsset *asset = nullptr;
        std::shared_ptr<const IkConstraintGraph> graph;
        std::string text;
    };
    //   The parsed graph of the document's own cell: the evaluation half reads this one, because a graph derived from
    //   a model carries no controller constraint and so nothing of it can be applied to a pose.
    const IkConstraintGraph *the_document_graph(std::size_t model) const;
    const DerivedGraph *the_derived_graph(std::size_t model) const;
    //   游标的唯一落点：换帧都从这里过，于是"一次换帧对一条手势覆盖做了什么"只写着一份，游标一动就丢候选姿态。
    void stand_on(FrameIndex frame);
    bool frame_in_live_range(FrameIndex frame) const;
    std::string out_of_range_text(FrameIndex frame) const;
    bool seek_world(FrameIndex target, TimelineFrameSample *sample);
    //   后退只有一处答案：世界还在内存里就恢复最近的那份快照、只重放尾段；够不着快照就从起始帧重建。
    //   返回要重放的第一帧，restored 交出恢复的那一份快照的帧号（-1 = 没恢复，要重建）。
    FrameIndex put_the_world_back(FrameIndex target, FrameIndex *restored);
    //   世界要不要留快照只有一处答案：请求点名的那一格，加上"这条预览会不会往回走"。
    void apply_world_snapshots();
    //   这一请求之后世界自己那几格账：一个投影，不另存一份。
    void name_the_world_account(TimelineFrameSample &sample) const;
    //   重放过的每一帧都记一笔"这一帧第一次到达时的字节"：快照路径靠它自证那一帧还是那一帧。
    //   false = 这一帧与记录不符（记录不被覆盖，第一次那一份才是判据）。
    bool note_the_replayed_frame(FrameIndex frame, FrameIndex *mismatch);
    TimelineFrameDigests digest_frame();
    //   廉价的姿态水印（每根骨 7 个 float + 两个标志，不蒙皮）：这一帧的姿态变了没有。
    std::string pose_watermark() const;
    //   这一份摘要的键：那个唯一的编辑版本，加上逐模型的号（两者出自同一个写点）。场景里任何一处被摘要的
    //   字节动了，这两个号里至少有一个跟着动，所以键变了就是值可能变了。
    TimelineFrameIdentity frame_identity_cells(FrameIndex frame) const;
    //   The cache answers this frame: the pose this session hands out becomes the entry's one (its bones, its
    //   morph weights, its skinning and the pose channel it published), and the world stays where it stands.
    bool hold_the_cached_frame(const FrameCacheEntry &entry);
    //   The cache's only writing point: what this trip evaluated for that frame, with the skinning it needs and
    //   the pose channel it published.
    void remember_the_frame_in_the_cache(FrameIndex frame, const TimelineFrameIdentity &identity,
                                         const std::string &pose_sha256, bool physics_advanced);
    //   条目里逐模型那一半的身份，按场景次序：模型自己的号与它自己那份编辑数据的版本。
    std::vector<FrameCacheModelKey> the_model_keys_of_this_beat() const;
    //   这一拍问缓存的那一帧：整批共有的那几格与逐模型那一半，一次问出来的东西是一份。
    FrameCacheBeatKey the_frame_cache_beat_key(FrameIndex frame) const;
    //   这一帧那条还站着的条目已经答不了了：这一拍答得出来的模型各算一次命中，答不出来的各算一次失效。
    void count_the_models_the_cache_invalidated(FrameIndex frame, const FrameCacheBeatKey &beat);
    void apply_world_input_injection(FrameIndex frame);
    //   Whether the edit being refreshed reaches the world: the one answer both previews read.
    bool the_edit_at_hand_reaches_the_world();
    void apply_seed_preroll();
    //   覆盖本身丢掉（不带那一帧的重算）：用户换了帧（stand_on）与换模型走这一处，它们紧接着就要算别的。
    void drop_the_gesture();
    //   The one place a frame's own notebook entry (its pose watermark) is written: reaching the frame and
    //   publishing it again are the same fact about it.
    void note_the_frame_as_reached(FrameIndex frame, const TimelineFrameIdentity &identity,
                                   const std::string &pose_sha256, bool physics_advanced);
    //   求值之后、蒙皮之前：把这一帧交给 eval/ik_apply（只解 source=kController 的那几条）。求值每算一帧
    //   都要经过它，于是拖动、播放、换帧看到的画面是同一个解。
    void run_the_ik_half(FrameIndex frame);
    UndoOutcome redo_or_undo(bool undo_direction, std::size_t model);
    //   时间轴那几格派生量的唯一重算点：编辑之后与换模型之后都走这里，两个入口只差日志里那一个词。
    MotionRange recompute_the_range(std::size_t model, const std::string &why, bool the_edit_data_changed);
    //   只重算数字（哪一份动作的末尾、live range 到哪里）：编辑之后要连缓存与世界一起作废，换模型不要。
    MotionRange recompute_the_numbers(std::size_t model);

    FrameIndex true_max_key_frame(std::size_t model) const;
    //   全部模型的键条数之和。
    std::size_t bone_keys() const;
    std::size_t morph_keys() const;
    //   镜头轨自己那最后一个键：末尾是按键算出来的，这一半由装镜头轨那道门带进来。
    FrameIndex camera_track_max_frame() const;
    //   不读哪一份"当前模型"，也不读文件里那两格诊断记录。
    FrameIndex live_end_frame() const;
    //   The gesture's only advancing point: the candidate changes, and the version with it.
    void put_the_gesture(const GestureOverride &candidate);
    //   The resident state's only advancing point: what it was made with, recorded in one place.
    void the_resident_state_holds_this_version();
    //   The session's generation's only advancing point: open() and switch_profile() both replace the evaluator.
    void begin_a_new_session_generation();
    //   三处一起挪的那一处：场景的模型向量、逐模型那一格约束图、工程文件里按位置写的那一段。
    void move_the_model_slot(std::size_t from, std::size_t to);
    void fill_project_document(const std::string &path, std::size_t model, ProjectDocument *doc) const;

    TimelineRequest request_;
    TimelineRun meta_;
    //   The one input an edit changes: every fact an edit can change, and nothing an edit can only derive.
    EditData edit_;
    //   这一次会话解析过的资产：只活这一次会话（open() 重开时清空）。
    ParsedAssetCache assets_;
    EditorCamera editor_camera_;
    std::function<bool()> view_attachment_;
    EditStack undo_stack_;
    CarrierVerdict carrier_;
    std::unique_ptr<PhysicsStepper> owned_stepper_;
    PhysicsProfile world_profile_;
    std::unique_ptr<SkeletonEvaluator> evaluator_;
    PoseSet poses_;
    //   派生量一格都不在这张成员表上：帧缓存、每一帧的记名、一切拼好的读数、世界重建的账都住在宿主那一份存储里。
    DerivedStore &derived_;
    std::vector<std::string> log_;
    int display_frame_ = -1;
    int world_frame_ = -1;
    bool world_results_stale_ = false;
    //   画面已经换过、世界还没读过它：下一次推拍时先把它写回姿态通道，再按通道摆锚。
    //   世界只在拍上读通道，所以通道也只在拍上往前走。
    bool the_channel_is_behind_the_picture_ = false;
    bool named_frame_checks_ = false;
    std::string inject_world_input_mode_ = "none";
    FrameIndex inject_world_input_frame_ = -1;
    bool injected_world_input_ = false;
    ExportWorldPolicy world_policy_{WorldStartPoint::StartFrame};
    long long evaluations_ = 0;
    long long cache_hits_ = 0;
    long long cache_misses_ = 0;
    long long world_edits_touched_ = 0;
    long long world_edits_untouched_ = 0;
    //   The edit the next refresh is about.
    PhysicsEditTouch the_edit_being_refreshed_;
    //   重放过的每一帧第一次算出来时的姿态水印：只给快照那条路的自证用。
    std::map<FrameIndex, std::string> replay_watermarks_;
    long long edit_records_written_ = 0;
    std::string last_error_;
    std::string violation_;
    bool the_load_is_finished_ = false;
    //   The identity the resident state of the evaluator was made with: the fast path is legal only while that is
    //   still the identity of the edit data (and, one model at a time, of that model's own value).
    Identity resident_edit_identity_;
    std::vector<Identity> resident_model_identities_;
    //   世界写过的那一回站在哪一份投影上：它与手上这份值的投影不同，就是世界那一份已经旧了。
    Identity world_projection_;
    bool history_closed_ = false;
    //   One entry per model position: the derived graph that position answers with, and the key it was derived for.
    mutable std::vector<DerivedGraph> derived_graphs_;
    mutable std::vector<std::pair<std::size_t, std::string>> log_parse_problems_;
    GestureOverride gesture_;
    IkApplyReadings ik_half_;
    IkHalfTotals ik_half_totals_;
    long long gesture_version_ = 0;
    long long resident_gesture_version_ = 0;
    long long session_sequence_ = 0;
    TimelineFrameSample scratch_;
};

//   一条命令点名要装进来的那两份文件。它不是会话的事实：会话把模型的来源与它动作的来源各写在实例上，
//   自己一格路径也不留；这两格只是"这一次调用读哪两个文件"。
struct SessionFiles {
    std::string model;
    std::string motion;
};

//   一次装载是几次调用：先开会话（或打开一份工程），再把这两份文件各自走自己的门——模型进池，
//   动作落在它身上，它的镜头轨落在场景上。开会话与装模型不是一条路。
bool open_and_load(TimelineSession &session, const TimelineRequest &request, const SessionFiles &files,
                   std::string *error);

//   世界与求值读到的那几片叶子，按名字点出来：每一份模型的运动与它那一半静态事实、模型的顺序、物理档、
//   工程的其它段。镜头轨不在里面 —— 它不驱动任何一根骨，于是写一条镜头键不会让世界换键。
Identity the_projection_the_world_reads(const EditData &edit);

//   图要挂在某一份模型上：点了图却没点模型的那一条调用，它就没有地方可挂。说这一句的地方只此一处。
std::string graph_has_no_model_to_hang_on(const TimelineRequest &request, const std::string &model_file);

}
}
