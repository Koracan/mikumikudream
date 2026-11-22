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

const std::vector<CameraComponentDecl> &camera_component_decls() {
    static const std::vector<CameraComponentDecl> table = {
        {"camera_look_at_x", CameraComponent::LookAtX, 0}, {"camera_look_at_y", CameraComponent::LookAtY, 1},
        {"camera_look_at_z", CameraComponent::LookAtZ, 2}, {"camera_rx", CameraComponent::RotationX, 0},
        {"camera_ry", CameraComponent::RotationY, 1},      {"camera_rz", CameraComponent::RotationZ, 2},
        {"camera_rw", CameraComponent::RotationW, 3},      {"camera_distance", CameraComponent::Distance, -1},
        {"camera_fov", CameraComponent::Fov, -1},          {"camera_perspective", CameraComponent::Perspective, -1},
    };
    return table;
}

int camera_component_slot(const std::string &name) {
    const std::vector<CameraComponentDecl> &table = camera_component_decls();
    for (std::size_t i = 0; i < table.size(); ++i) {
        if (name == table[i].name)
            return static_cast<int>(i);
    }
    return -1;
}

std::string camera_component_names_text(const char *separator) {
    std::string out;
    for (const CameraComponentDecl &component : camera_component_decls()) {
        if (!out.empty())
            out += (separator == nullptr ? "" : separator);
        out += component.name;
    }
    return out;
}

bool set_camera_component(CameraParameters *camera, int slot, double value, std::string *problem) {
    const auto fail = [problem](const std::string &why) {
        if (problem != nullptr)
            *problem = why;
        return false;
    };
    const std::vector<CameraComponentDecl> &table = camera_component_decls();
    if (slot < 0 || static_cast<std::size_t>(slot) >= table.size()) {
        return fail("that is not one of the camera's numbers (only " + camera_component_names_text(" / ") + ")");
    }
    if (camera == nullptr)
        return fail("there is no camera to write this number into");
    const CameraComponentDecl &component = table[static_cast<std::size_t>(slot)];
    if (!std::isfinite(value)) {
        return fail(std::string(component.name) + " has to be a finite number, and this one is " + number_text(value));
    }
    switch (component.component) {
    case CameraComponent::LookAtX:
    case CameraComponent::LookAtY:
    case CameraComponent::LookAtZ:
        *axis_of(&camera->look_at, component.axis) = static_cast<float>(value);
        break;
    case CameraComponent::RotationX:
    case CameraComponent::RotationY:
    case CameraComponent::RotationZ:
    case CameraComponent::RotationW:
        *axis_of(&camera->rotation, component.axis) = static_cast<float>(value);
        break;
    case CameraComponent::Distance:
        camera->distance = static_cast<float>(value);
        break;
    case CameraComponent::Fov:
        if (value != std::floor(value)) {
            return fail(std::string(component.name) +
                        " is the field of view and a camera key carries it in whole degrees, so " + number_text(value) +
                        " is not a number this entry takes");
        }
        camera->fov_degrees = static_cast<float>(value);
        break;
    case CameraComponent::Perspective:
        if (value != 0.0 && value != 1.0) {
            return fail(std::string(component.name) + " is a switch (1 is on, 0 is off), and " + number_text(value) +
                        " is neither");
        }
        camera->perspective = value != 0.0;
        break;
    }
    camera->eye = camera_eye(camera->look_at, camera->rotation, camera->distance);
    return true;
}

}
