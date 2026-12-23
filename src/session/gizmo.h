#pragma once

#include "core/model_asset.h"
#include "core/math.h"
#include "session/selection.h"

#include <string>
#include <vector>

namespace mmdm {
namespace values {

enum class GizmoHandle {
    TranslateX,
    TranslateY,
    TranslateZ,
    TranslateYZ,
    TranslateZX,
    TranslateXY,
    TranslateView,
    RotateX,
    RotateY,
    RotateZ,
    RotateView,
};
enum class GizmoSpace { World, Local };
enum class GizmoConstraint { Axis, Plane, View };
//   一次点击怎么改集合：替换（清空再加）、加选（并进去）、移除（拿掉那一根）。
enum class SelectMode { Replace, Add, Remove };

bool parse_select_mode(const std::string &text, SelectMode *out);
const char *gizmo_handle_name(GizmoHandle handle);
const char *gizmo_constraint_name(GizmoConstraint constraint);
const char *select_mode_name(SelectMode mode);
std::string gizmo_handle_list();
const std::vector<std::string> &select_mode_names();

bool gizmo_handle_is_rotate(GizmoHandle handle);

struct GizmoTransform {
    Vec3 translate;
    Quat rotate;
};

struct GizmoDragRequest {
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    Vec3 pivot;
    Quat basis;
    Vec3 view_forward;
    GizmoTransform start;
    session::Ray start_ray;
    float snap = 0.0f;
    //  绕这一根世界轴转：只有骨自己写下了固定轴、而这一次手势没点名轴时才有人填（零向量 = 手柄说）。
    Vec3 turn_around;
    bool has_screen = false;
    Mat4 view;
    Mat4 projection;
    int width = 0, height = 0;
    Vec2 start_pixel;
    Vec2 current_pixel;
    Vec2 previous_pixel;
    Vec2 pivot_pixel;
    Vec3 view_right;
    Vec3 view_up;
    float world_per_pixel = 0.0f;
    bool has_previous = false;
    session::Ray previous_ray;
    float previous_raw_amount = 0.0f;
    float previous_effective_amount = 0.0f;
    Vec3 previous_raw_translate;
    Vec3 previous_effective_translate;
    bool precision = false;
    bool has_numeric = false;
    float numeric_value = 0.0f;
};

struct GizmoDragOutcome {
    bool ok = false;
    std::string error;
    //   收尾产出的是世界空间的那一个增量：平移是位移向量，旋转是绕世界轴 axis 转 angle。
    bool rotates = false;
    Vec3 world_translate;
    Vec3 axis;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    float component_snap = 0.0f;
    GizmoConstraint used_constraint = GizmoConstraint::Axis;
    float raw_amount = 0.0f;
    float effective_amount = 0.0f;
    Vec3 raw_translate;
    Vec3 effective_translate;
    float snap_step = 0.0f;
    bool precision = false;
    bool numeric = false;
};

GizmoDragOutcome gizmo_drag(const GizmoDragRequest &request, const session::Ray &ray);

struct GizmoKeySpace {
    GizmoTransform transform;
    bool snapped = false;
};

//   世界空间的那一个增量换成键空间的数：换算只有这一处，两种手柄、指针拖拽与 G / R 都读它。
//   parent_world_rotation 是父骨在该帧的世界旋转（根骨的父链就是模型整体的变换）。
GizmoKeySpace gizmo_key_space(const GizmoTransform &start, const GizmoDragOutcome &drag,
                              const Quat &parent_world_rotation);

Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis);

//  这一次旋转绕的那一根世界轴，以及"这根轴是不是这一次手势自己点名的"（握手柄 / 按了换轴键 = 点名了）。
//  没点名的那一档由骨自己写下的固定轴填（GizmoDragRequest::turn_around）。拖拽与"这根骨让不让绕"读同一处。
Vec3 gizmo_rotation_axis(const GizmoDragRequest &request, bool *request_named_axis = nullptr);

//  世界与键空间之间换一根轴：与 gizmo_key_space 那一份换算同一处（同一个父骨世界旋转）。
Vec3 gizmo_key_axis(const Vec3 &world_axis, const Quat &parent_world_rotation);
Vec3 gizmo_world_axis(const Vec3 &key_axis, const Quat &parent_world_rotation);

constexpr float kGizmoHandlePixels = 90.0f;
constexpr float kGizmoHitTolerancePixels = 8.0f;

enum class GizmoHandleMode { Translate, Rotate };
const char *gizmo_handle_mode_name(GizmoHandleMode mode);
std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode);

struct GizmoHitRequest {
    Mat4 view;
    Mat4 projection;
    int width = 0, height = 0;
    Vec3 pivot;
    Quat basis;
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    float handle_pixels = kGizmoHandlePixels;
    float tolerance_pixels = kGizmoHitTolerancePixels;
};

struct GizmoHitCandidate {
    GizmoHandle handle = GizmoHandle::TranslateX;
    std::string name;
    Vec3 axis;
    Vec2 screen_a;
    Vec2 screen_b;
    float radius = -1.0f;
    float distance = -1.0f;
    bool degenerate = false;
};

// 一份屏幕空间的候选（定长与容差都在这一份里）：命中判定与画出来的手柄都只读它。
struct GizmoHandleGeometry {
    bool ok = false;
    std::string error;
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    int width = 0, height = 0;
    float handle_pixels = kGizmoHandlePixels;
    float tolerance_pixels = kGizmoHitTolerancePixels;
    Vec3 pivot;
    Quat basis;
    Vec2 pivot_screen;
    Vec3 view_forward;
    std::vector<GizmoHitCandidate> candidates;
    int degenerate_count = 0;
};

GizmoHandleGeometry gizmo_handle_geometry(const GizmoHitRequest &request);

//  画了几族手柄、选择里能做到它们各几根：一族只有在选择里至少一根骨能做到它时才画（控制器不是骨，
//  它两个手势都成立，选中它时两族都画）。这一份是画那一处与读数那一处的同一个来源。
struct GizmoHandleFamilyReading {
    int selected = 0;
    int can_translate = 0;
    int can_rotate = 0;
    int families_drawn = 0;
    bool translate_drawn = false;
    bool rotate_drawn = false;
};

struct GizmoHandleHit {
    bool attempted = false;
    bool ok = false;
    std::string error;
    float px = 0.0f, py = 0.0f;
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    std::string mode_name;
    int width = 0, height = 0;
    float handle_pixels = kGizmoHandlePixels;
    float tolerance_pixels = kGizmoHitTolerancePixels;
    Vec3 pivot;
    Quat basis;
    Vec2 pivot_screen;
    Vec3 view_forward;
    bool hit = false;
    GizmoHandle handle = GizmoHandle::TranslateX;
    std::string handle_name;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float distance = -1.0f;
    int winner_index = -1;
    int degenerate_count = 0;
    std::vector<GizmoHitCandidate> candidates;
};

GizmoHandleHit decide_handle_hit_core(const GizmoHitRequest &request, const std::vector<GizmoHitCandidate> &candidates,
                                      bool ignore_tolerance);

GizmoHandleHit gizmo_hit_handle(const GizmoHitRequest &request, float px, float py);

//   HUD 读的那一份实际手势反馈：模式、空间、约束、轴、实际量、精调/吸附状态与可动数量。
struct GizmoFeedback {
    bool active = false;
    bool modal = false;
    bool numeric = false;
    std::string numeric_text;
    std::string mode;
    std::string space;
    std::string constraint;
    std::string handle;
    std::string axis_name;
    Vec3 axis;
    Vec3 translation;
    float amount = 0.0f;
    float degrees = 0.0f;
    bool snapped = false;
    bool precision = false;
    float snap_step = 0.0f;
    int moved_bones = 0;
    int selected_bones = 0;
    int skipped_bones = 0;
    std::string unavailable;
};

}
}
