#pragma once

#include "core/camera.h"
#include "core/viewport_site.h"
#include "session/gizmo.h"
#include "operators_next/scene_camera.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

//   一次手势开始时的模式：手势想动哪一根手柄、在哪个空间里、受哪一条约束、吸附多少。
struct GizmoDragSpec {
    session::GizmoHandle handle = session::GizmoHandle::TranslateX;
    session::GizmoSpace space = session::GizmoSpace::World;
    session::GizmoConstraint constraint = session::GizmoConstraint::Axis;
    float snap = 0.0f;
};

//   手势里一根骨交给求值（或交给写回缝）的键空间那一份数：候选与落笔读的都是它。
struct GizmoBoneKey {
    int bone = -1;
    std::string bone_name;
    session::GizmoTransform transform;
};

//   一条拖拽动的那一根骨：按下那一刻它自己的键空间起点与父骨世界旋转（整条手势不变）。
struct GizmoDragBone {
    BoneIndex bone = -1;
    session::GizmoTransform key_space;
    Quat parent_world;
};

//   一条拖拽动的那一个非骨控制器：它自己的值（父骨空间里相对 rest 的偏移与旋转）、父骨世界旋转，
//   以及它这一帧的世界位置（指针拖拽的支点）。0029：链上的骨一根也不写成键。
struct GizmoDragController {
    std::string name;
    session::GizmoTransform key_space;
    Quat parent_world;
    Vec3 pivot;
    Vec3 parent_origin;
};

//   一条手势的现场：按在哪、拖到哪、抓的哪几根骨与控制器、什么模式，以及这一跑算到哪一帧。
//   它住在视图里，是视图的一格：写它走视图那道门，读它读视图那一格。于是"这条手势还属于这份值吗"
//   不用谁来说——另一份值就是另一份视图，手势随着它一起没了。
struct GizmoGesture {
    ViewportSite site;
    //   这一条手势站在哪一帧；-1 表示还没落帧，就站在会话站的这一帧上。
    int frame = -1;
    int evaluated_frame = -1;
    bool upload_evidence = false;

    session::GizmoTransform transform;
    session::GizmoDragRequest drag_request;
    session::GizmoTransform drag_start;
    Quat drag_parent_world;
    std::vector<GizmoDragBone> drag_bones;
    std::size_t drag_main = 0;
    GizmoDragController drag_controller;
    bool drags_a_controller = false;
    bool drags_the_camera = false;
    CameraParameters camera_drag_start;
    session::GizmoTransform controller_value;
    std::vector<GizmoBoneKey> group;
    GizmoDragSpec drag_spec;
    bool drag_armed = false;
    bool dragging = false;
    GizmoDragSpec grab_spec;
    session::GizmoHandleMode grab_mode = session::GizmoHandleMode::Translate;
    bool grab_armed = false;
    float move_amount = 0.0f;
    bool move_snapped = false;
    std::string move_axis_name;
    Vec3 move_axis_vector;
    int candidate_seed_bone = -1;
    std::string candidate_seed_pose_sha256;
    std::string candidate_seed_bone_world;
};

}
}
