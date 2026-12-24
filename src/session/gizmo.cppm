module;

#include <cstddef>
#include <string>
#include <vector>
#include "core/camera.h"
#include "core/gesture_override.h"
#include <array>

export module mmdm.gizmo;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.eval;
import mmdm.math;
import mmdm.model;
import mmdm.motion;
import mmdm.text;
import mmdm.types;

export namespace mmdm {
namespace values {

//   标记的尺寸是逻辑像素：它跟着窗口的缩放走，不跟着相机远近走。一根骨只有一个标记，三层同心——外描边、
//   一圈空隙、中间那块实心。拾取量的是外半径，于是"画多大"与"点多大"是同一个数。
constexpr float kOuterRadiusLogicalPixels = 7.5f;
constexpr float kStrokeLogicalPixels = 2.0f;
constexpr float kGapLogicalPixels = 2.0f;
constexpr float kSolidDiameterLogicalPixels = 7.0f;
//   固定轴那一档的叉：两条斜杠的宽度，与它们从圆心伸到哪儿——描边的内缘（外径减描边，5.5），于是叉与
//   外圈之间不留缝，中心那块实心不再画。
constexpr float kCrossStrokeLogicalPixels = 2.0f;
constexpr float kCrossReachLogicalPixels = kOuterRadiusLogicalPixels - kStrokeLogicalPixels;
constexpr float kBoneLineWidthLogicalPixels = 1.0f;
//   锥口的两点沿垂直于父→子方向各偏外半径，于是锥口宽 = 外径；没有子骨可连时那对线沿这根骨的轴悬在
//   这个长度处。
constexpr float kConeTipLengthLogicalPixels = 25.0f;

//   四族颜色（sRGB 0..1，与参考图同一组数）：普通、选中、选中骨线、IK。骨线与标记的红是两支，不合并。
constexpr float kPlainColour[3] = {100.0f / 255.0f, 100.0f / 255.0f, 230.0f / 255.0f};
constexpr float kSelectedColour[3] = {237.0f / 255.0f, 20.0f / 255.0f, 91.0f / 255.0f};
constexpr float kSelectedLineColour[3] = {255.0f / 255.0f, 50.0f / 255.0f, 50.0f / 255.0f};
constexpr float kIkColour[3] = {255.0f / 255.0f, 155.0f / 255.0f, 0.0f / 255.0f};

//   相机图形的两档：选中是橙，未选中偏暗。视锥的线与注视点那个圆点读的是同一对。
constexpr float kCameraSelectedColour[3] = {255.0f / 255.0f, 155.0f / 255.0f, 0.0f / 255.0f};
constexpr float kCameraPlainColour[3] = {90.0f / 255.0f, 90.0f / 255.0f, 120.0f / 255.0f};

//   骨两档：能平移的骨是方，不能平移的是圆；两者都在屏幕平面上，所以形状本身就是那个多边形。
//   中间那块的记号另有一档：资产写下了固定轴的骨画一个叉，没写的画那块实心（session/selection.cpp 填这一位，
//   画它的仍是同一处）。控制器是模型没有的一根骨，于是它画成能平移的骨那一档：方。画出来的那一处
//   （gpu_render/render_core.cpp）与点得中的那一处（session/selection.cpp）读的都是这两个函数，于是"画多大、
//   画成什么样"与"点多大、点到什么"是同一个数。
enum class BoneMarkerShape { Circle, Square };
constexpr BoneMarkerShape marker_shape_of(bool movable) {
    return movable ? BoneMarkerShape::Square : BoneMarkerShape::Circle;
}
const char *marker_shape_name(BoneMarkerShape shape);

//   这一层只留一条荒唐值上界：超过它的骨架不是"这一层装不下"，是这个模型坏了。
constexpr std::size_t kAbsurdBoneCount = 65536;

//   一句被拒的叠加层：点名骨数、这一层、与那条上界，并且说清是谁坏了。
inline std::string bone_overlay_refusal(std::size_t bones) {
    if (bones <= kAbsurdBoneCount)
        return std::string();
    return TextBuilder()
        .literal("the bone overlay was not drawn: this model has ")
        .integer(static_cast<long long>(bones))
        .literal(" bones to mark, past the ")
        .integer(static_cast<long long>(kAbsurdBoneCount))
        .literal(" this layer will ever draw at once; this model is broken, not the layer too small")
        .take();
}

} // namespace values
} // namespace mmdm

export namespace mmdm {
namespace session {

struct Ray {
    Vec3 origin;
    Vec3 direction;
};

bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height, float px, float py,
                        Ray *out, std::string *error);

//  视口里操作得动的那一根骨：可见、可操作，且不是物理骨骼（挂在动态刚体上的宿主骨由物理驱动，人挪它不算数）。
//  骨骼叠加层画哪几根与视口点得中哪一根读的是这一处，于是"画出来的"与"点得到的"永远是同一组骨；
//  结构视图不读它：要选一根被滤掉的骨，走那条路。
bool bone_can_be_handled(const ModelAsset &asset, std::size_t bone);

//  能平移 / 能旋转：PMX 写在骨上的两个操作许可位。它们只说编辑面，求值、付与、IK、物理写回与 VMD 编码都不读，
//  所以"动作与物理真的动了这根骨"不因为这两位而改变。
bool bone_can_be_translated(const Bone &bone);
bool bone_can_be_rotated(const Bone &bone);

//  骨自己写下的那一根固定轴，方向在它的键空间里（没有写下它时是零向量）。旋转手势只许绕它转。
Vec3 fixed_axis_of(const Bone &bone);

//  数值输入打下去的那一份旋转折到骨自己写下的那一根轴上：q = swing * twist，留下绕那一根的 twist（写进键里
//  的那一份），丢掉的是 swing。没有写下固定轴的骨原样返回（applied=false，一个字节都不改）。这一处读的就是
//  fixed_axis_of 那一格，与旋转手势同一个事实；预览与落笔都从它这里拿旋转，于是两处是同一份旋转。
struct FixedAxisProjection {
    bool applied = false;
    Vec3 axis;                    // 键空间，单位向量；applied=false 时是零向量
    Quat rotation;                // 折算之后写下去的那一份（applied=false 时就是给进来的那一份）
    double kept_degrees = 0.0;    // 留下的 twist：绕那一根转了多少
    double dropped_degrees = 0.0; // 丢掉的 swing：原样写下去会偏出那一根多少
};
FixedAxisProjection project_onto_fixed_axis(const Bone &bone, const Quat &rotation);

//  这一门手势对这一根骨成不成立：平移读"能平移"、旋转读"能旋转"，旋转还要绕 key_axis 那一根（键空间；
//  零向量 = 这一次手势没点名轴，谁都可以）。骨写下了固定轴而这一根不是同一条线时不成立。两条手势入口与属性
//  面板的数值输入都从这里问，视口点选不问它（它读的是上面那条可操作，一根骨可以既点得中又不能平移）。
bool gesture_applies_to(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis = Vec3{});
//  它不成立的时候是哪一条说的：骨自己写下的位，还是骨只绕它自己写下的那一根轴转。
enum class GestureScope { Applies, BitsSayNo, AnotherAxis };
GestureScope gesture_scope_of(const Bone &bone, bool gesture_rotates, const Vec3 &key_axis);

//  叠加层的事实：画出来的骨就是上面那一组（同一处过滤），形状、颜色与尺寸由 session/bone_overlay.h 说。
//  selected 与 main 是骨架里的号；不在这一层里的那几根不算标成选中，主选中也一样。
//  非骨控制器也在这份事实里（它自成一档形状）：位置是它这一帧的世界位置，手势候选压过键。
//  链条的静态事实来自计划那一份（控制器站在哪、哪些骨是链上骨），nullptr = 这份模型没有可读的计划。
values::BoneOverlayFacts bone_overlay_facts_of(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                               const IkChainPlan *plan, const ModelEvaluation &evaluation,
                                               FrameIndex frame, const GestureOverride &candidate,
                                               const std::vector<int> &selected, const std::string &selected_controller,
                                               int main, const HangingWorld *hanging = nullptr);

struct PickCandidate {
    //  骨那一档：骨架里的号；控制器那一档是 -1，名字在 controller 那一格。
    int bone = -1;
    std::string name;
    //  非骨控制器：名字非空时这条候选是它（拾取命中的就是它，不是某根骨）。
    std::string controller;
    //  画出来的那块形状：与叠加层读的是同一处定义（session/bone_overlay.h）。
    values::BoneMarkerShape shape = values::BoneMarkerShape::Circle;
    //  候选在这一张表里的序：深度与像素距离都一样时按它定胜负（骨的号与它同序）。
    int sequence = 0;
    bool pickable = false;
    Vec3 joint;
    //  这一根骨的标记在屏幕上有多大（视口像素，与画那一份读的是同一个数）与它的中心：拾取判的就是这两个，
    //  不再去投影世界里那一圈轮廓。
    float marker_radius = 0.0f;
    Vec2 marker_center;
    float marker_reach = 0.0f;
    bool inside = false;
    float pixel_distance = 0.0f;
    //  沿射线到关节的参数与相机空间深度：重叠的标记里取深度小的那一根。
    float t = -1.0f;
    float depth = 0.0f;
};

struct PickDecision {
    bool hit = false;
    int bone = -1;
    std::string name;
    //  命中的是一个非骨控制器（名字即身份），bone 那一格是 -1。
    std::string controller;
    values::BoneMarkerShape shape = values::BoneMarkerShape::Circle;
    //  候选的序（深度与像素距离都一样时按它定胜负）。
    int sequence = -1;
    std::string source;
    float t = -1.0f;
    float pixel_distance = 0.0f;
    float marker_reach = 0.0f;
};

PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates);

struct PickResult {
    bool ok = false;
    std::string error;
    float px = 0.0f, py = 0.0f;
    int width = 0, height = 0;
    float aspect = 1.6f;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
};

//  相机图形里那个注视点圆点：投影后的圆心加它的像素半径（与画它读的是同一处尺寸声明）。
//  半径是屏幕常数，所以它不读远近，也不读选中项。
struct CameraGazePick {
    bool ok = false;
    std::string error;
    bool inside = false;
    Vec2 centre;
    float radius = 0.0f;
    float pixel_distance = 0.0f;
};

//  view_camera 是视口正看着的那台（它把世界投影到像素上）；look_at 是场景相机的注视点（圆点画在哪儿）。
//  这两条是那个圆点的全部事实：一个像素（投影）与一个半径（尺寸声明），画它的、点它的与读它的都是这里。
bool camera_gaze_pixel(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height, Vec2 *centre,
                       std::string *error);
CameraGazePick pick_camera_gaze(const CameraParameters &view_camera, const Vec3 &look_at, int width, int height,
                                float px, float py);

//  拾取只认"画出来的那个标记"：投影后的圆心加它的像素半径，于是点哪个标记就选哪根骨。它不读选中项：
//  标记的尺寸与颜色都不随选中变，谁来点都一样。控制器那几条读的是叠加层画的同一份计划。
PickResult pick_bone(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                     const PlannedControllers &planned, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, FrameIndex frame, const GestureOverride &candidate,
                     const HangingWorld *hanging = nullptr);

}
}

export namespace mmdm {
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

constexpr float kGizmoHandleScale = 0.75f;
constexpr float kGizmoHandlePixels = 90.0f * kGizmoHandleScale;
constexpr float kGizmoHitTolerancePixels = 6.0f * kGizmoHandleScale;

enum class GizmoHandleMode { Translate, Rotate };
const char *gizmo_handle_mode_name(GizmoHandleMode mode);
std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode);

std::array<GizmoHandle, 2> gizmo_plane_axes(GizmoHandle plane);

struct GizmoHitRequest {
    Vec3 sightline() const;
    Vec2 screen_vector(Vec3 vector) const;

    Vec3 fixed_axis;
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
    std::vector<Vec2> path;
    float opacity = 1.0f;
    GizmoConstraint constraint = GizmoConstraint::Axis;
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
    bool ok = false;
    bool hit = false;
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    float distance = -1.0f;
};

GizmoHandleHit gizmo_hit_handle(const GizmoHandleGeometry &translate, const GizmoHandleGeometry &rotate, Vec2 point);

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

export namespace mmdm {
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
