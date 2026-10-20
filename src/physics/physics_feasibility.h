#pragma once

#include "core/physics_report.h"

namespace mmdm {

JointBoxSnapshot joint_box_snapshot(const Scene &scene, const JointBoxBodies &bodies);

void mmd_rotation_matrix(const Vec3 &euler_rad, double out[9]);

}
