#pragma once

import mmdm.types;
import mmdm.math;
#include "core/camera.h"
#include "core/gesture_override.h"
#include "session/gizmo.h"
#include "operators/scene_camera.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   一次手势开始时的模式：手势想动哪一根手柄、在哪个空间里、受哪一条约束、吸附多少。
struct GizmoDragSpec {
    values::GizmoHandle handle = values::GizmoHandle::TranslateX;
    values::GizmoSpace space = values::GizmoSpace::World;
    values::GizmoConstraint constraint = values::GizmoConstraint::Axis;
    float snap = 0.0f;
};

//   手势里一根骨交给求值（或交给写回缝）的键空间那一份数：候选与落笔读的都是它。
struct GizmoBoneKey {
    int bone = -1;
    std::string bone_name;
    values::GizmoTransform transform;
};

//   一条拖拽动的那一根骨：按下那一刻它自己的键空间起点与父骨世界旋转（整条手势不变）。
struct GizmoDragBone {
    BoneIndex bone = -1;
    values::GizmoTransform key_space;
    Quat parent_world;
    Vec3 fixed_axis;
};

//   一条拖拽动的那一个非骨控制器：它自己的值（父骨空间里相对 rest 的偏移与旋转）、父骨世界旋转，
//   以及它这一帧的世界位置（指针拖拽的支点）。0029：链上的骨一根也不写成键。
struct GizmoDragController {
    std::string name;
    values::GizmoTransform key_space;
    Quat parent_world;
    Vec3 pivot;
    Vec3 parent_origin;
};

//   一条手势的现场：按在哪、拖到哪、抓的哪几根骨与控制器、什么模式，以及这一跑算到哪一帧。
//   它住在视图里，是视图的一格：写它走视图那道门，读它读视图那一格。于是"这条手势还属于这份值吗"
//   不用谁来说——另一份值就是另一份视图，手势随着它一起没了。
struct GizmoGesture {
    //   视口导航的锚点：按下那一刻的像素，移动时推进它，松手清掉。增量是这一步与它之间的差，于是按下的那一下
    //   一步也不动，而锚点跟着视图走——窗口重画不会把它忘掉。
    bool pointer_held = false;
    float pointer_x = 0.0f;
    float pointer_y = 0.0f;
    //   这一条手势站在哪一帧；-1 表示还没落帧，就站在会话站的这一帧上。
    int frame = -1;
    int evaluated_frame = -1;
    bool upload_evidence = false;

    values::GizmoTransform transform;
    values::GizmoDragRequest drag_request;
    values::GizmoTransform drag_start;
    Quat drag_parent_world;
    std::vector<GizmoDragBone> drag_bones;
    std::size_t drag_main = 0;
    GizmoDragController drag_controller;
    bool drags_a_controller = false;
    bool drags_camera = false;
    CameraParameters camera_drag_start;
    values::GizmoTransform controller_value;
    std::vector<GizmoBoneKey> group;
    GizmoDragSpec drag_spec;
    bool drag_armed = false;
    bool dragging = false;
    //   这一条拖拽是 g / r 起的那一条：裸移动驱动它，左右键收场，于是它不能与手柄那条按下的拖拽混为一谈。
    bool modal_dragging = false;
    GizmoDragSpec grab_spec;
    values::GizmoHandleMode grab_mode = values::GizmoHandleMode::Translate;
    bool grab_armed = false;
    float move_amount = 0.0f;
    bool move_snapped = false;
    std::string move_axis_name;
    Vec3 move_axis_vector;
    Quat local_basis;
    float drag_pointer_x = 0.0f;
    float drag_pointer_y = 0.0f;
    int drag_width = 0;
    int drag_height = 0;
    bool drag_pointer_known = false;
    std::string numeric_text;
    values::GizmoFeedback feedback;
    int candidate_seed_bone = -1;
    std::string candidate_seed_pose_sha256;
    std::string candidate_seed_bone_world;
    GestureOverride candidate_before_drag;
    bool candidate_saved = false;
};

}
}
