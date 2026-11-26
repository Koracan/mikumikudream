#pragma once

#include "core/camera.h"

#include <cstddef>
#include <iterator>
#include <string>
#include <string_view>

namespace mmdm {

//   The ten cells of the scene camera's framing: the three look-at, the four rotation, the distance, the field of view
//   and the perspective switch. This is their closed set: the gesture calls name them, the panel keeps a cell for each,
//   and a parameter declaration spells the value list from the names below.
enum class CameraComponent {
    LookAtX,
    LookAtY,
    LookAtZ,
    RotationX,
    RotationY,
    RotationZ,
    RotationW,
    Distance,
    Fov,
    Perspective,
    kCount,
};

inline constexpr const char *kCameraComponentNames[] = {
    "camera_look_at_x", "camera_look_at_y", "camera_look_at_z", "camera_rx",  "camera_ry",
    "camera_rz",        "camera_rw",        "camera_distance",  "camera_fov", "camera_perspective",
};
static_assert(std::size(kCameraComponentNames) == static_cast<std::size_t>(CameraComponent::kCount));

inline const char *camera_component_name(CameraComponent component) {
    return kCameraComponentNames[static_cast<std::size_t>(component)];
}

bool camera_component_from(std::string_view text, CameraComponent *out);

//   The index of a cell inside the numbers it is one of: three look-at cells and four rotation cells. The distance, the
//   field of view and the switch are one number each and stand on no axis.
int camera_component_axis(CameraComponent component);

//   The one cell a number does not spell: the perspective switch is on or off.
inline bool camera_component_is_a_switch(CameraComponent component) {
    return component == CameraComponent::Perspective;
}

//  把一个数写进这一帧的取景。这一层只说数据层的语言：旋转是 x,y,z,w 四元数、距离是负数、视场角是整数度。
//  不是有限数、带小数的视场角、以及不是开/关的透视都在这里按名拒绝（problem 点名那一格）。
void set_camera_component(CameraParameters *camera, CameraComponent component, double value, std::string *problem);

}
