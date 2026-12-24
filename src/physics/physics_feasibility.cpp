module;

#include <cmath>
#include <cstddef>
#include <limits>
#include <string>
#include <vector>
#include <cstdint>
#include <utility>

module mmdm.physics_bullet;

import mmdm.model;
import mmdm.physics;
import mmdm.types;

namespace mmdm {
namespace {

constexpr double kFiniteMax = std::numeric_limits<double>::max();

struct Rigid {
    double r[9] = {1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0};
    double t[3] = {0.0, 0.0, 0.0};
};

void mat_mul(const double a[9], const double b[9], double out[9]) {
    double result[9];
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            result[i * 3 + j] = a[i * 3 + 0] * b[0 * 3 + j] + a[i * 3 + 1] * b[1 * 3 + j] + a[i * 3 + 2] * b[2 * 3 + j];
        }
    }
    for (int i = 0; i < 9; ++i)
        out[i] = result[i];
}

void mat_transpose(const double a[9], double out[9]) {
    double result[9];
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j)
            result[i * 3 + j] = a[j * 3 + i];
    }
    for (int i = 0; i < 9; ++i)
        out[i] = result[i];
}

void mat_apply(const double r[9], const double v[3], double out[3]) {
    double result[3];
    for (int i = 0; i < 3; ++i)
        result[i] = r[i * 3 + 0] * v[0] + r[i * 3 + 1] * v[1] + r[i * 3 + 2] * v[2];
    for (int i = 0; i < 3; ++i)
        out[i] = result[i];
}

void compose(const Rigid &outer, const Rigid &inner, Rigid &out) {
    Rigid result;
    mat_mul(outer.r, inner.r, result.r);
    double rotated[3];
    mat_apply(outer.r, inner.t, rotated);
    for (int i = 0; i < 3; ++i)
        result.t[i] = rotated[i] + outer.t[i];
    out = result;
}

void invert(const Rigid &in, Rigid &out) {
    Rigid result;
    mat_transpose(in.r, result.r);
    double negated[3] = {-in.t[0], -in.t[1], -in.t[2]};
    mat_apply(result.r, negated, result.t);
    out = result;
}

void quat_to_matrix(const Vec4 &q, double out[9]) {
    const double x = q.x, y = q.y, z = q.z, w = q.w;
    const double d = x * x + y * y + z * z + w * w;
    const double s = d > 0.0 ? 2.0 / d : 0.0;
    const double xs = x * s, ys = y * s, zs = z * s;
    const double wx = w * xs, wy = w * ys, wz = w * zs;
    const double xx = x * xs, xy = x * ys, xz = x * zs;
    const double yy = y * ys, yz = y * zs, zz = z * zs;
    out[0] = 1.0 - (yy + zz);
    out[1] = xy - wz;
    out[2] = xz + wy;
    out[3] = xy + wz;
    out[4] = 1.0 - (xx + zz);
    out[5] = yz - wx;
    out[6] = xz - wy;
    out[7] = yz + wx;
    out[8] = 1.0 - (xx + yy);
}

void matrix_to_euler_xyz(const double m[9], double out[3]) {
    const auto elem = [&m](int k) { return m[(k % 3) * 3 + (k / 3)]; };
    const double fi = elem(2);
    if (fi < 1.0) {
        if (fi > -1.0) {
            out[0] = std::atan2(-elem(5), elem(8));
            out[1] = std::asin(fi);
            out[2] = std::atan2(-elem(1), elem(0));
            return;
        }
        out[0] = -std::atan2(elem(3), elem(4));
        out[1] = -3.14159265358979323846 / 2.0;
        out[2] = 0.0;
        return;
    }
    out[0] = std::atan2(elem(3), elem(4));
    out[1] = 3.14159265358979323846 / 2.0;
    out[2] = 0.0;
}

bool follows_a_bone(RigidBodyMode mode) { return mode == RigidBodyMode::FollowBone || mode == RigidBodyMode::Physics; }

void to_frame(const Rigid &rigid, JointBoxFrame &out) {
    for (int i = 0; i < 9; ++i)
        out.rotation[i] = rigid.r[i];
    for (int i = 0; i < 3; ++i)
        out.translation[i] = rigid.t[i];
}

void to_rigid(const JointBoxFrame &frame, Rigid &out) {
    for (int i = 0; i < 9; ++i)
        out.r[i] = frame.rotation[i];
    for (int i = 0; i < 3; ++i)
        out.t[i] = frame.translation[i];
}

void accumulate(JointBoxFamily &family, const std::string &name, const double value[3], const Vec3 &lower,
                const Vec3 &upper) {
    const double lo[3] = {lower.x, lower.y, lower.z};
    const double hi[3] = {upper.x, upper.y, upper.z};
    ++family.judged;
    double worst = 0.0;
    int worst_axis = -1;
    bool non_finite = false;
    const auto finite_of = [](double v) { return v >= -kFiniteMax && v <= kFiniteMax; };
    for (int axis = 0; axis < 3; ++axis) {
        if (!finite_of(value[axis]) || !finite_of(lo[axis]) || !finite_of(hi[axis])) {
            non_finite = true;
            if (worst_axis < 0)
                worst_axis = axis;
            continue;
        }
        const double excess = std::fmax(lo[axis] - value[axis], value[axis] - hi[axis]);
        if (excess > worst) {
            worst = excess;
            worst_axis = axis;
        }
    }
    if (!non_finite && !(worst > 0.0))
        return;
    ++family.violating;
    if (worst > family.worst_excess || family.worst_axis < 0) {
        family.worst_excess = worst;
        family.worst_axis = worst_axis;
        family.worst_joint = name;
    }
}

}

void mmd_rotation_matrix(const Vec3 &euler_rad, double out[9]) {
    const double cx = std::cos(euler_rad.x), sx = std::sin(euler_rad.x);
    const double cy = std::cos(euler_rad.y), sy = std::sin(euler_rad.y);
    const double cz = std::cos(euler_rad.z), sz = std::sin(euler_rad.z);
    const double rx[9] = {1.0, 0.0, 0.0, 0.0, cx, -sx, 0.0, sx, cx};
    const double ry[9] = {cy, 0.0, sy, 0.0, 1.0, 0.0, -sy, 0.0, cy};
    const double rz[9] = {cz, -sz, 0.0, sz, cz, 0.0, 0.0, 0.0, 1.0};
    double tmp[9];
    mat_mul(ry, rx, tmp);
    mat_mul(tmp, rz, out);
}

std::uint64_t joint_box_assets_digest(const std::vector<PhysicsModelSource> &models) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "joint-box-assets");
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(models.size()));
    for (const PhysicsModelSource &model : models) {
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->joints.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->rigid_bodies.size()));
        for (const Joint &joint : model.asset->joints) {
            hash = digest_mix_u64(hash, static_cast<std::uint64_t>(joint.rigid_body_a));
            hash = digest_mix_u64(hash, static_cast<std::uint64_t>(joint.rigid_body_b));
            hash = digest_mix_vec3(hash, joint.origin);
            hash = digest_mix_vec3(hash, joint.orientation);
            hash = digest_mix_vec3(hash, joint.linear_lower_limit);
            hash = digest_mix_vec3(hash, joint.linear_upper_limit);
            hash = digest_mix_vec3(hash, joint.angular_lower_limit);
            hash = digest_mix_vec3(hash, joint.angular_upper_limit);
            hash = digest_mix_text(hash, joint.name);
            hash = digest_mix_text(hash, joint.name_en);
        }
        for (const RigidBody &body : model.asset->rigid_bodies) {
            hash = digest_mix_vec3(hash, body.origin);
            hash = digest_mix_vec3(hash, body.orientation);
            hash = digest_mix_u64(hash, static_cast<std::uint64_t>(static_cast<int>(body.mode)));
        }
    }
    return hash;
}

JointBoxStatic joint_box_static_geometry(const std::vector<PhysicsModelSource> &models) {
    JointBoxStatic geometry;
    for (std::size_t model_index = 0; model_index < models.size(); ++model_index) {
        const ModelAsset &model = *models[model_index].asset;
        for (const Joint &joint : model.joints) {
            const int index_a = joint.rigid_body_a;
            const int index_b = joint.rigid_body_b;
            if (index_a < 0 || index_b < 0 || index_a == index_b)
                continue;
            if (static_cast<std::size_t>(index_a) >= model.rigid_bodies.size() ||
                static_cast<std::size_t>(index_b) >= model.rigid_bodies.size()) {
                continue;
            }
            const RigidBody &body_a = model.rigid_bodies[static_cast<std::size_t>(index_a)];
            const RigidBody &body_b = model.rigid_bodies[static_cast<std::size_t>(index_b)];
            const bool angular_family =
                body_a.mode == RigidBodyMode::PhysicsAndBone || body_b.mode == RigidBodyMode::PhysicsAndBone;
            const bool translation_family = follows_a_bone(body_a.mode) && follows_a_bone(body_b.mode);
            if (!angular_family && !translation_family)
                continue;

            Rigid joint_rest;
            mmd_rotation_matrix(joint.orientation, joint_rest.r);
            joint_rest.t[0] = joint.origin.x;
            joint_rest.t[1] = joint.origin.y;
            joint_rest.t[2] = joint.origin.z;
            Rigid rest_a;
            mmd_rotation_matrix(body_a.orientation, rest_a.r);
            rest_a.t[0] = body_a.origin.x;
            rest_a.t[1] = body_a.origin.y;
            rest_a.t[2] = body_a.origin.z;
            Rigid rest_b;
            mmd_rotation_matrix(body_b.orientation, rest_b.r);
            rest_b.t[0] = body_b.origin.x;
            rest_b.t[1] = body_b.origin.y;
            rest_b.t[2] = body_b.origin.z;
            Rigid inverse_a;
            Rigid inverse_b;
            invert(rest_a, inverse_a);
            invert(rest_b, inverse_b);
            Rigid frame_a;
            Rigid frame_b;
            compose(inverse_a, joint_rest, frame_a);
            compose(inverse_b, joint_rest, frame_b);

            JointBoxStaticJoint entry;
            entry.model = model_index;
            entry.body_a = static_cast<std::size_t>(index_a);
            entry.body_b = static_cast<std::size_t>(index_b);
            entry.translation = translation_family;
            entry.angular = angular_family;
            entry.linear_lower = joint.linear_lower_limit;
            entry.linear_upper = joint.linear_upper_limit;
            entry.angular_lower = joint.angular_lower_limit;
            entry.angular_upper = joint.angular_upper_limit;
            entry.name = joint.name.empty() ? joint.name_en : joint.name;
            to_frame(frame_a, entry.frame_a);
            to_frame(frame_b, entry.frame_b);
            geometry.joints.push_back(std::move(entry));
        }
    }
    return geometry;
}

JointBoxSnapshot joint_box_snapshot(const JointBoxStatic &geometry, const JointBoxBodies &bodies) {
    JointBoxSnapshot snapshot;
    for (const JointBoxStaticJoint &joint : geometry.joints) {
        if (joint.model >= bodies.size())
            continue;
        const std::vector<JointBoxBody> &model_bodies = bodies[joint.model];
        if (joint.body_a >= model_bodies.size() || joint.body_b >= model_bodies.size())
            continue;
        const JointBoxBody &world_a = model_bodies[joint.body_a];
        const JointBoxBody &world_b = model_bodies[joint.body_b];
        if (!world_a.present || !world_b.present)
            continue;

        Rigid pose_a;
        quat_to_matrix(world_a.rotation, pose_a.r);
        pose_a.t[0] = world_a.position.x;
        pose_a.t[1] = world_a.position.y;
        pose_a.t[2] = world_a.position.z;
        Rigid pose_b;
        quat_to_matrix(world_b.rotation, pose_b.r);
        pose_b.t[0] = world_b.position.x;
        pose_b.t[1] = world_b.position.y;
        pose_b.t[2] = world_b.position.z;
        Rigid frame_a;
        Rigid frame_b;
        to_rigid(joint.frame_a, frame_a);
        to_rigid(joint.frame_b, frame_b);
        Rigid a;
        Rigid b;
        compose(pose_a, frame_a, a);
        compose(pose_b, frame_b, b);

        double inverse_basis[9];
        mat_transpose(a.r, inverse_basis);
        if (joint.translation) {
            const double difference[3] = {b.t[0] - a.t[0], b.t[1] - a.t[1], b.t[2] - a.t[2]};
            double linear[3];
            mat_apply(inverse_basis, difference, linear);
            accumulate(snapshot.translation, joint.name, linear, joint.linear_lower, joint.linear_upper);
        }
        if (joint.angular) {
            double relative[9];
            mat_mul(inverse_basis, b.r, relative);
            double angles[3];
            matrix_to_euler_xyz(relative, angles);
            accumulate(snapshot.angular, joint.name, angles, joint.angular_lower, joint.angular_upper);
        }
    }
    return snapshot;
}

}
