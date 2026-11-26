#include "core/instance_transform.h"

#include <cmath>

namespace mmdm {
namespace {

void normalized_quaternion(const Vec4 &q, float out[4]) {
    const float length2 = q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w;
    if (!(length2 > 0.0f)) {
        out[0] = 0.0f;
        out[1] = 0.0f;
        out[2] = 0.0f;
        out[3] = 1.0f;
        return;
    }
    const float inverse = 1.0f / std::sqrt(length2);
    out[0] = q.x * inverse;
    out[1] = q.y * inverse;
    out[2] = q.z * inverse;
    out[3] = q.w * inverse;
}

}

bool instance_transform_is_identity(const InstanceTransform &transform) { return transform.is_identity(); }

InstanceTransformBasis instance_transform_basis(const InstanceTransform &transform) {
    InstanceTransformBasis basis;
    basis.translation = transform.translation;
    if (instance_transform_is_identity(transform)) {
        return basis;
    }
    float q[4];
    normalized_quaternion(transform.rotation, q);
    const float x = q[0], y = q[1], z = q[2], w = q[3];
    basis.rotation[0] = 1.0f - 2.0f * (y * y + z * z);
    basis.rotation[1] = 2.0f * (x * y - w * z);
    basis.rotation[2] = 2.0f * (x * z + w * y);
    basis.rotation[3] = 2.0f * (x * y + w * z);
    basis.rotation[4] = 1.0f - 2.0f * (x * x + z * z);
    basis.rotation[5] = 2.0f * (y * z - w * x);
    basis.rotation[6] = 2.0f * (x * z - w * y);
    basis.rotation[7] = 2.0f * (y * z + w * x);
    basis.rotation[8] = 1.0f - 2.0f * (x * x + y * y);
    return basis;
}

Vec3 instance_transform_point(const InstanceTransform &transform, const Vec3 &point) {
    if (instance_transform_is_identity(transform))
        return point;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float *r = basis.rotation;
    return Vec3{r[0] * point.x + r[1] * point.y + r[2] * point.z + basis.translation.x,
                r[3] * point.x + r[4] * point.y + r[5] * point.z + basis.translation.y,
                r[6] * point.x + r[7] * point.y + r[8] * point.z + basis.translation.z};
}

Vec3 instance_transform_direction(const InstanceTransform &transform, const Vec3 &direction) {
    if (instance_transform_is_identity(transform))
        return direction;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float *r = basis.rotation;
    return Vec3{r[0] * direction.x + r[1] * direction.y + r[2] * direction.z,
                r[3] * direction.x + r[4] * direction.y + r[5] * direction.z,
                r[6] * direction.x + r[7] * direction.y + r[8] * direction.z};
}

Vec3 instance_transform_inverse_point(const InstanceTransform &transform, const Vec3 &point) {
    if (instance_transform_is_identity(transform))
        return point;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float *r = basis.rotation;
    const Vec3 shifted{point.x - basis.translation.x, point.y - basis.translation.y, point.z - basis.translation.z};
    return Vec3{r[0] * shifted.x + r[3] * shifted.y + r[6] * shifted.z,
                r[1] * shifted.x + r[4] * shifted.y + r[7] * shifted.z,
                r[2] * shifted.x + r[5] * shifted.y + r[8] * shifted.z};
}

Vec3 instance_transform_inverse_direction(const InstanceTransform &transform, const Vec3 &direction) {
    if (instance_transform_is_identity(transform))
        return direction;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float *r = basis.rotation;
    return Vec3{r[0] * direction.x + r[3] * direction.y + r[6] * direction.z,
                r[1] * direction.x + r[4] * direction.y + r[7] * direction.z,
                r[2] * direction.x + r[5] * direction.y + r[8] * direction.z};
}
}
