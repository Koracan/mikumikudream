#include "eval/camera_components.h"

#include <cmath>
#include <cstdio>

namespace mmdm {
namespace {

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

float *axis_of(Vec3 *value, int axis) {
    float *const axes[3] = {&value->x, &value->y, &value->z};
    return axes[axis];
}

float *axis_of(Quat *value, int axis) {
    float *const axes[4] = {&value->x, &value->y, &value->z, &value->w};
    return axes[axis];
}

}

bool camera_component_from(std::string_view text, CameraComponent *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CameraComponent::kCount); slot++) {
        if (text != kCameraComponentNames[slot])
            continue;
        *out = static_cast<CameraComponent>(slot);
        return true;
    }
    return false;
}

int camera_component_axis(CameraComponent component) {
    switch (component) {
    case CameraComponent::LookAtX:
    case CameraComponent::RotationX:
        return 0;
    case CameraComponent::LookAtY:
    case CameraComponent::RotationY:
        return 1;
    case CameraComponent::LookAtZ:
    case CameraComponent::RotationZ:
        return 2;
    case CameraComponent::RotationW:
        return 3;
    case CameraComponent::Distance:
    case CameraComponent::Fov:
    case CameraComponent::Perspective:
        return -1;
    }
    return -1;
}

void set_camera_component(CameraParameters *camera, CameraComponent component, double value, std::string *problem) {
    const auto fail = [problem](const std::string &why) {
        if (problem != nullptr)
            *problem = why;
    };
    if (camera == nullptr) {
        fail("there is no camera to write this number into");
        return;
    }
    if (!std::isfinite(value)) {
        fail(std::string(camera_component_name(component)) + " has to be a finite number, and this one is " +
             number_text(value));
        return;
    }
    const int axis = camera_component_axis(component);
    switch (component) {
    case CameraComponent::LookAtX:
    case CameraComponent::LookAtY:
    case CameraComponent::LookAtZ:
        *axis_of(&camera->look_at, axis) = static_cast<float>(value);
        break;
    case CameraComponent::RotationX:
    case CameraComponent::RotationY:
    case CameraComponent::RotationZ:
    case CameraComponent::RotationW:
        *axis_of(&camera->rotation, axis) = static_cast<float>(value);
        break;
    case CameraComponent::Distance:
        camera->distance = static_cast<float>(value);
        break;
    case CameraComponent::Fov:
        if (value != std::floor(value)) {
            fail(std::string(camera_component_name(component)) +
                 " is the field of view and a camera key carries it in whole degrees, so " + number_text(value) +
                 " is not a number this entry takes");
            return;
        }
        camera->fov_degrees = static_cast<float>(value);
        break;
    case CameraComponent::Perspective:
        if (value != 0.0 && value != 1.0) {
            fail(std::string(camera_component_name(component)) + " is a switch (1 is on, 0 is off), and " +
                 number_text(value) + " is neither");
            return;
        }
        camera->perspective = value != 0.0;
        break;
    }
    camera->eye = camera_eye(camera->look_at, camera->rotation, camera->distance);
}

}
