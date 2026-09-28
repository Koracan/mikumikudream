// 票 16：操作器拖拽的**数学**（平移 / 旋转手柄把鼠标位移转成骨骼变换）—— 纯函数、无头可调。
//
// 契约（票面第 3 条）：
//
//     输入：射线（鼠标当帧 / 拖拽开始那一帧各一条）、当前变换、约束模式、手柄、轴系、吸附步长
//     输出：**新变换**（或"这个手柄/约束模式组合没有定义" —— 点名报错，不许猜）
//
// 于是 GUI 只负责把鼠标喂进来：gui/gizmo_session.h 的会话把像素变成射线、调本文件的纯函数、
// 把结果交给写回缝；控件（gui/viewport.h）只调会话的三个函数（按下 / 移动 / 松开）。
// tests/test_16_selection.py 用 Python **独立重算**同一条数学（轴-射线最近点 / 平面交点 / 平面夹角），
// 与这里给出的变换逐位对账 —— 不是实现自己造期望值。
//
// ---- 手柄 / 轴系 / 约束模式的定义（唯一处）----
//
//   手柄（GizmoHandle）：
//     TranslateX/Y/Z      一根轴上的平移手柄
//     TranslateYZ/ZX/XY   一个平面里的平移手柄（法向分别是 X / Y / Z）
//     RotateX/Y/Z         绕一根轴的旋转手柄
//     RotateView          绕**视线**的旋转手柄（屏幕上的外圈）
//
//   轴系（GizmoSpace）：
//     World  手柄的轴 = 世界单位轴
//     Local  手柄的轴 = 该骨**父链的世界旋转**作用后的轴（= 骨自己的局部轴在世界里的方向）
//
//   约束模式（GizmoConstraint）：**它是输入的一部分，不是装饰** ——
//     Axis   沿手柄的轴（轴手柄）/ 绕手柄的轴（旋转手柄）
//     Plane  在手柄的平面里（面手柄）/ 绕手柄的轴转、由**平面交点**定角（旋转手柄）
//     View   把轴投到**视平面**上再沿它走（平移）/ 绕**视线**转（旋转）
//
//   组合表（没列出的组合 = 点名报错，不许静默退化成另一条路）：
//     Translate{X,Y,Z}    x Axis / Plane（垂直于该轴的平面）/ View        OK
//     Translate{YZ,ZX,XY} x Plane / View                                  OK（x Axis 无定义 => 报错）
//     Rotate{X,Y,Z}       x Axis / Plane / View（绕视线）                  OK
//     RotateView          x View                                          OK（x Axis / Plane 无定义 => 报错）
//
// ---- 旋转的合成次序（写死，别改）----
//
//   旋转手柄绕**世界轴** a 转 theta：世界姿态 new_world = D(a,theta) . old_world，而世界姿态 =
//   父链世界旋转 . 局部旋转（求值器的语义，见 eval/skeleton_evaluator.h）=>
//
//       new_local = D(父链^-1 . a, theta) . old_local
//
//   也就是"把世界轴搬进局部坐标系、再**左乘**"。空间 = Local 时手柄的轴本来就在局部坐标系里，
//   公式同一个（basis 换成父链世界旋转 => 搬运是恒等）。
#pragma once

#include "core/scene.h"
#include "eval/math.h"
#include "gui/selection.h"   // Ray（像素 -> 射线的唯一实现）

#include <string>

namespace mmdm {
namespace gui {

enum class GizmoHandle {
    TranslateX, TranslateY, TranslateZ,
    TranslateYZ, TranslateZX, TranslateXY,
    RotateX, RotateY, RotateZ, RotateView,
};
enum class GizmoSpace { World, Local };
enum class GizmoConstraint { Axis, Plane, View };

// 名字 <-> 枚举（**唯一**一份：命令行、日志、dump 都取它）。
bool parse_gizmo_handle(const std::string &text, GizmoHandle *out);
bool parse_gizmo_space(const std::string &text, GizmoSpace *out);
bool parse_gizmo_constraint(const std::string &text, GizmoConstraint *out);
const char *gizmo_handle_name(GizmoHandle handle);
const char *gizmo_space_name(GizmoSpace space);
const char *gizmo_constraint_name(GizmoConstraint constraint);
std::string gizmo_handle_list();      // 给 --help / 报错文本用的可读清单

// 手柄是"平移"还是"旋转"（**唯一**一份：拖拽数学与写回缝都取它）。
// 为什么它值得一个函数：写回时要如实说"这一次拖拽覆盖了哪个分量"（平移手柄只写平移、旋转手柄只写旋转）
// —— 那是**这一次拖拽的事实**，不是"怎么落到键上"的判断（后者属算子，ADR-0007）。
bool gizmo_handle_is_rotate(GizmoHandle handle);

// 骨骼的局部变换（**编辑对象**）：平移 + 旋转。挂到键上怎么落地是写回缝（票 32 的算子）的事。
struct GizmoTransform {
    Vec3 translate;
    Quat rotate;
};

// 拖拽的**输入**（一次拖拽开始时定下来，之后每一帧只换射线）。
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

    // 测试注入（命令行没有开关，只有环境变量；默认全关）：
    std::string flip_axis;         // $MMDM_GIZMO_FLIP_AXIS=x|y|z —— 把那根手柄轴取反
    bool ignore_constraint = false;// $MMDM_GIZMO_IGNORE_CONSTRAINT=1 —— 忽略约束模式（一律按 Axis 走）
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

// 手柄的**规范轴**（basis 作用后的单位向量；面手柄给的是它的法向）。
// 自洽性检查与文档都取它 —— "轴反了"这件事只有对着它才有意义。
Vec3 gizmo_handle_axis(GizmoHandle handle, const Quat &basis);

// 变换的指纹（7 个 float32：translate.xyz + rotate.xyzw）。**无头 == GUI** 的通货：
// 无头 dump 与视口控件各自印它，逐位相同才算"两条路给出同一个结果"。
std::string gizmo_transform_sha256(const GizmoTransform &transform);
std::string gizmo_transform_json(const GizmoTransform &transform);

}  // namespace gui
}  // namespace mmdm
