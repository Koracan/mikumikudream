#pragma once

#include "core/key_types.h"

namespace mmdm {
namespace io {

//   VMD 相机键的欧拉三格与 quat_from_euler_xyz 反向：同一个朝向，三格全取反。读进来与写回去都只走这一对。
Vec4 vmd_camera_rotation(const float euler[3]);
Vec3 vmd_camera_euler(const Vec4 &rotation, const Vec3 &hint);

}
}
