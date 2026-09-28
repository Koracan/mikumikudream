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
    CameraParameters camera;                // 票 04 的语义参数（导出契约那一套）
    std::string camera_source;              // "motion" / "--camera" / "vmd-key-defaults"
    CameraViewProjection matrices;          // 票 04 的语义参数→矩阵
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

// VMD 相机**键**的默认值 —— 一个键都没有时用它，并且**必须**在 camera_source / 日志里说出来
//（sample_camera() 的注释明确要求调用方自己处理 has_keys == false，别把它当成默认相机）。
// 数值出处 = nanoem 的相机键初始化（third_party/nanoem/vendor/nanoem/ext/document.c:549-556）：
//   fov = 30, distance = -45, is_perspective_view = true, look_at.values[1] = 10。
// 票 16：拾取的射线与视口用的是**同一个**默认相机 —— 提成公开函数，免得出现第二份默认值
//（两份默认值必然漂，而"拾取看不见的东西"是最难查的一类假绿）。
CameraParameters viewport_default_camera(FrameIndex frame);

// 求值一帧、蒙皮两个实例、算好相机与实例矩阵，产出「要上传的那份数据」。
// 失败（读模型/动作失败、蒙皮结果不齐、实例规格坏、注入规格坏…）时 ok=false 且 error 点名。
ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

// 无头出口：把 ViewportScene **原样**写成 JSON（schema 固定；tests/test_14_viewport.py 钉字段）。
std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

// **上传字节**的指纹 = sha256（所有实例的顶点字节 + 所有实例的索引字节）。
// 「两条路打的是同一份数据」这句话就落在这一个函数上：数据路径（dump）与渲染路径
// （上传之后按**同一批 vector** 再算一次）调的都是它 —— 两边印出来的值必须逐字相同。
std::string viewport_scene_fingerprint(const ViewportScene &scene);

}  // namespace gui
}  // namespace mmdm
