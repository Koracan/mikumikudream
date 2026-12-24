module;

module mmdm.vmd;

import mmdm.math;
import mmdm.types;

namespace mmdm {
namespace io {

Vec4 vmd_camera_rotation(const float euler[3]) {
    const Quat rotation = quat_from_euler_xyz(Vec3{-euler[0], -euler[1], -euler[2]});
    return Vec4{rotation.x, rotation.y, rotation.z, rotation.w};
}

Vec3 vmd_camera_euler(const Vec4 &rotation, const Vec3 &hint) {
    return -euler_xyz_from_quat(quat_normalize(Quat{rotation.x, rotation.y, rotation.z, rotation.w}), -hint);
}

}
}
