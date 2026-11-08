// 物理侧不许自己累加时间：绝不让 Bullet 走 maxSubSteps 那条路。

#pragma once

#include "core/physics_report.h"
#include "core/physics_snapshot.h"
#include "core/pose_set.h"
#include "core/model_asset.h"

#include <string>
#include <vector>

namespace mmdm {

//   One model as a physics call reads it, aligned with the model index the world numbers its bindings by: the shared
//   asset its rigid bodies, joints and skeleton come from, the motion value an edit against it is judged by, and the
//   static transform the world places it by. A caller builds this table per call out of what it owns; the stepper
//   keeps none of it -- what it keeps is the world those inputs built.
struct PhysicsModelSource {
    const ModelAsset *asset = nullptr;
    const MotionValue *motion = nullptr;
    InstanceTransform transform;
};

struct PhysicsStepContext {
    FrameIndex frame = 0;
    int substep_index = 0;
    int substep_count = 0;
    double step_seconds = 0.0;
};

inline const PhysicsRunReport &empty_physics_run_report() {
    static const PhysicsRunReport report;
    return report;
}

struct PhysicsWorldInputSwap {
    bool has_gravity = false;
    Vec3 gravity;
    bool has_profile_identity = false;
    std::string profile_identity;
};

// The two points of a run a joint box snapshot is named after: the end of the pre-roll and the end of the first
// visible frame.
enum class PhysicsBoxPoint { PrerollEnd, StartFrame };

struct PhysicsWorldReadings {
    bool has_world = false;
    // How many times this stepper has built its world: a world that is rebuilt counts again, and this number is
    // answered without building anything.
    long long world_builds = 0;
    FrameIndex world_frame = -1;
    long long steps = 0;
    long long steps_at_frame_begin = 0;
    std::uint64_t built_inputs_digest = 0;
    int substeps = 0;
    double step_seconds = 0.0;
    bool advanced_this_frame = false;
    // The bones that carry at least one of this world's rigid bodies (a model it holds none for is not physics's
    // business, so neither its bones nor itself are counted here), and how many models it holds none for.
    long long bones_touched = 0;
    long long models_skipped = 0;
    // What this world has paid so far: the host bone rows its pre-roll interpolation has read (a model it holds no
    // body for has none), the box snapshots it has built, and -- behind those -- the joint geometry they are made of.
    // All three count the world's whole life, and the last two stay 0 while nobody asks for a named reading.
    long long preroll_bone_reads = 0;
    long long box_snapshots = 0;
    long long joint_geometry_builds = 0;
    long long joint_geometry_reuses = 0;
};

// How many times each family of the run report was built: one per row, and every family is built when somebody asks
// for the report -- never with the world. Asking for these numbers builds nothing.
struct PhysicsReportBuilds {
    long long bodies = 0;
    long long joints = 0;
    long long bones = 0;
};

//   The rigid bodies those assets declare, answered without building a report (one row per body the report would
//   hold): this is the count-only entry point, and report() is the one that builds the rows.
inline std::size_t physics_body_count(const std::vector<PhysicsModelSource> &models) {
    std::size_t count = 0;
    for (const PhysicsModelSource &model : models)
        count += model.asset->rigid_bodies.size();
    return count;
}

struct PhysicsWorldRebuildNote {
    FrameIndex previous_frame = -1;
    std::uint64_t previous_inputs_digest = 0;
    std::uint64_t wanted_inputs_digest = 0;
    //   One of the inputs that digest names: the gravity the world is built with from here on.
    Vec3 wanted_gravity;
};

//   What one edit names: the model it writes in, the bone or the morph it names, and the frame its key lands on
//   (key_frame < 0: the edit names no key). An edit that names neither a bone nor a morph can have changed anything
//   in that model, so the world answers about it the conservative way - except an edit of the scene's camera track,
//   which names no model and moves no bone at all.
struct PhysicsEditTouch {
    std::size_t model = 0;
    std::string bone;
    std::string morph;
    FrameIndex key_frame = -1;
    bool scene_camera = false;
};

class PhysicsStepper {
  public:
    virtual ~PhysicsStepper() = default;

    virtual void build_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                             FrameIndex seed_frame) = 0;

    virtual void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) = 0;

    virtual void reset_world() = 0;

    virtual void preroll(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) = 0;

    virtual void begin_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame) = 0;

    virtual void substep(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                         const PhysicsStepContext &context) = 0;

    virtual void end_frame(const std::vector<PhysicsModelSource> &models, PoseSet &poses, FrameIndex frame) = 0;

    virtual void continue_substeps(const std::vector<PhysicsModelSource> &models, PoseSet &poses, int count,
                                   double step_seconds) = 0;

    //   世界读的是姿态通道：同一帧的姿态又算了一遍（拖动、数值输入）时，通道在帧号不变的情况下前进了一格，
    //   而这一拍要按它摆锚。摆的那一份逐位没动就一次也不摆。不读姿态的 stepper 什么也不做。
    virtual void place_the_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
        (void)models;
        (void)poses;
    }

    //   The report is built out of the world and of the models and the pose channel it was built on: the world is
    //   asked for it after the frame that produced it, so those two arrive with the question instead of being kept.
    virtual const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &models,
                                           const PoseSet &poses) const = 0;
    virtual PhysicsWorldReadings readings() const = 0;
    virtual PhysicsReportBuilds report_builds() const { return PhysicsReportBuilds{}; }

    //   The named feasibility reading of a point this run has reached: the poses the world was holding there, run
    //   through the joint geometry of the assets. Asking is what builds it, and asking twice builds once.
    virtual PhysicsFeasibilitySnapshot feasibility(const std::vector<PhysicsModelSource> &models,
                                                   PhysicsBoxPoint point) const {
        (void)models;
        (void)point;
        return PhysicsFeasibilitySnapshot{};
    }

    //   Whether an edit can have moved what this world has already computed: the bones it drives and the ones above
    //   them (a driven bone inherits its ancestors' transforms), the morphs that drive one of those, and -- for a key
    //   that lies after the frame the world has walked -- whether that key can still move a frame the world has used.
    virtual bool does_this_edit_reach_the_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                                const PhysicsEditTouch &touch, FrameIndex world_frame) const {
        (void)models;
        (void)poses;
        (void)touch;
        (void)world_frame;
        return false;
    }

    virtual void set_substeps(int substeps) { (void)substeps; }

    virtual void set_seed_preroll(int blend_steps, int hold_steps) {
        (void)blend_steps;
        (void)hold_steps;
    }

    virtual void inject_world_inputs(const PhysicsWorldInputSwap &swap) { (void)swap; }

    virtual long long steps() const { return 0; }
    virtual bool last_frame_advanced() const { return false; }
    virtual PhysicsContactStats contacts() const { return PhysicsContactStats{}; }
    virtual void current_body_samples(std::vector<PhysicsBodySample> &out) const { out.clear(); }

    // The two holes a world state travels through: every number the world holds that also has a setter. The pose
    // table is a parameter because the pose channel a frame wrote back into is part of that state; what a snapshot
    // reads is the number of models the world was built on, and what a restore writes is the pose and nothing else.
    virtual void capture_world_snapshot(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                        PhysicsWorldSnapshot &out) const {
        (void)models;
        (void)poses;
        out = PhysicsWorldSnapshot{};
    }
    virtual bool restore_world_snapshot(PoseSet &poses, const PhysicsWorldSnapshot &snapshot) {
        (void)poses;
        (void)snapshot;
        return false;
    }
    // Whether a snapshot strictly before the target is there to put the world back on.
    virtual bool can_rewind_to(FrameIndex target) const {
        (void)target;
        return false;
    }
    // Puts the world back on the newest snapshot strictly before the target and answers its frame (-1: none).
    virtual FrameIndex restore_nearest_snapshot(PoseSet &poses, FrameIndex target) {
        (void)poses;
        (void)target;
        return -1;
    }
    virtual PhysicsSnapshotReadings snapshot_readings() const { return PhysicsSnapshotReadings{}; }
    virtual void set_world_snapshots(bool on) { (void)on; }
};

class NullPhysicsStepper final : public PhysicsStepper {
  public:
    void build_world(const std::vector<PhysicsModelSource> &, const PoseSet &, FrameIndex) override {}
    void request_rebuild(FrameIndex, const PhysicsWorldRebuildNote &) override {}
    void reset_world() override {}
    void preroll(const std::vector<PhysicsModelSource> &, const PoseSet &) override {}
    void set_substeps(int) override {}
    void begin_frame(const std::vector<PhysicsModelSource> &, const PoseSet &, FrameIndex) override {}
    void substep(const std::vector<PhysicsModelSource> &, const PoseSet &, const PhysicsStepContext &) override {}
    void end_frame(const std::vector<PhysicsModelSource> &, PoseSet &, FrameIndex) override {}
    void continue_substeps(const std::vector<PhysicsModelSource> &, PoseSet &, int, double) override {}
    const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &, const PoseSet &) const override {
        return empty_physics_run_report();
    }
    PhysicsWorldReadings readings() const override { return PhysicsWorldReadings{}; }
};

}
