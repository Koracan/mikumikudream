#pragma once

#include "core/physics_report.h"
#include "core/physics_stepper.h"
#include "core/scene.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"

#include <cmath>
#include <cstdint>
#include <limits>
#include <string>

namespace mmdm {

void build_three_modes_scene(Scene &scene);
void build_clamp_scene(Scene &scene);
void build_extremes_scene(Scene &scene);
void build_chain_clean_scene(Scene &scene);
void build_pendulum_static_scene(Scene &scene);
void build_collision_demo_scene(Scene &scene);

class SubstepInjector final : public PhysicsStepper {
  public:
    SubstepInjector(PhysicsStepper &inner, std::string mode, int substeps, double step_seconds)
        : inner_(inner), mode_(std::move(mode)), substeps_(substeps > 0 ? substeps : 1), step_seconds_(step_seconds) {}

    void set_substeps(int substeps) override {
        substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    void begin_frame(Scene &scene, FrameIndex frame) override {
        if (mode_ == "no-begin-frame" && !injected_) {
            injected_ = true;
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = 0;
            context.substep_count = substeps_;
            context.step_seconds = step_seconds_;
            inner_.substep(scene, context);
        }
        inner_.begin_frame(scene, frame);
    }

    void substep(Scene &scene, const PhysicsStepContext &context) override {
        if (!injected_ && mode_ != "none") {
            injected_ = true;
            PhysicsStepContext illegal = context;
            if (mode_ == "bad-range") {
                illegal.substep_index = illegal.substep_count;
            } else if (mode_ == "bad-step-seconds") {
                illegal.step_seconds = context.step_seconds * 1.5;
            } else if (mode_ == "zero-step-seconds") {
                illegal.step_seconds = 0.0;
            } else if (mode_ == "plus-one-ulp") {
                illegal.step_seconds = std::nextafter(context.step_seconds, std::numeric_limits<double>::infinity());
            }
            inner_.substep(scene, illegal);
            return;
        }
        inner_.substep(scene, context);
    }

    void end_frame(Scene &scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene &scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    void build_world(Scene &scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene &scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }
    PhysicsReportBuilds report_builds() const override { return inner_.report_builds(); }

    const PhysicsRunReport &report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample> &out) const override { inner_.current_body_samples(out); }

    void capture_world_snapshot(const Scene &scene, PhysicsWorldSnapshot &out) const override {
        inner_.capture_world_snapshot(scene, out);
    }
    bool restore_world_snapshot(Scene &scene, const PhysicsWorldSnapshot &snapshot) override {
        return inner_.restore_world_snapshot(scene, snapshot);
    }
    bool can_rewind_to(FrameIndex target) const override { return inner_.can_rewind_to(target); }
    FrameIndex restore_nearest_snapshot(Scene &scene, FrameIndex target) override {
        return inner_.restore_nearest_snapshot(scene, target);
    }
    PhysicsSnapshotReadings snapshot_readings() const override { return inner_.snapshot_readings(); }
    void set_world_snapshots(bool on) override { return inner_.set_world_snapshots(on); }

  private:
    PhysicsStepper &inner_;
    std::string mode_;
    int substeps_ = 2;
    double step_seconds_ = 0.0;
    bool injected_ = false;
};

class InputChangeInjector final : public PhysicsStepper {
  public:
    InputChangeInjector(PhysicsStepper &inner, std::string mode, FrameIndex inject_frame, const PhysicsProfile &profile,
                        int substeps, const Scene &scene)
        : inner_(inner), mode_(std::move(mode)), inject_frame_(inject_frame), profile_(profile),
          substeps_(substeps > 0 ? substeps : 1) {
        before_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
        if (mode_ == "gravity") {
            swap_.has_gravity = true;
            swap_.gravity = profile_.gravity;
            swap_.gravity.y += 20.0f;
            profile_.gravity = swap_.gravity;
        } else if (mode_ == "substeps") {
            substeps_ += 1;
        } else if (mode_ == "profile-identity") {
            swap_.has_profile_identity = true;
            swap_.profile_identity = profile_.name + "+injected";
            profile_.name = swap_.profile_identity;
        }
        after_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
    }

    void set_substeps(int substeps) override {
        if (mode_ != "substeps")
            substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    void begin_frame(Scene &scene, FrameIndex frame) override {
        if (applied_)
            apply_once();
        inner_.begin_frame(scene, frame);
        if (!applied_ && frame >= inject_frame_) {
            applied_ = true;
            apply_once();
            if (after_digest_ != before_digest_) {
                PhysicsWorldReadings before = inner_.readings();
                PhysicsWorldRebuildNote note;
                note.previous_frame = before.world_frame;
                note.previous_inputs_digest = before.built_inputs_digest;
                note.wanted_inputs_digest = after_digest_;
                inner_.request_rebuild(frame, note);
            }
            inner_.begin_frame(scene, frame);
            rewound_ = inner_.report().world_rewound;
            observed_ = true;
        }
    }

    void substep(Scene &scene, const PhysicsStepContext &context) override { inner_.substep(scene, context); }

    void end_frame(Scene &scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene &scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    void build_world(Scene &scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene &scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }
    PhysicsReportBuilds report_builds() const override { return inner_.report_builds(); }

    const PhysicsRunReport &report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample> &out) const override { inner_.current_body_samples(out); }

    void capture_world_snapshot(const Scene &scene, PhysicsWorldSnapshot &out) const override {
        inner_.capture_world_snapshot(scene, out);
    }
    bool restore_world_snapshot(Scene &scene, const PhysicsWorldSnapshot &snapshot) override {
        return inner_.restore_world_snapshot(scene, snapshot);
    }
    bool can_rewind_to(FrameIndex target) const override { return inner_.can_rewind_to(target); }
    FrameIndex restore_nearest_snapshot(Scene &scene, FrameIndex target) override {
        return inner_.restore_nearest_snapshot(scene, target);
    }
    PhysicsSnapshotReadings snapshot_readings() const override { return inner_.snapshot_readings(); }
    void set_world_snapshots(bool on) override { return inner_.set_world_snapshots(on); }

    bool observed() const { return observed_; }
    bool rewound() const { return rewound_; }
    FrameIndex inject_frame() const { return inject_frame_; }
    std::uint64_t before_digest() const { return before_digest_; }
    std::uint64_t after_digest() const { return after_digest_; }

  private:
    void apply_once() {
        if (mode_ == "substeps") {
            inner_.set_substeps(substeps_);
            return;
        }
        if (mode_ != "none")
            inner_.inject_world_inputs(swap_);
    }

    PhysicsStepper &inner_;
    std::string mode_;
    FrameIndex inject_frame_ = 0;
    PhysicsProfile profile_;
    int substeps_ = 1;
    PhysicsWorldInputSwap swap_;
    std::uint64_t before_digest_ = 0;
    std::uint64_t after_digest_ = 0;
    bool applied_ = false;
    bool observed_ = false;
    bool rewound_ = false;
};

}
