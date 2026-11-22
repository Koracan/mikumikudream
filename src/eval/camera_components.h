#pragma once

#include "core/camera.h"

#include <string>
#include <vector>

namespace mmdm {

//  相机那几个数一共十个：注视点三点、旋转四元数四点、距离、视场角、透视。这是它们的闭集唯一的一份声明 ——
//  算子按它认名字，属性面板按它建格子。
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
};

struct CameraComponentDecl {
    const char *name;
    CameraComponent component;
    int axis;
};

const std::vector<CameraComponentDecl> &camera_component_decls();

int camera_component_slot(const std::string &name);

std::string camera_component_names_text(const char *separator);

//  把一个数写进这一帧的取景。这一层只说数据层的语言：旋转是 x,y,z,w 四元数、距离是负数、视场角是整数度。
//  闭集之外的槽、不是有限数、带小数的视场角、以及不是开/关的透视都在这里按名拒绝（problem 点名那一格）。
bool set_camera_component(CameraParameters *camera, int slot, double value, std::string *problem);

}
