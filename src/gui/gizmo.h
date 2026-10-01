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

// ================================ 票 18：屏幕空间的手柄命中 ================================
//
// ★ 这一节补的是原来登记的那条缺口（gui/viewport.h 里"手柄由 UI/脚本点名"那一格）：
//   票 16 的手柄是**由 UI/脚本点名**的（set_drag_spec），"鼠标真的抓住了红箭头"这件事没证过。
//   本节就是那件事的**唯一实现**：像素 -> 命中哪个手柄（纯函数、无头可调、由 Python 独立重算）。
//
// ---- 手柄在屏幕上的几何（唯一定义；测试按它独立重算，不许在别处再写一份）----
//
//   * 枢轴 P = 选中骨的**世界位置**（BonePose::world 的平移列）；P_screen = project(P)；
//   * 一根**轴手柄**（translate_x/y/z 或 rotate_x/y/z）的屏幕几何 = 线段
//         [P_screen, project(P + a * L)]
//     其中 a = 那根手柄的**世界轴**（`gizmo_handle_axis()` —— 与拖拽用的是**同一个**函数，
//     所以"抓到的手柄"与"拖的轴"不可能漂），L = handle_pixels × **枢轴处的世界/像素比**：
//         L = handle_pixels * (2 * z_cam / (p11 * height))      （透视；z_cam = view * P 的 z）
//         L = handle_pixels * (2 / (p11 * height))              （正交）
//     也就是"手柄的**世界**长度取得让一根**垂直于视线**的轴在屏幕上正好 handle_pixels 像素长"。
//     于是轴越接近视线方向，线段越短（真实的透视缩短）——短到 < 1 像素就**退场**（degenerate，
//     屏幕上分不清方向）。**注意**：不许把投影出来的方向"归一化"成固定长度 —— 那会把一根
//     几乎与视线平行的轴放大成一根 90 像素的箭头（实测过：默认相机下 +Z 轴 1.4 像素的投影
//     被放大成与 +Y 轴一模一样的一根竖线，于是"点哪根手柄"变成两义）；
//   * **rotate_view** 的屏幕几何 = 圆心 P_screen、半径 handle_pixels 的**圆环**（屏幕上的外圈）；
//   * **候选集** = 当前 `GizmoHandleMode` 的三根轴手柄（translate -> translate_x/y/z；rotate -> rotate_x/y/z），
//     rotate 模式再加 rotate_view。**平面手柄**（translate_yz/zx/xy）没有屏幕命中判据 —— 登记的范围；
//     —— 候选集只有 gui/gizmo.cpp 的 gizmo_hit_handle() 里那一份（平面手柄仍然可以由 UI/脚本点名去拖，只是不参与"点到哪一根"）。
//     ★ 现在**没有任何 UI 暴露**平面手柄：控件树里没有手柄控件、视口不画手柄、鼠标那条路的候选集
//     只有轴手柄 + rotate 外圈（票 18 实测）★。规则：**谁把平面手柄暴露到画面上（画出来 / 让用户点到），
//     谁就要带上屏幕空间命中判据** —— 今天不做这条判据，是因为今天没有用户能触发它；
//   * 每根候选的**距离** = 点击像素到它几何的欧氏距离（像素）；
//   * **判定** = 距离**最小**的候选；最小距离 > tolerance_pixels ⇒ **未命中**
//     （`hit=false`）—— 不许退化成"最近的那一根"（那是反证要破坏的规则，见 $MMDM_GIZMO_HIT_NEAREST）。
//     距离完全相等时按候选的固定顺序（x, y, z, rotate_view）先到先得。
//
// ---- 投影（唯一一份）----
//
// `project_world_to_pixel()` 只读**投影矩阵自己的项**（m[0] / m[5] / m[15]）—— 与拾取的
// `viewport_pixel_ray()` 反解用的是同一组项、同一条纪律（fov / aspect / near / far 的约定**没有**在
// 这里重写；唯一那份约定在 eval/camera.cpp）。m[15] != 0 ⇒ 正交，否则透视（与反解判据同一个）。
struct Vec2 {
    float x = 0.0f, y = 0.0f;
};

// 手柄在屏幕上的长度（像素）与命中容差（像素）。**声明**在这里，dump 与日志都印它 ——
// 判据里的这两个数是"说出来的话"，不是藏在实现里的魔数。
constexpr float kGizmoHandlePixels = 90.0f;
constexpr float kGizmoHitTolerancePixels = 8.0f;

// 手柄的两种模式（"这一次是平移手柄还是旋转手柄"）。为什么需要它：同一根轴上平移与旋转的
// 屏幕几何重合，只有模式能区分 —— 它就是 GUI 里那排"平移 / 旋转"按钮的状态。
enum class GizmoHandleMode { Translate, Rotate };
bool parse_gizmo_handle_mode(const std::string &text, GizmoHandleMode *out);
const char *gizmo_handle_mode_name(GizmoHandleMode mode);
std::string gizmo_handle_mode_list();
// 这个模式下有哪几根候选手柄（固定顺序；轴手柄在前，rotate_view 在最后）。
std::vector<GizmoHandle> gizmo_handle_mode_handles(GizmoHandleMode mode);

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

// 一根候选手柄的屏幕几何与距离（**全部**打出来：对账的人要能按它独立重算）。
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
    // 最近的那根候选在 candidates 里的下标（-1 = 一个候选都没跑出来）。
    // **不**等于"命中"：hit=false 时它只是"离得最近的那一根"（报告与点名要用它）。
    int winner_index = -1;
    int degenerate_count = 0;      // 退场的候选数
    bool injected = false;         // $MMDM_GIZMO_HIT_NEAREST 注入过（**测试注入**）
    std::vector<GizmoHitCandidate> candidates;
};

// 判定核心（**唯一一份**）：ignore_tolerance = true 就是"恒返回最近的那一根"（注入走的正是它）。
// 它只做判定（几何原样带回去），轴的"退化"候选在这里退场。
GizmoHandleHit decide_handle_hit_core(const GizmoHitRequest &request,
                                      const std::vector<GizmoHitCandidate> &candidates,
                                      bool ignore_tolerance);
// 命中报告的"跑过了没有"：点名的入口会把它置真（attempted=true 之后 ok/hit 才有意义）。

// 测试注入（命令行没有开关，只有环境变量；默认关）：$MMDM_GIZMO_HIT_NEAREST=1 —— 判定**忽略容差**、
// 恒返回最近的那一根手柄。命中时 warn_line 是那条 [WARN]（"这是测试注入，不是正常路径"）。
bool gizmo_hit_injection_active(std::string *warn_line);

// ★ 唯一的命中入口 ★ 像素 -> 命中哪一根手柄（或"没命中"）。
GizmoHandleHit gizmo_hit_handle(const GizmoHitRequest &request, float px, float py);

// 命中报告的 JSON（字段固定；tests/test_18_*.py 与 Python 独立重算都读它）。
std::string gizmo_hit_json(const GizmoHandleHit &hit);

}  // namespace gui
}  // namespace mmdm
