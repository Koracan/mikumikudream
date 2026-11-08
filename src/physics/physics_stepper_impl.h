#pragma once

#include "core/physics_stepper.h"
#include "core/physics_profile.h"

#include <memory>
#include <string>
#include <vector>

namespace mmdm {

class BulletPhysicsStepper final : public PhysicsStepper {
  public:
    BulletPhysicsStepper(const PhysicsProfile &profile, Vec3 gravity);
    ~BulletPhysicsStepper() override;

    void build_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                     FrameIndex seed_frame) override;
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) override;
    void reset_world() override;
    void preroll(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) override;
    void begin_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame) override;
    void substep(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                 const PhysicsStepContext &context) override;
    void end_frame(const std::vector<PhysicsModelSource> &models, PoseSet &poses, FrameIndex frame) override;
    void continue_substeps(const std::vector<PhysicsModelSource> &models, PoseSet &poses, int count,
                           double step_seconds) override;
    void place_the_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) override;
    const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) const override;
    PhysicsWorldReadings readings() const override;
    PhysicsReportBuilds report_builds() const override;
    PhysicsFeasibilitySnapshot feasibility(const std::vector<PhysicsModelSource> &models,
                                           PhysicsBoxPoint point) const override;
    bool does_this_edit_reach_the_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                        const PhysicsEditTouch &touch, FrameIndex world_frame) const override;

    void set_substeps(int substeps) override;
    void set_seed_preroll(int blend_steps, int hold_steps) override;
    void inject_world_inputs(const PhysicsWorldInputSwap &swap) override;

    int substeps() const;
    long long steps() const override;
    double step_seconds() const { return step_seconds_; }

    bool last_frame_advanced() const override;

    void current_body_samples(std::vector<PhysicsBodySample> &out) const override;
    PhysicsContactStats contacts() const override;

    void capture_world_snapshot(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                PhysicsWorldSnapshot &out) const override;
    bool restore_world_snapshot(PoseSet &poses, const PhysicsWorldSnapshot &snapshot) override;
    bool can_rewind_to(FrameIndex target) const override;
    FrameIndex restore_nearest_snapshot(PoseSet &poses, FrameIndex target) override;
    PhysicsSnapshotReadings snapshot_readings() const override;
    void set_world_snapshots(bool on) override;

  private:
    void perform_rebuild(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex seed_frame,
                         const PhysicsWorldRebuildNote &note);
    PhysicsProfile seeded_profile() const;
    void capture_bone_names(const std::vector<PhysicsModelSource> &models);
    void build_bone_report(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) const;
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    //   The gravity this world is built with: not a second copy of the document's cell, but the world input that
    //   cell resolved into when the world was (last) built.
    Vec3 gravity_;
    mutable PhysicsRunReport report_;
    double step_seconds_ = 0.0;
    int seed_preroll_blend_ = 0;
    int seed_preroll_hold_ = 0;
    bool rebuild_pending_ = false;
    FrameIndex rebuild_seed_frame_ = -1;
    PhysicsWorldRebuildNote rebuild_note_;
    std::vector<std::vector<std::string>> bone_names_;
    mutable long long bone_report_builds_ = 0;
    mutable bool bone_report_dirty_ = true;
    mutable bool bone_state_at_frame_end_ = false;
};

}
