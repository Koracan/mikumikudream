module;

#include <cmath>
#include "core/camera.h"
#include <cstddef>
#include <iterator>
#include <string>
#include <string_view>

module mmdm.eval;

import mmdm.text;

namespace mmdm {
namespace {

//  The refusal exists to say WHICH value arrived, so it is the one place that spells the values no JSON number can:
//  the one number spelling writes nan and inf as 0, and "this one is 0" would name a value this cell accepts.
TextBuilder &spelled_value(TextBuilder &line, double value) {
    if (std::isfinite(value))
        return line.number(value);
    return line.literal(std::isnan(value) ? "nan" : (value < 0.0 ? "-inf" : "inf"));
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
    case CameraComponent::kCount:
        return -1;
    }
    return -1;
}

void set_camera_component(CameraParameters *camera, CameraComponent component, double value, std::string *problem) {
    if (camera == nullptr) {
        refuse(problem, TextBuilder().literal("there is no camera to write this number into"));
        return;
    }
    if (!std::isfinite(value)) {
        TextBuilder why;
        why.literal(camera_component_name(component)).literal(" has to be a finite number, and this one is ");
        refuse(problem, spelled_value(why, value));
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
            refuse(problem, TextBuilder()
                                .literal(camera_component_name(component))
                                .literal(" is the field of view and a camera key carries it in whole degrees, so ")
                                .number(value)
                                .literal(" is not a number this entry takes"));
            return;
        }
        camera->fov_degrees = static_cast<float>(value);
        break;
    case CameraComponent::Perspective:
        if (value != 0.0 && value != 1.0) {
            refuse(problem, TextBuilder()
                                .literal(camera_component_name(component))
                                .literal(" is a switch (1 is on, 0 is off), and ")
                                .number(value)
                                .literal(" is neither"));
            return;
        }
        camera->perspective = value != 0.0;
        break;
    case CameraComponent::kCount:
        break;
    }
    camera->eye = camera_eye(camera->look_at, camera->rotation, camera->distance);
}

}
