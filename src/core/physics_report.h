#pragma once

import mmdm.types;
#include "core/model_asset.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct PhysicsBodyReport {
    std::size_t model = 0;
    std::string model_name;
    int rigid_body_index = -1;
    std::string name;
    std::string mode;
    int mode_byte = -1;
    std::string shape;
    int bone = -1;
    float mass = 0.0f;
    int collision_group = 0;
    unsigned collision_mask = 0;
    float linear_damping_file = 0.0f, angular_damping_file = 0.0f;
    float linear_damping_effective = 0.0f, angular_damping_effective = 0.0f;
    float friction_file = 0.0f, friction_effective = 0.0f;
    float restitution_file = 0.0f, restitution_effective = 0.0f;
    bool damping_clamped = false;
    Vec3 initial_position;
    Vec4 initial_rotation;
    Vec3 initial_linear_velocity;
    Vec3 initial_angular_velocity;
    std::vector<std::string> extreme;
};

struct PhysicsJointReport {
    std::size_t model = 0;
    int joint_index = -1;
    std::string name;
    int type_byte = -1;
    std::string type;
    std::string mapping;
    bool approximate = false;
    std::string note;
};

struct PhysicsBonePose {
    std::size_t model = 0;
    int bone = -1;
    std::string name;
    Vec3 position;
    Vec4 rotation;
    bool physics_driven = false;
};

struct PhysicsBodySample {
    Vec3 position;
    Vec4 rotation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    bool body_active = false;
};

struct PhysicsContactStats {
    int manifolds_same_model = 0;
    int manifolds_cross_model = 0;
    int contact_points_cross_model = 0;
};

struct PhysicsSettlingReport {
    int blend_steps = 0;
    int hold_steps = 0;
    long long steps = 0;
    int dynamic_bodies = 0;
    float max_linear_velocity = 0.0f;
    float max_angular_velocity = 0.0f;
    float max_step_displacement = 0.0f;
};

struct JointBoxBody {
    bool present = false;
    Vec3 position;
    Vec4 rotation;
};

using JointBoxBodies = std::vector<std::vector<JointBoxBody>>;

struct JointBoxFamily {
    int judged = 0;
    int violating = 0;
    double worst_excess = 0.0;
    std::string worst_joint;
    int worst_axis = -1;
};

struct JointBoxSnapshot {
    JointBoxFamily translation;
    JointBoxFamily angular;
};

// A named feasibility reading: the frame the point names, and the joint box families of the poses the world was
// holding when it got there. recorded is false until the run has reached that point.
struct PhysicsFeasibilitySnapshot {
    bool recorded = false;
    long long frame = 0;
    JointBoxSnapshot boxes;
};

struct ImplicitGroundReport {
    bool present = false;
    Vec3 normal;
    float offset = 0.0f;
    float friction = 0.0f;
    float restitution = 0.0f;
    bool filter_exempt = false;
    int collision_group = 0;
    int collision_mask = 0;
};

struct PhysicsRunReport {
    int substeps = 2;
    double step_seconds = 0.0;
    long long steps = 0;
    // The three families of rows. Each is built when somebody asks for the report and stays empty until then, so a
    // world that nobody reads a report from builds none of them; a world that is built again builds them again.
    std::vector<PhysicsBodyReport> bodies;
    std::vector<PhysicsJointReport> joints;
    std::vector<PhysicsBonePose> bones;
    // How many times the per-bone report was built by the end of the last frame: 0 means nobody asked for it.
    long long bone_report_builds = 0;
    std::vector<std::string> warnings;
    PhysicsSettlingReport settling;
    ImplicitGroundReport implicit_ground;

    bool world_rewound = false;
};

}
