// 票 16：视口拾取的**数学**（射线 ∩ 骨骼胶囊 / 包围盒）—— 纯函数、无头可调；GUI 只负责喂鼠标。
//
// 三条纪律（与票 14/15 同一条形状）：
//
//   ① 这里**没有**几何的第二个来源：骨骼的世界位置来自求值器（SkeletonEvaluator::evaluate 的
//      BonePose::world），包围盒的顶点来自 SkeletonEvaluator::skin（仓库里唯一一套蒙皮，票 14 的
//      顶点点集就是这么来的）。本文件只有**拾取自己的**那两件数学：相机像素 -> 射线、
//      射线 ∩ 骨骼胶囊 / 包围盒。
//
//   ② 判定规则**只有一份**（decide_pick_core）：无头 dump 与视口控件两条路都调它。它的期望值由
//      tests/test_16_selection.py 用 Python **按 dump 出来的几何独立重算**一遍（不是实现自己造期望值）。
//
//   ③ 相机的投影约定**不属于这里**：像素 -> 射线只读相机语义参数 + view 矩阵（eval/camera.cpp 的
//      唯一一份 camera_view_projection），反解时只读**投影矩阵自己的项**（m[0]/m[5]/m[15]），
//      不重写 fov / aspect / near / far 的约定 —— 于是这条反解不可能与 eval/camera.cpp 漂。
//
// ★ 判定的定义（唯一处，测试按它独立重算）★
//
//   候选集 = 模型 0 的骨骼里**可拾取**的那些（pickable = Bone::visible && Bone::user_handleable，
//   资产自带的标志；操作不可的骨永不返回）。每根可拾取的骨有两个判据：
//
//     * **骨骼胶囊**：射线与**有限线段** [head, tail] 的最近距离 <= radius 即命中。
//       head = 该骨的世界位置；tail = 接続先（has_connection_bone 时取那根骨的世界位置，
//       否则把 connection_offset 用该骨的世界矩阵变换过去）—— 两者都来自求值结果。
//       命中的 t = 最近距离处的射线参数。
//     * **包围盒**：世界空间 AABB = 把**权重指向该骨**的那些**蒙皮后**顶点的位置全部包进去。
//       没有顶点指向它的骨没有包围盒（bounds=null，只剩胶囊判据）。
//
//   命中集合 = 两个判据的并集；胜者 = t 最小者；t 相等时：bone 判据优先于 bounds（更精确的那个），
//   再相等时取**下标小**的骨（确定性）。两个判据都没命中 = 未命中（decision.hit=false，bone=-1）。
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 场景世界里的一条射线。direction **已归一化**（t 就是距离）。
struct Ray {
    Vec3 origin;
    Vec3 direction;
};

// 骨骼胶囊的半径（MMD 单位，**声明**在这里，不是藏在实现里：dump 与日志都印它）。
// 0.4 单位 ≈ 3.2 cm：TDA ミク 的骨间距（腕 1.5 / ひざ 1.9 / 首 1.1 单位量级）比它大一个量级，
// 所以"骨骼"判据真的只覆盖骨头自己那根轴，不整条手臂。
constexpr float kBonePickRadius = 0.4f;

// ---- 相机像素 -> 射线（纯函数）----
//
// px/py 以**视口像素**为单位、左上角为原点、y 向下（Qt 的窗口坐标）。
// 约定：aspect 必须是 width/height（与 camera_view_projection 的入参同一个量）。
// 失败（投影矩阵退化：m[0] 或 m[5] 为 0）时返回 false + error 点名，不产生 nan 射线。
bool viewport_pixel_ray(const CameraParameters &camera, float aspect, int width, int height,
                        float px, float py, Ray *out, std::string *error);

// ---- 射线 ∩ 骨架（纯函数；两条判据各自独立可测）----

// 射线与线段 [a,b] 的最近距离 <= radius ⇒ true，*t = 最近处的射线参数（t >= 0）。
bool ray_capsule_hit(const Ray &ray, const Vec3 &a, const Vec3 &b, float radius, float *t);
// 射线与 AABB 求交（slab；起点在盒内时 t = 0；盒在射线背后时 false）。
bool ray_aabb_hit(const Ray &ray, const Vec3 &mn, const Vec3 &mx, float *t);

struct PickCandidate {
    int bone = -1;
    std::string name;
    bool pickable = false;        // 资产标志：visible && user_handleable
    Vec3 head, tail;              // 世界（场景世界）
    float radius = kBonePickRadius;
    std::size_t influence = 0;    // 权重指向该骨、且权重 > 0 的顶点数
    bool has_bounds = false;
    Vec3 bounds_min, bounds_max;  // 世界 AABB（has_bounds 为假时无意义）
    float t_bone = -1.0f;         // -1 = 该判据没命中
    float t_bounds = -1.0f;
};

struct PickDecision {
    bool hit = false;
    int bone = -1;
    std::string name;
    std::string source;           // "bone" / "bounds" / ""（未命中）
    float t = -1.0f;
};

// 判定的**唯一**实现（两个判据都用；dropped = 测试注入时丢掉的判据）：
//   dropped == 0 -> 正常；1 -> 丢掉包围盒；2 -> 丢掉骨骼胶囊。
PickDecision decide_pick_core(const std::vector<PickCandidate> &candidates, int dropped);

// 测试注入（命令行没有开关，只有环境变量；默认全关，命中时打 [WARN] 点名）。
// 两条都让**判定偏离正确判定**或**无中生有地返回一根骨**，由 pick_bone() 的不变量检查当场抓住。
struct PickInjection {
    bool ignore_bounds = false;   // $MMDM_PICK_IGNORE_BOUNDS=1
    bool nearest_bone = false;    // $MMDM_PICK_NEAREST_BONE=1
    bool active() const { return ignore_bounds || nearest_bone; }
};
PickInjection pick_injection_from_environment(std::string *warn_line);

struct PickResult {
    bool ok = false;              // 跑得起来（射线 / 候选集都建出来了）
    std::string error;            // 非空 = 跑不起来（点名）
    std::string violation;        // 非空 = 跑起来了但判定不自洽（注入命中）—— 调用方要判红
    float px = 0.0f, py = 0.0f;
    int width = 0, height = 0;
    float aspect = 1.6f;
    float radius = kBonePickRadius;
    Ray ray;
    CameraParameters camera;
    std::vector<PickCandidate> candidates;
    std::size_t pickable_count = 0;
    std::size_t hit_count = 0;
    PickDecision decision;
    PickInjection injection;
};

// 拾取一次。scene/eval 是**求值后**的那一份（eval 与 model 0 对齐、skin() 已经跑过 ——
// 包围盒用的是蒙皮后的顶点位置，与视口画的顶点是同一批）。
PickResult pick_bone(const Scene &scene, const ModelEvaluation &eval, const CameraParameters &camera,
                     int width, int height, float px, float py, float radius);

// 无头出口：一次拾取的 JSON（schema 固定；tests/test_16_selection.py 钉字段）。
std::string pick_result_json(const PickResult &result);

// 候选集（只有**可拾取**的骨；法/盒的几何与两条判据的 t 都在里面）的 JSON 数组。
// 唯一一份：pick_result_json 与 --gizmo-dump 的每个 op 共用它 —— 对账的人（Python）拿的就是这个。
std::string pick_candidates_json(const std::vector<PickCandidate> &candidates);

}  // namespace gui
}  // namespace mmdm
