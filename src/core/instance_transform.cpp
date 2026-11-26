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

}
