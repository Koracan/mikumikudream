#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "physics/math.h"
#include "physics/physics_text.h"

#include <btBulletDynamicsCommon.h>

#include <cmath>
#include <string>
#include <vector>

#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

namespace bullet_stepper_detail {

JointRowShape the_row_of_a_joint(const Joint &joint) {
    JointRowShape shape;
    const bool byte_available = joint.type_byte >= 0 && joint.type_byte <= 5;
    if (!byte_available) {
        shape.kind = JointMapping::Spring;
        shape.mapping = "btGeneric6DofSpringConstraint (fallback)";
        shape.approximate = true;
        shape.note = "the joint type byte is unavailable (the reader normalises PMX type bytes outside 0..5, so a byte "
                     "of 6 arrives as -1); falling back to the 6DOF-spring reading with the file's limits";
        return shape;
    }
    switch (joint.type_byte) {
    case 0:
        shape.kind = JointMapping::Spring;
        shape.mapping = "btGeneric6DofSpringConstraint";
        if (joint.linear_stiffness.x != 0.0f || joint.linear_stiffness.y != 0.0f || joint.linear_stiffness.z != 0.0f ||
            joint.angular_stiffness.x != 0.0f || joint.angular_stiffness.y != 0.0f ||
            joint.angular_stiffness.z != 0.0f) {
            shape.note = "6DOF spring: stiffness values are passed through as-is (saba negates the Z linear stiffness "
                         "because of its InvZ conversion; we do not -- see ticket 05 comments)";
        }
        return shape;
    case 1:
        shape.kind = JointMapping::Dof6;
        shape.mapping = "btGeneric6DofConstraint";
        shape.approximate = true;
        shape.note =
            "6DOF without springs: the file's limits are used as-is; MMD's exact interpretation of this type is "
            "not verified against MMD";
        return shape;
    case 2:
        shape.kind = JointMapping::PointToPoint;
        shape.mapping = "btPoint2PointConstraint";
        shape.approximate = true;
        shape.note =
            "point-to-point: the two bodies share the joint origin; a point-to-point constraint has no limits, "
            "so the file's linear/angular limits are ignored";
        return shape;
    case 3:
        shape.kind = JointMapping::ConeTwist;
        shape.mapping = "btConeTwistConstraint";
        shape.approximate = true;
        shape.note = "cone twist: spans taken from max(|lower|, |upper|) of the angular limits as (x = swing1, y = "
                     "swing2, z = twist)";
        return shape;
    case 4:
        shape.kind = JointMapping::Slider;
        shape.mapping = "btSliderConstraint";
        shape.approximate = true;
        shape.note = "slider: one linear axis (frame X) and one angular axis (frame X) are used; the Y/Z limits are "
                     "ignored";
        return shape;
    default:
        shape.kind = JointMapping::Hinge;
        shape.mapping = "btHingeConstraint";
        shape.approximate = true;
        shape.note = "hinge: the frame's X axis is the hinge axis; the angular X limits are used as the hinge limits";
        return shape;
    }
}

}

//   The two families of the run report that used to be built with the world are assembled here, when somebody asks for
//   the report. What only the world build could answer was kept with the binding (BodyRowSeed); every other field is
//   the model's asset plus what Bullet made of it, so a row built now is the row the build would have written.

void BulletPhysicsStepper::Impl::build_body_rows(const std::vector<PhysicsModelSource> &models,
                                                 PhysicsRunReport &report) {
    report.bodies.clear();
    body_rows_dirty = false;
    if (!built)
        return;
    report.bodies.reserve(bindings.size());
    for (const std::unique_ptr<bullet_stepper_detail::BodyBinding> &binding : bindings) {
        if (binding->model >= models.size() || binding->rigid_body_index < 0)
            continue;
        const ModelAsset &model = *models[binding->model].asset;
        const std::size_t index = static_cast<std::size_t>(binding->rigid_body_index);
        if (index >= model.rigid_bodies.size())
            continue;
        const RigidBody &rb = model.rigid_bodies[index];

        PhysicsBodyReport entry;
        entry.model = binding->model;
        entry.model_name = model.name;
        entry.rigid_body_index = binding->rigid_body_index;
        entry.name = rb.name.empty() ? rb.name_en : rb.name;
        entry.mode = bullet_stepper_detail::mode_byte_name(rb.mode);
        entry.mode_byte = bullet_stepper_detail::mode_byte(rb.mode);
        entry.shape = rigid_body_shape_name(rb.shape);
        entry.bone = rb.bone;
        entry.collision_group = rb.collision_group;
        entry.collision_mask = rb.collision_mask;
        entry.linear_damping_file = rb.linear_damping;
        entry.angular_damping_file = rb.angular_damping;
        entry.friction_file = rb.friction;
        entry.restitution_file = rb.restitution;
        entry.initial_position = binding->row.position;
        entry.initial_rotation = binding->row.rotation;
        entry.initial_linear_velocity = binding->row.linear_velocity;
        entry.initial_angular_velocity = binding->row.angular_velocity;
        entry.mass = binding->row.mass;
        entry.linear_damping_effective = binding->body->getLinearDamping();
        entry.angular_damping_effective = binding->body->getAngularDamping();
        entry.friction_effective = binding->body->getFriction();
        entry.restitution_effective = binding->body->getRestitution();

        const bool linear_clamped = std::isfinite(entry.linear_damping_effective) &&
                                    entry.linear_damping_effective != entry.linear_damping_file;
        const bool angular_clamped = std::isfinite(entry.angular_damping_effective) &&
                                     entry.angular_damping_effective != entry.angular_damping_file;
        entry.damping_clamped = linear_clamped || angular_clamped;

        if (entry.friction_effective == 0.0f) {
            entry.extreme.push_back("friction=0 (passed through unchanged: the body slides without any friction, no "
                                    "tangential impulse is applied at contacts)");
        }
        if (entry.restitution_effective == 0.0f) {
            entry.extreme.push_back("restitution=0 (passed through unchanged: perfectly inelastic contacts)");
        }
        if (entry.mode != "follow-bone") {
            if (entry.linear_damping_effective >= 0.99f) {
                entry.extreme.push_back(format_text(
                    "linear_damping=%g (legal upper range, passed through unchanged: pow(1-d, dt) at dt=1/60 "
                    "multiplies the speed by %.4f every step, so the body can hardly move); at exactly 1.0 the step is: "
                    "gravity is integrated first and the velocity is then multiplied by 0, so the body cannot fall, "
                    "slide or coast by itself at all",
                    static_cast<double>(entry.linear_damping_effective),
                    std::pow(1.0 - static_cast<double>(entry.linear_damping_effective), 1.0 / 60.0)));
            }
            if (entry.angular_damping_effective >= 0.99f) {
                entry.extreme.push_back(format_text(
                    "angular_damping=%g (legal upper range, passed through unchanged: pow(1-d, dt) at dt=1/60 "
                    "multiplies the spin by %.4f every step%s)",
                    static_cast<double>(entry.angular_damping_effective),
                    std::pow(1.0 - static_cast<double>(entry.angular_damping_effective), 1.0 / 60.0),
                    entry.angular_damping_effective >= 1.0f
                        ? "; at exactly 1.0 this zeroes the spin every step (measured: the spin is not carried across a "
                          "step, so the body cannot roll or coast; a single-step contact/constraint impulse can still "
                          "rotate it -- a 30 degree tilted box with angular damping clamped to 1 still tips flat)"
                        : ""));
            }
        }

        report.bodies.push_back(std::move(entry));
        ++body_report_builds;
    }
}

void BulletPhysicsStepper::Impl::build_joint_rows(const std::vector<PhysicsModelSource> &models,
                                                  PhysicsRunReport &report) {
    report.joints.clear();
    joint_rows_dirty = false;
    if (!built)
        return;
    for (std::size_t model_index = 0; model_index < models.size(); ++model_index) {
        const ModelAsset &model = *models[model_index].asset;
        for (std::size_t index = 0; index < model.joints.size(); ++index) {
            const Joint &joint = model.joints[index];
            PhysicsJointReport entry;
            entry.model = model_index;
            entry.joint_index = static_cast<int>(index);
            entry.name = joint.name.empty() ? joint.name_en : joint.name;
            entry.type_byte = joint.type_byte;
            entry.type = joint_type_name(joint.type);
            if (joint.rigid_body_a < 0 || joint.rigid_body_b < 0 || joint.rigid_body_a == joint.rigid_body_b) {
                entry.note = "invalid rigid body pair";
            } else if (find_body(model_index, joint.rigid_body_a) == nullptr ||
                       find_body(model_index, joint.rigid_body_b) == nullptr) {
                entry.note = "referenced rigid body was skipped (invalid shape)";
            } else {
                const bullet_stepper_detail::JointRowShape shape = bullet_stepper_detail::the_row_of_a_joint(joint);
                entry.mapping = shape.mapping;
                entry.approximate = shape.approximate;
                entry.note = shape.note;
            }
            report.joints.push_back(std::move(entry));
            ++joint_report_builds;
        }
    }
}

}
