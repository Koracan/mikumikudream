#pragma once

import mmdm.types;
#include "core/physics_report.h"
#include "core/physics_stepper.h"

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {

// One joint's rest frame seen from each of its two rigid bodies' rest frames: the half of a box snapshot that no
// world state moves.
struct JointBoxFrame {
    double rotation[9] = {1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0};
    double translation[3] = {0.0, 0.0, 0.0};
};

struct JointBoxStaticJoint {
    std::size_t model = 0;
    std::size_t body_a = 0;
    std::size_t body_b = 0;
    bool translation = false;
    bool angular = false;
    Vec3 linear_lower;
    Vec3 linear_upper;
    Vec3 angular_lower;
    Vec3 angular_upper;
    std::string name;
    JointBoxFrame frame_a;
    JointBoxFrame frame_b;
};

struct JointBoxStatic {
    std::vector<JointBoxStaticJoint> joints;
};

std::uint64_t joint_box_assets_digest(const std::vector<PhysicsModelSource> &models);

JointBoxStatic joint_box_static_geometry(const std::vector<PhysicsModelSource> &models);

JointBoxSnapshot joint_box_snapshot(const JointBoxStatic &geometry, const JointBoxBodies &bodies);

void mmd_rotation_matrix(const Vec3 &euler_rad, double out[9]);

}
