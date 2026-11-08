#pragma once

#include "core/key_types.h"

#include <LinearMath/btMatrix3x3.h>
#include <LinearMath/btQuaternion.h>
#include <LinearMath/btTransform.h>
#include <LinearMath/btVector3.h>

namespace mmdm {

inline btVector3 to_bt(const Vec3 &value) { return btVector3(value.x, value.y, value.z); }

inline btMatrix3x3 rotation_matrix_mmd(const Vec3 &euler_rad) {
    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));
    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));
    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));
    return ry * rx * rz;
}

inline btTransform mmd_transform(const Vec3 &origin, const Vec3 &euler_rad) {
    btTransform transform;
    transform.setBasis(rotation_matrix_mmd(euler_rad));
    transform.setOrigin(to_bt(origin));
    return transform;
}

inline btTransform translation_transform(const Vec3 &origin) {
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(to_bt(origin));
    return transform;
}

}
