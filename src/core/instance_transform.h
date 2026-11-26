#pragma once

#include "core/model_asset.h"

namespace mmdm {

struct InstanceTransformBasis {
    float rotation[9] = {1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f};
    Vec3 translation;
};

bool instance_transform_is_identity(const InstanceTransform &transform);

InstanceTransformBasis instance_transform_basis(const InstanceTransform &transform);

Vec3 instance_transform_point(const InstanceTransform &transform, const Vec3 &point);
Vec3 instance_transform_direction(const InstanceTransform &transform, const Vec3 &direction);
Vec3 instance_transform_inverse_point(const InstanceTransform &transform, const Vec3 &point);
Vec3 instance_transform_inverse_direction(const InstanceTransform &transform, const Vec3 &direction);

}
