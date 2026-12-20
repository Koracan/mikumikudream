#include "physics/physics_stepper_impl.h"

#include "core/text_builder.h"
#include "physics/math.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_warning.h"

#include <btBulletDynamicsCommon.h>

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <set>
#include <string>
#include <string_view>

#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

std::uint64_t BulletPhysicsStepper::Impl::current_world_digest(const std::vector<PhysicsModelSource> &models,
                                                               const PhysicsProfile &profile,
                                                               const Vec3 &gravity) const {
    return physics_world_digest(resolve_physics_inputs(profile, profile.preroll, substeps, gravity), models);
}

BulletPhysicsStepper::BulletPhysicsStepper(const PhysicsProfile &profile, Vec3 gravity)
    : impl_(new Impl()), profile_(profile), gravity_(gravity) {
    impl_->substeps = profile_.substeps;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    seed_preroll_ = profile_.preroll;
}

BulletPhysicsStepper::~BulletPhysicsStepper() = default;

int BulletPhysicsStepper::substeps() const { return impl_->substeps; }

long long BulletPhysicsStepper::steps() const { return impl_->steps; }

void BulletPhysicsStepper::set_substeps(int substeps) {
    impl_->substeps = substeps > 0 ? substeps : 1;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
}

void BulletPhysicsStepper::set_seed_preroll(const PhysicsPrerollSettings &preroll) { seed_preroll_ = preroll; }

PhysicsSettlingReport BulletPhysicsStepper::settling() const { return report_.settling; }

PhysicsProfile BulletPhysicsStepper::seeded_profile() const {
    PhysicsProfile seeded = profile_;
    seeded.preroll = seed_preroll_;
    return seeded;
}

bool BulletPhysicsStepper::last_frame_advanced() const { return impl_ != nullptr && impl_->advanced_this_frame; }

void BulletPhysicsStepper::build_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                       FrameIndex seed_frame) {
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->seed_frame = seed_frame;
    impl_->build(models, poses, seeded_profile(), gravity_, report_);
    impl_->built_digest = impl_->current_world_digest(models, seeded_profile(), gravity_);
    report_.warnings = impl_->warnings;
    report_.steps = impl_->steps;
    capture_bone_names(models);
    bone_report_dirty_ = true;
    bone_state_at_frame_end_ = false;
    report_.bone_report_builds = bone_report_builds_;
}

void BulletPhysicsStepper::perform_rebuild(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                           FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) {
    impl_->reset_world();
    impl_->has_last_frame = false;
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->steps = 0;
    impl_->seed_frame = seed_frame;
    gravity_ = note.wanted_gravity;
    impl_->build(models, poses, seeded_profile(), gravity_, report_);
    impl_->built_digest = impl_->current_world_digest(models, seeded_profile(), gravity_);
    capture_bone_names(models);
    bone_report_dirty_ = true;
    bone_state_at_frame_end_ = false;
    report_.bone_report_builds = bone_report_builds_;
    report_.world_rewound = note.previous_frame >= 0;
    if (note.previous_frame < 0) {
        impl_->warn_once(WarningKey::world(WarningKind::WorldFirstBuild), [&](TextBuilder &out) {
            out.literal("physics world built at frame ")
                .integer(seed_frame)
                .literal(" on an explicit request: there was no world before this one, so nothing was discarded and "
                         "no rewind happened (this is a first build, not a rebuild)");
        });
    } else if (seed_frame < note.previous_frame) {
        impl_->warn_once(WarningKey::world(WarningKind::WorldRewound), [&](TextBuilder &out) {
            out.literal("physics world rewound: evaluate restarted at frame ")
                .integer(seed_frame)
                .literal(" but the previous frame was ")
                .integer(note.previous_frame)
                .literal(", so the physics world was rebuilt from its initial state (this pass therefore reproduces "
                         "a first pass over the same frames bit-for-bit; discarding the world state is the whole "
                         "point of the rewind)");
        });
    } else {
        impl_->warn_once(WarningKey::world(WarningKind::WorldInputsChanged), [&](TextBuilder &out) {
            out.literal("physics world rebuilt at frame ")
                .integer(seed_frame)
                .literal(": the world inputs it was built with are not the ones asked for now (world inputs ")
                .integer(static_cast<long long>(note.previous_inputs_digest))
                .literal(" -> ")
                .integer(static_cast<long long>(note.wanted_inputs_digest))
                .literal("; the frame number did not go backwards, it was ")
                .integer(note.previous_frame)
                .literal("), so the world was discarded and rebuilt from its initial state under the new inputs -- "
                         "this pass therefore reproduces a first pass under them bit-for-bit");
        });
    }
}

void BulletPhysicsStepper::request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) {
    rebuild_pending_ = true;
    rebuild_seed_frame_ = seed_frame;
    rebuild_note_ = note;
}

void BulletPhysicsStepper::reset_world() {
    impl_->reset_world();
    bone_names_.clear();
    bone_report_dirty_ = true;
    bone_state_at_frame_end_ = false;
}

void BulletPhysicsStepper::Impl::begin_transition(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                                  FrameIndex frame, PhysicsRunReport &report) {
    last_frame = frame;
    has_last_frame = true;
    advanced_this_frame = false;
    steps_at_begin_frame = steps;
    refresh_bone_poses(models, poses);
    place_kinematic_bodies();
    report.steps = steps;
    report.warnings = warnings;
}

void BulletPhysicsStepper::begin_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                       FrameIndex frame) {
    if (rebuild_pending_) {
        rebuild_pending_ = false;
        perform_rebuild(models, poses, rebuild_seed_frame_, rebuild_note_);
    }
    if (!impl_->current_state)
        build_world(models, poses, frame);
    if (bone_names_.size() != models.size())
        capture_bone_names(models);
    if (!impl_->build_frame(models, poses, seeded_profile(), gravity_, *impl_->current_state, report_)) {
        impl_->current_state.reset();
        build_world(models, poses, frame);
        if (!impl_->build_frame(models, poses, seeded_profile(), gravity_, *impl_->current_state, report_))
            return;
    }
    impl_->begin_transition(models, poses, frame, report_);
    bone_state_at_frame_end_ = false;
}

void BulletPhysicsStepper::place_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
    if (rebuild_pending_ || !impl_->built)
        return;
    impl_->place_anchors(models, poses);
}

void BulletPhysicsStepper::continue_substeps(const std::vector<PhysicsModelSource> &models, PoseSet &poses, int count,
                                             double step_seconds) {
    if (count <= 0)
        return;
    if (!impl_->current_state) {
        impl_->warn_once(WarningKey::world(WarningKind::ContinueWithoutWorld), [](TextBuilder &out) {
            out.literal("continue_substeps() was called before the world was built: there is nothing to continue "
                        "on, so no substep is taken (build_world() first)");
        });
        return;
    }
    const FrameIndex frame = impl_->has_last_frame ? impl_->last_frame : 0;
    if (bone_names_.size() != models.size())
        capture_bone_names(models);
    if (!impl_->build_frame(models, poses, seeded_profile(), gravity_, *impl_->current_state, report_)) {
        impl_->current_state.reset();
        build_world(models, poses, frame);
        if (!impl_->build_frame(models, poses, seeded_profile(), gravity_, *impl_->current_state, report_))
            return;
    }
    impl_->begin_transition(models, poses, frame, report_);
    bone_state_at_frame_end_ = false;
    for (int index = 0; index < count; ++index) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = index;
        context.substep_count = count;
        context.step_seconds = step_seconds;
        substep(models, poses, context);
    }
    end_frame(models, poses, frame);
}

PhysicsWorldReadings BulletPhysicsStepper::readings() const {
    PhysicsWorldReadings out;
    if (impl_ == nullptr)
        return out;
    out.has_world = impl_->built;
    out.world_builds = impl_->world_builds;
    out.world_frame = impl_->has_last_frame ? impl_->last_frame : -1;
    out.steps = impl_->steps;
    out.steps_at_frame_begin = impl_->steps_at_begin_frame;
    out.built_inputs_digest = impl_->built_digest;
    out.substeps = impl_->substeps;
    out.step_seconds = step_seconds_;
    out.advanced_this_frame = impl_->advanced_this_frame;
    out.bones_touched = impl_->bones_touched;
    out.models_skipped = impl_->models_skipped;
    out.preroll_bone_reads = impl_->preroll_bone_reads;
    out.box_snapshots = impl_->box_snapshots;
    out.joint_geometry_builds = impl_->joint_geometry_builds;
    out.joint_geometry_reuses = impl_->joint_geometry_reuses;
    return out;
}

PhysicsFeasibilitySnapshot BulletPhysicsStepper::feasibility(const std::vector<PhysicsModelSource> &models,
                                                             PhysicsBoxPoint point) const {
    if (impl_ == nullptr)
        return PhysicsFeasibilitySnapshot{};
    return impl_->feasibility(models, point);
}

PhysicsReportBuilds BulletPhysicsStepper::report_builds() const {
    PhysicsReportBuilds out;
    if (impl_ == nullptr)
        return out;
    out.bodies = impl_->body_report_builds;
    out.joints = impl_->joint_report_builds;
    out.bones = bone_report_builds_;
    return out;
}

void BulletPhysicsStepper::substep(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                   const PhysicsStepContext &context) {
    if (!impl_->built) {
        impl_->warn_once(WarningKey::world(WarningKind::NoBeginFrame), [](TextBuilder &out) {
            out.literal("substep() was called before begin_frame(); the world is built on the fly and mode-0 bodies "
                        "stay at their initial pose for this frame");
        });
        begin_frame(models, poses, context.frame);
    }

    if (context.substep_count < 1 || context.substep_index < 0 || context.substep_index >= context.substep_count) {
        impl_->warn_once(WarningKey::world(WarningKind::BadSubstepRange), [&](TextBuilder &out) {
            out.literal("invalid substep range: index ")
                .integer(context.substep_index)
                .literal(" of count ")
                .integer(context.substep_count)
                .literal(" -- the physics step is still taken exactly once with the given step_seconds");
        });
    }
    const double expected = profile_.step_seconds(context.substep_count > 0 ? context.substep_count : 1);
    if (!(bullet_stepper_detail::abs_of(context.step_seconds - expected) <=
          1e-12 * bullet_stepper_detail::max_of(1.0, bullet_stepper_detail::abs_of(expected)))) {
        impl_->warn_once(WarningKey::world(WarningKind::BadStepSeconds), [&](TextBuilder &out) {
            out.literal("the evaluator asked for step_seconds=")
                .number(context.step_seconds)
                .literal(" but the profile says 1/(")
                .number(profile_.frame_rate)
                .literal(" fps * ")
                .integer(context.substep_count)
                .literal(") = ")
                .number(expected)
                .literal("; the physics advances exactly step_seconds per substep, so the simulated time per frame "
                         "is no longer 1/")
                .number(profile_.frame_rate)
                .literal(" s");
        });
    }

    impl_->substeps = context.substep_count > 0 ? context.substep_count : 1;
    step_seconds_ = context.step_seconds;
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;

    const btScalar dt = static_cast<btScalar>(context.step_seconds);
    int performed = 0;
    if (dt > static_cast<btScalar>(0)) {
        const int reported = impl_->world->stepSimulation(dt, 1, dt);
        performed = reported > 0 ? (reported > 1 ? 1 : reported) : 0;
    }
    impl_->advanced_this_frame = performed > 0;
    impl_->steps += performed;
    report_.steps = impl_->steps;
}

void BulletPhysicsStepper::end_frame(const std::vector<PhysicsModelSource> &models, PoseSet &poses, FrameIndex frame) {
    if (!impl_->built)
        return;

    const bool advanced = impl_->advanced_this_frame;
    for (const bullet_stepper_detail::BodyBinding *binding : impl_->writeback_bindings) {
        if (!advanced)
            break;
        const btTransform body_world = binding->body->getWorldTransform();
        const btTransform bone_world = body_world * binding->inverse_offset;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= impl_->bone_pose[binding->model].size()) {
            continue;
        }
        const std::size_t bone = static_cast<std::size_t>(binding->bone);
        if (!bullet_stepper_detail::finite_of(body_world) || !bullet_stepper_detail::finite_of(bone_world)) {
            const ModelAsset &host = *models[binding->model].asset;
            impl_->warn_once(
                WarningKey::body(WarningKind::WriteBackNotFinite, binding->model, binding->rigid_body_index),
                [&](TextBuilder &out) {
                    const std::string_view body_name =
                        static_cast<std::size_t>(binding->rigid_body_index) < host.rigid_bodies.size()
                            ? std::string_view(
                                  host.rigid_bodies[static_cast<std::size_t>(binding->rigid_body_index)].name)
                            : std::string_view("(out of range)");
                    const std::string_view bone_name = bone < host.skeleton.bones.size()
                                                           ? std::string_view(host.skeleton.bones[bone].name)
                                                           : std::string_view("(out of range)");
                    out.literal("non-finite write-back refused at frame ")
                        .integer(frame)
                        .literal(": model ")
                        .integer(binding->model)
                        .literal(" '")
                        .literal(host.name)
                        .literal("' rigid body ")
                        .integer(binding->rigid_body_index)
                        .literal(" '")
                        .literal(body_name)
                        .literal("' (mode ")
                        .literal(bullet_stepper_detail::mode_byte_name(binding->mode))
                        .literal(") would have written a non-finite value into bone ")
                        .integer(static_cast<long long>(bone))
                        .literal(" '")
                        .literal(bone_name)
                        .literal("' of the pose channel -- the rigid body's world transform is ")
                        .literal(bullet_stepper_detail::finite_of(body_world) ? "finite" : "NOT finite")
                        .literal(", and the write-back value (body * inverse offset) is ")
                        .literal(bullet_stepper_detail::finite_of(bone_world) ? "finite" : "NOT finite")
                        .literal(" (both halves -- origin and rotation -- are checked). The write-back "
                                 "for this body is SKIPPED for this frame: the pose channel and "
                                 "bone_pose keep the finite FK pose the evaluator published, and "
                                 "physics_driven stays 0 for that bone, so the non-finite input is "
                                 "named here and is NOT passed into the channel");
                });
            continue;
        }
        btTransform &pose = impl_->bone_pose[binding->model][bone];
        pose.setRotation(bone_world.getRotation());
        impl_->driven_rotation[binding->model][bone] = 1;

        PoseChannel *channel = binding->model < poses.size() ? &poses.at(binding->model) : nullptr;
        const bool posed = channel != nullptr && channel->aligned(impl_->bone_pose[binding->model].size());
        btTransform model_bone;
        model_bone.setOrigin(bone_world.getOrigin());
        model_bone.setRotation(bone_world.getRotation());
        if (binding->mode == RigidBodyMode::Physics) {
            pose.setOrigin(bone_world.getOrigin());
            impl_->driven_position[binding->model][bone] = 1;
            if (posed)
                channel->bones[bone].position = bullet_stepper_detail::to_vec3(model_bone.getOrigin());
        }
        if (posed) {
            channel->bones[bone].rotation = bullet_stepper_detail::to_vec4(model_bone.getRotation());
            channel->bones[bone].physics_driven = true;
            channel->bones[bone].physics_position = binding->mode == RigidBodyMode::Physics;
        }
    }
    if (!impl_->start_frame_recorded)
        impl_->record_start_frame(models);
    impl_->current_state = impl_->capture_state(report_.settling, frame, impl_->steps, impl_->steps_at_begin_frame);

    bone_state_at_frame_end_ = true;
    bone_report_dirty_ = true;
    report_.bone_report_builds = bone_report_builds_;
    report_.warnings = impl_->warnings;
}

const PhysicsRunReport &BulletPhysicsStepper::report(const std::vector<PhysicsModelSource> &models,
                                                     const PoseSet &poses) const {
    // This is the entry point that builds the report; the count-only readings never come through here.
    if (impl_ != nullptr) {
        if (impl_->body_rows_dirty)
            impl_->build_body_rows(models, report_);
        if (impl_->joint_rows_dirty)
            impl_->build_joint_rows(models, report_);
    }
    // The report may only be rebuilt while the bone state is still the one the frame ended with: the next
    // begin_frame() replaces it with the animated pose, and a report built from that pose would not be the report
    // of the frame that ended.
    if (bone_report_dirty_ && bone_state_at_frame_end_) {
        build_bone_report(models, poses);
    }
    return report_;
}

void BulletPhysicsStepper::build_bone_report(const std::vector<PhysicsModelSource> &models,
                                             const PoseSet &poses) const {
    report_.bones.clear();
    if (impl_ != nullptr) {
        const bool built = impl_->built;
        for (std::size_t model = 0; model < impl_->bone_pose.size(); ++model) {
            const bool posed = built && impl_->channel_poses_model(models, poses, model);
            for (std::size_t bone = 0; bone < impl_->bone_pose[model].size(); ++bone) {
                PhysicsBonePose entry;
                entry.model = model;
                entry.bone = static_cast<int>(bone);
                if (model < bone_names_.size() && bone < bone_names_[model].size()) {
                    entry.name = bone_names_[model][bone];
                }
                // The bones this world does not drive are not in its storage any more; their pose is the one a
                // refresh would write for them.
                const btTransform pose = built && !impl_->is_a_host_bone(model, bone)
                                             ? impl_->pose_a_refresh_would_write(models, poses, model, bone, posed)
                                             : impl_->bone_pose[model][bone];
                entry.position = bullet_stepper_detail::to_vec3(pose.getOrigin());
                entry.rotation = bullet_stepper_detail::to_vec4(pose.getRotation());
                entry.physics_driven = impl_->driven_rotation[model][bone] != 0;
                report_.bones.push_back(std::move(entry));
            }
        }
    }
    ++bone_report_builds_;
    bone_report_dirty_ = false;
}

void BulletPhysicsStepper::capture_bone_names(const std::vector<PhysicsModelSource> &models) {
    // The report is built later than the frame that produced it, so the names it needs are kept with the world.
    bone_names_.clear();
    bone_names_.resize(models.size());
    for (std::size_t model = 0; model < models.size(); ++model) {
        const std::vector<Bone> &bones = models[model].asset->skeleton.bones;
        bone_names_[model].reserve(bones.size());
        for (const Bone &bone : bones) {
            bone_names_[model].push_back(bone.name);
        }
    }
}

void BulletPhysicsStepper::current_body_samples(std::vector<PhysicsBodySample> &out) const {
    out.clear();
    if (!impl_ || !impl_->built)
        return;
    out.reserve(impl_->bindings.size());
    for (const auto &binding : impl_->bindings) {
        PhysicsBodySample sample;
        const btTransform &transform = binding->body->getWorldTransform();
        sample.position = bullet_stepper_detail::to_vec3(transform.getOrigin());
        sample.rotation = bullet_stepper_detail::to_vec4(transform.getRotation());
        sample.linear_velocity = bullet_stepper_detail::to_vec3(binding->body->getLinearVelocity());
        sample.angular_velocity = bullet_stepper_detail::to_vec3(binding->body->getAngularVelocity());
        sample.body_active = binding->body->isActive();
        out.push_back(sample);
    }
}

std::shared_ptr<const WorldState> BulletPhysicsStepper::world_state() const {
    return impl_ != nullptr ? impl_->current_state : nullptr;
}

void BulletPhysicsStepper::resume_world(std::shared_ptr<const WorldState> state) {
    if (impl_ == nullptr)
        return;
    if (!state) {
        return;
    }
    rebuild_pending_ = false;
    impl_->reset_scratch();
    impl_->initial_rows.clear();
    impl_->current_state = std::move(state);
    impl_->restore_metadata(*impl_->current_state);
    impl_->steps = impl_->current_state->steps();
    impl_->steps_at_begin_frame = impl_->current_state->steps_at_frame_begin();
    impl_->last_frame = impl_->current_state->frame();
    impl_->has_last_frame = impl_->current_state->frame() >= 0;
    impl_->advanced_this_frame = false;
    report_.settling = impl_->current_state->settling();
    report_.steps = impl_->steps;
    report_.warnings = impl_->warnings;
    bone_state_at_frame_end_ = false;
}

PhysicsContactStats BulletPhysicsStepper::contacts() const {
    PhysicsContactStats stats;
    if (!impl_ || !impl_->built)
        return stats;
    const int count = impl_->dispatcher->getNumManifolds();
    for (int i = 0; i < count; ++i) {
        const btPersistentManifold *manifold = impl_->dispatcher->getManifoldByIndexInternal(i);
        const auto *body_a = btRigidBody::upcast(static_cast<const btCollisionObject *>(manifold->getBody0()));
        const auto *body_b = btRigidBody::upcast(static_cast<const btCollisionObject *>(manifold->getBody1()));
        if (body_a == nullptr || body_b == nullptr)
            continue;
        const auto *tag_a = static_cast<const bullet_stepper_detail::BodyBinding *>(body_a->getUserPointer());
        const auto *tag_b = static_cast<const bullet_stepper_detail::BodyBinding *>(body_b->getUserPointer());
        if (tag_a == nullptr || tag_b == nullptr)
            continue;
        const bool cross = tag_a->model != tag_b->model;
        if (cross) {
            ++stats.manifolds_cross_model;
        } else {
            ++stats.manifolds_same_model;
        }
        for (int point = 0; point < manifold->getNumContacts(); ++point) {
            if (manifold->getContactPoint(point).getDistance() <= 0.0f) {
                if (cross)
                    ++stats.contact_points_cross_model;
                break;
            }
        }
    }
    return stats;
}

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile &profile, Vec3 gravity) {
    return std::unique_ptr<PhysicsStepper>(new BulletPhysicsStepper(profile, gravity));
}
}
