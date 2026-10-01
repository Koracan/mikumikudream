// 票 14：视口的**数据路径** —— 它算出来的就是「要上传的那份数据」，没有第二份。
//
// 为什么把它与渲染分开（本票最重要的一条设计）：
//   * QRhiWidget 的 RHI 在 offscreen 平台下**拿不到**（Qt 的 QBackingStoreRhiSupport::create()
//     要求平台插件有 QPlatformIntegration::RhiBasedRendering；offscreen 没有）
//     ⇒ 自动化测试不能依赖真渲染；
//   * 所以视口分成两半：**数据路径**（相机矩阵 / 实例变换 / 蒙皮顶点缓冲）与**渲染路径**
//     （QRhiWidget + D3D11 断言）。数据路径有一份**无头可验**的出口：--viewport-dump <file.json>
//     把「它实际会拿去上传的那份数据」按文本打出来。
//   * 两条路**必须打同一份数据**：两个模式都调本文件的 build_viewport_scene()，渲染路径上传的
//     就是 ViewportInstanceData::vertices / ::indices 这**两个 vector 本身**（没有再拷一份），
//     而 fingerprint 是对这两个 vector 的**字节**算的 sha256 ⇒ dump 里印的 fingerprint
//     与渲染路径印的必须逐字相同（tests/test_14_viewport.py 与验收证据都拿它当"同一份数据"的字据）。
//
// 「只有一套蒙皮实现」怎么落地的：顶点**只**来自 SkeletonEvaluator::skin()（票 04 的实现，
// 唯一一份；CLI 的 dump_bones --vertices 走的就是它），本文件一行蒙皮数学都不写：
//   * 求值/蒙皮：eval/skeleton_evaluator.h（SkeletonEvaluator::evaluate + ::skin）；
//   * 实例变换：core/instance_transform.h 的 instance_transform_basis()（唯一一份四元数→旋转矩阵），
//     这里只把它的 3x3 + 平移**摆进**行主序 4x4（一个赋值循环，没有任何数学）；
//   * 相机：eval/camera.h 的 camera_view_projection()（票 04 的语义参数→矩阵，唯一一份）。
#pragma once

#include "core/instance_transform.h"
#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "gui/session_camera.h"   // 票 34：会话相机（有相机轨用它、没有才退回默认值）的**唯一**实现

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 上传的顶点格式：交错 [x, y, z, nx, ny, nz]（float32，24 字节/顶点）。
// 这是**唯一**的格式声明处：数据路径按它交错、渲染路径按它建 QRhiVertexInputLayout、
// 文档与测试也取这一行。坐标是**场景世界**（蒙皮矩阵已经含实例变换，见 eval/skeleton_evaluator.h）。
constexpr int kViewportVertexFloats = 6;
constexpr int kViewportVertexStride = kViewportVertexFloats * 4;
constexpr const char *kViewportVertexFormat = "interleaved float32 x6: position.xyz normal.xyz";

// 一个实例要上传的东西（**两个 vector 就是上传的那两个 buffer**）。
struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;                       // 人读的名字（PMX 模型名 + 实例号）
    InstanceTransform transform;            // 场景对象的状态（core/scene.h 的**唯一**存放处）
    Mat4 model_matrix;                      // instance_transform_basis() 摆成的行主序 4x4
    std::vector<float> vertices;            // 交错顶点（场景世界）
    std::vector<std::uint32_t> indices;     // 三角面索引（PMX 原样）
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    std::string vertex_bytes_sha256;
    std::string index_bytes_sha256;
};

struct ViewportScene {
    bool ok = false;
    std::string error;                      // 非空 = 建不出来（点名）
    int start_frame = 0;
    int frame = 0;
    float aspect = 1.6f;                    // 视口像素的宽/高（相机矩阵的唯一渲染细节）
    // ---- 相机（票 34：**会话相机** —— gui/session_camera.h 是它的唯一实现）----
    CameraParameters camera;                // 票 04 的语义参数（导出契约那一套）
    std::string camera_source;              // "motion(<路径>)" / "camera(<路径>)" / "vmd-key-defaults"
    bool camera_from_track = false;         // true = 这一帧真的来自相机轨；false = 没有轨道 ⇒ 默认相机
    CameraViewProjection matrices;          // 票 04 的语义参数→矩阵（aspect = 上面那个）
    // view+projection 的 sha256（票 34）：与 --gizmo-dump（拾取那一半）对账「是不是同一台相机」。
    std::string camera_matrix_sha256;
    std::vector<ViewportInstanceData> instances;
    // 所有实例的顶点字节 + 索引字节的 sha256。**上传的那份数据**的指纹：dump 与渲染路径都印它。
    std::string fingerprint;
    std::size_t vertex_bytes = 0;
    std::size_t index_bytes = 0;
    std::vector<std::string> log;           // [INFO]/[WARN] 行（调用方原样打出来）
};

struct ViewportSceneRequest {
    std::string model_path;                 // 同一个 PMX 读一次、放两个实例
    std::string motion_path;                // 可选：模型动作（其中若有相机段，也当相机来源）
    std::string camera_path;                // 可选：相机动作（覆盖上面那个相机来源）
    int start_frame = 0;                    // 求值起点（与 dump_bones 的 --start 同义）
    int frame = 0;                          // 要求值/要显示的帧
    int width = 1280;                       // 视口像素（只影响相机矩阵的 aspect）
    int height = 800;
    std::string instances_spec;             // instance_transform_parse() 的语法（唯一一份解析）
    int print_vertices = 8;                 // dump 里每个实例打几个顶点（0 = 全打）
    std::string corrupt_vertex;             // $MMDM_VIEWPORT_CORRUPT_VERTEX（测试注入，见 .cpp）
};

// 票 34：**默认相机**（viewport_default_camera）与「有相机轨就用轨道」这条选择现在同住
// gui/session_camera.h —— 本文件只是它的一个消费者（--viewport-dump / 渲染路径都用同一份）。
// 视口与拾取（gui/gizmo_session.h）因此不可能拿到两台不同的相机。

// 求值一帧、蒙皮两个实例、算好相机与实例矩阵，产出「要上传的那份数据」。
// 失败（读模型/动作失败、蒙皮结果不齐、实例规格坏、注入规格坏…）时 ok=false 且 error 点名。
ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

// ================================ 票 18：从**会话**装配要上传的那份数据 ================================
//
// 票 14 的 build_viewport_scene() 每次都"按路径重新装载一次"（文件进 -> 求值 -> 蒙皮）。票 18 的闭环
// 要的是另一件事：**编辑之后，上传给渲染的那批字节必须等于"对**被编辑过的那份数据**重新求值的结果"**。
// 于是本函数吃的是**会话**（gui/timeline.h 的 TimelineSession：它手里那份 Scene 正是写回缝改过的那一份），
// 走的是**同一套**装配（交错顶点 / 索引 / 指纹只有一份实现 —— 本文件的私有 helper），差别只有两处：
//
//   ① 数据来源 = 传进来的会话（内存里那份，可能被编辑过），**不再**读文件、**不再**另建求值器；
//   ② 实例数 = 会话里的模型实例数（时间轴会话是 1 个；--viewport-dump 是票 14 要求的 2 个）。
//      所以「与 --viewport-dump 逐位对账」是按**实例 0** 比的（同一条摆放 + 同一批顶点字节）——
//      这条口径的唯一实现 = 下面的 build_viewport_scene_from_session()，不是"差不多"。
//
// 三条纪律：
//   * **不改编辑数据、不改帧号**：只读会话（蒙皮会写求值器自己的 skinned_* 缓存，那不是编辑数据）；
//   * 调用方必须先把会话弄到 request.frame（`display_frame() == frame`）—— 不满足就**点名拒绝**：
//     "上传的是别的帧的字节"是最难查的一类假绿；
//   * 相机与视口/拾取用的是**同一个** session_camera_at()（不许这里再算一份）。
struct SessionSceneRequest {
    int frame = 0;            // 要求值/要上传的那一帧（会话必须已经停在它上面）
    int width = 1280;         // 视口像素（只影响相机矩阵的 aspect）
    int height = 800;
};

// 类的前向声明：本文件只要一个引用（完整定义在 gui/timeline.h，由 .cpp 引入）。
class TimelineSession;
ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session);

// 无头出口：把 ViewportScene **原样**写成 JSON（schema 固定；tests/test_14_viewport.py 钉字段）。
std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

// **上传字节**的指纹 = sha256（所有实例的顶点字节 + 所有实例的索引字节）。
// 「两条路打的是同一份数据」这句话就落在这一个函数上：数据路径（dump）与渲染路径
// （上传之后按**同一批 vector** 再算一次）调的都是它 —— 两边印出来的值必须逐字相同。
std::string viewport_scene_fingerprint(const ViewportScene &scene);

}  // namespace gui
}  // namespace mmdm
