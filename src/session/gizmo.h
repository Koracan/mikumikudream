#pragma once

#include "core/scene.h"
#include "eval/math.h"
#include "session/selection.h"   // Ray（像素 -> 射线的唯一实现）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

enum class GizmoHandle {
    TranslateX, TranslateY, TranslateZ,
    TranslateYZ, TranslateZX, TranslateXY,
    RotateX, RotateY, RotateZ, RotateView,
};
enum class GizmoSpace { World, Local };
enum class GizmoConstraint { Axis, Plane, View };

bool parse_gizmo_handle(const std::string &text, GizmoHandle *out);
bool parse_gizmo_space(const std::string &text, GizmoSpace *out);
bool parse_gizmo_constraint(const std::string &text, GizmoConstraint *out);
const char *gizmo_handle_name(GizmoHandle handle);
const char *gizmo_space_name(GizmoSpace space);
const char *gizmo_constraint_name(GizmoConstraint constraint);
std::string gizmo_handle_list();      // 给 --help / 报错文本用的可读清单

bool gizmo_handle_is_rotate(GizmoHandle handle);

struct GizmoTransform {
    Vec3 translate;
    Quat rotate;
};

struct GizmoDragRequest {
    GizmoHandle handle = GizmoHandle::TranslateX;
    GizmoSpace space = GizmoSpace::World;
    GizmoConstraint constraint = GizmoConstraint::Axis;
    Vec3 pivot;                    // 拖拽枢轴（场景世界）= 该骨的世界位置
    Quat basis;                    // 手柄轴系：World -> 单位；Local -> 该骨父链的世界旋转
    Vec3 view_forward;             // 相机的前向（世界，单位）：constraint=View 用它
    GizmoTransform start;          // 拖拽开始时的当前变换
    Ray start_ray;                 // 拖拽开始时的射线（鼠标按下那一帧）
    float snap = 0.0f;             // 0 = 关；> 0 = 平移的步长（MMD 单位）/ 旋转的步长（度）

    std::string flip_axis;         // $MMDM_GIZMO_FLIP_AXIS=x|y|z —— 把那根手柄轴取反
    bool ignore_constraint = false;// $MMDM_GIZMO_IGNORE_CONSTRAINT=1 —— 忽略约束模式（一律按 Axis 走）
    //   这一跑被点名开了哪几条缝，**写成它们自己的名字**（例如 "$MMDM_GIZMO_IGNORE_CONSTRAINT=1"）。
    //   为什么放在请求里：那两句"我开了哪条缝"的话必须进**答案**（violation），而缝的名字只该有一个
    //   来源 —— 读那两条环境变量的那一处（gizmo_session_ops.cpp 的 begin_drag）。这个头文件因此
    //   一个环境变量名都不认识。
    std::string injected_seams;
};

struct GizmoDragOutcome {
    bool ok = false;
    std::string error;             // 非空 = 这个组合没有定义 / 几何退化（点名）
    std::string violation;         // 非空 = 跑起来了但自洽性检查没过（注入命中）—— 调用方判红
    GizmoTransform transform;      // 输出：新变换
    Vec3 axis;                     // 实际用的手柄轴（世界，单位）
    std::string axis_name;
    float amount = 0.0f;           // 沿轴的距离 / 绕轴的弧度（**未吸附**时的量）
    bool snapped = false;
    GizmoConstraint used_constraint = GizmoConstraint::Axis;   // 实际走的那条约束路
};

GizmoDragOutcome gizmo_drag(const GizmoDragRequest &request, const Ray &ray);

Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis);

std::string gizmo_transform_sha256(const GizmoTransform &transform);
std::string gizmo_transform_json(const GizmoTransform &transform);

//     几乎与视线平行的轴放大成一根 90 像素的箭头（实测过：默认相机下 +Z 轴 1.4 像素的投影
//     （`hit=false`）—— 不许退化成"最近的那一根"（那是反证要破坏的规则，见 $MMDM_GIZMO_HIT_NEAREST）。
// 这里重写；唯一那份约定在 eval/camera.cpp）。m[15] != 0 ⇒ 正交，否则透视（与反解判据同一个）。
struct Vec2 {
    float x = 0.0f, y = 0.0f;
};

constexpr float kGizmoHandlePixels = 90.0f;
constexpr float kGizmoHitTolerancePixels = 8.0f;

enum class GizmoHandleMode { Translate, Rotate };
bool parse_gizmo_handle_mode(const std::string &text, GizmoHandleMode *out);
const char *gizmo_handle_mode_name(GizmoHandleMode mode);
std::string gizmo_handle_mode_list();
std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode);

//   drag / grab 那两条的语法：它们自己也只有**这一份**（下面那个函数由它们拼出来，窗口那一路
//   的 op 语法直接读它）。字面上有两个名字的事实是“帮助里写的语法与真解析的语法漂开”。
std::string gizmo_drag_grab_syntax_text();

//   手柄操作器语法的**唯一一份**文本（英文，接口文本）：入口的参数表渲染它、解析器点名一条
//   认不出来的 op 时印它、窗口那一路的 drag:/grab: 也读它。手柄清单与手柄模式清单不是第二份
//   字面量，是上面那两个函数 —— 于是"帮助里写的那套语法"与"真解析的那套语法"不可能漂开。
//   （这一份里没有真的换行：源码目录没有行尾规则，换行一律写成转义。）
std::string gizmo_op_syntax_text();

// 世界点 -> 视口像素（左上角原点、y 向下）。失败（矩阵退化 / 点在相机背后）⇒ false + error 点名。
bool project_world_to_pixel(const Mat4 &view, const Mat4 &projection, int width, int height,
                            const Vec3 &point, Vec2 *out, std::string *error);

struct GizmoHitRequest {
    Mat4 view;                 // 会话相机的 view（朝向与眼位都在里面）
    Mat4 projection;           // 会话相机的 projection（aspect 已经算进去）
    int width = 0, height = 0; // 视口像素
    Vec3 pivot;                // 手柄原点（选中骨的世界位置）
    Quat basis;                // 轴系：World -> 单位阵；Local -> 该骨父链的世界旋转
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    float handle_pixels = kGizmoHandlePixels;
    float tolerance_pixels = kGizmoHitTolerancePixels;
};

struct GizmoHitCandidate {
    GizmoHandle handle = GizmoHandle::TranslateX;
    std::string name;
    Vec3 axis;                 // 世界轴（单位；rotate_view = 视线方向）
    Vec2 screen_a;             // 轴手柄 = 线段起点（= 枢轴的屏幕位置）；圆环 = 圆心
    Vec2 screen_b;             // 轴手柄 = 线段终点；圆环 = 圆心 + (半径, 0)（配合 radius 读）
    float radius = -1.0f;      // >= 0 = 圆环半径（像素）；-1 = 轴手柄（线段）
    float distance = -1.0f;    // 点击像素到它的距离（像素）
    bool degenerate = false;   // 轴与视线平行（投影退化成一个点）⇒ 这根退场，不参与判定
};

struct GizmoHandleHit {
    bool attempted = false;        // 真的跑过命中（只有一个像素反过来问过它）—— 没跑过时下面几格没有意义
    bool ok = false;               // 建得出来（矩阵/像素/枢轴都在可投的范围内）
    std::string error;             // 非空 = 建不出来（点名）
    std::string violation;         // 非空 = 跑起来了但判定不自洽（注入命中）—— 调用方判红
    float px = 0.0f, py = 0.0f;
    GizmoHandleMode mode = GizmoHandleMode::Translate;
    std::string mode_name;
    int width = 0, height = 0;
    float handle_pixels = kGizmoHandlePixels;
    float tolerance_pixels = kGizmoHitTolerancePixels;
    Vec3 pivot;                    // 手柄原点的世界位置（判定用的是它）
    Quat basis;
    Vec2 pivot_screen;
    Vec3 view_forward;             // 视线方向（世界，单位）—— rotate_view 的轴与"轴是否退化"看它
    bool hit = false;              // 命中（false = 没抓住任何手柄）
    GizmoHandle handle = GizmoHandle::TranslateX;   // hit 为真时有效
    std::string handle_name;
    float distance = -1.0f;        // 离得最近的那根候选到点击像素的距离（像素；未命中时也填）
    int winner_index = -1;
    int degenerate_count = 0;      // 退场的候选数
    bool injected = false;         // $MMDM_GIZMO_HIT_NEAREST 注入过（**测试注入**）
    std::vector<GizmoHitCandidate> candidates;
};

GizmoHandleHit decide_handle_hit_core(const GizmoHitRequest &request,
                                      const std::vector<GizmoHitCandidate> &candidates,
                                      bool ignore_tolerance);

bool gizmo_hit_injection_active(std::string *warn_line);

GizmoHandleHit gizmo_hit_handle(const GizmoHitRequest &request, float px, float py);

std::string gizmo_hit_json(const GizmoHandleHit &hit);

}  // namespace gui
}  // namespace mmdm
