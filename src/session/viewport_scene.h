#pragma once

#include "core/instance_transform.h"
#include "core/scene.h"
#include "cpu_render/vertex_format.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "session/session_camera.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   多少个 float 一格、stride 多少、那句格式文本长什么样：都住在 cpu_render（渲染那一侧的唯一一份
//   声明）。装配与窗口那一跑读的是它，这里不留第二份。

//   两个实例的默认摆放（"1:" = 第一个实例跟着会话本身，"t=12,0,0" = 沿 x 平移 12）。它住在
//   ViewportSceneRequest 这一层：视口的数据参数由三处读它（声明表的帮助句、数据装配、脚本），
//   所以默认值不是第二份字面量。
constexpr const char *kDefaultInstancesSpec = "1:t=12,0,0";

struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;                       // 人读的名字（PMX 模型名 + 实例号）
    InstanceTransform transform;            // 场景对象的状态（core/scene.h 的**唯一**存放处）
    Mat4 model_matrix;                      // instance_transform_basis() 摆成的行主序 4x4
    std::vector<float> vertices;            // 交错顶点（场景世界）：每顶点九个 float，见 cpu_render
    std::vector<std::uint32_t> indices;     // 三角面索引（PMX 原样）
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    //   这一份顶点流里有几个顶点被**两个以上**材质引用（资产缺陷：颜色取先出现的那个材质色）。
    //   装配照数记下来，装配完由调用方报**一行** [WARN]（几个实例是同一份 PMX，按模型报一次）。
    std::size_t shared_material_vertices = 0;
    //   **点名才算**的那两份内容摘要（这一个实例的顶点流 / 索引流）。装配一个字节都不喂给哈希：
    //   它们由要求这两枚值的那两条路自己现算（--viewport-dump 的数据路径、gizmo 的证据）。
    //   空 = 这一份没有人点名要（不是"算过、值为空"）。
    std::string vertex_bytes_sha256;
    std::string index_bytes_sha256;
};

//   这一批要上传的字节的**身份**：回答"这一批是不是刚装配交过来的那一批"。
//   它**不是内容摘要** —— 不同的字节可以给出同一个身份。想确认"字节一模一样"的地方必须**点名**
//   （点名的那几条入口自己现算一份内容摘要，见 viewport_scene_digest）。
//   装配时它只是把几个数拼成一行：**一个字节都不喂给 sha256**。
struct ViewportBatchIdentity {
    int frame = 0;                 // 这一批是哪一帧装配出来的
    int start_frame = 0;           // 起始帧（同一个帧号在别的起点上是另一批）
    std::string preview;           // 预览态："start-frame" / "current-state" / "data-path"
    long long sequence = 0;        // 会话侧序号：求值器手里那份结果变过几次（只增不减）
    long long edit_version = 0;    // 编辑版本号
    std::size_t instances = 0;     // 实例条数
    std::size_t vertices = 0;      // 顶点条数
    std::size_t indices = 0;       // 索引条数
    //   一行，**没有空白字符**（读数行按空白分列，它要能原样落进一格）。
    std::string text() const;
};

struct ViewportScene {
    bool ok = false;
    std::string error;                      // 非空 = 建不出来（点名）
    int start_frame = 0;
    int frame = 0;
    float aspect = 1.6f;                    // 视口像素的宽/高（相机矩阵的唯一渲染细节）
    CameraParameters camera;                // 与导出契约同一套语义参数
    std::string camera_source;              // "motion(<路径>)" / "camera(<路径>)" / "vmd-key-defaults"
    bool camera_from_track = false;         // true = 这一帧真的来自相机轨；false = 没有轨道 ⇒ 默认相机
    CameraViewProjection matrices;          // 语义参数 → 矩阵（aspect 取上面那个）
    std::string camera_matrix_sha256;
    std::vector<ViewportInstanceData> instances;
    //   这一批字节的**身份**（ViewportBatchIdentity::text()）—— 不是它的内容摘要。
    //   窗口那边"手里那份 == 刚交过来的这份"、装配那边"要不要重传"读的都是它。
    std::string identity;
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


ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

struct SessionSceneRequest {
    int frame = 0;            // 要求值/要上传的那一帧（会话必须已经停在它上面）
    int width = 1280;         // 视口像素（只影响相机矩阵的 aspect）
    int height = 800;
};

class TimelineSession;
ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session);

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

//   **点名才算**：这一批字节的内容摘要（每个实例的顶点流 + 索引流，按实例序喂进同一个 sha256）。
//   装配不算它、也不记住它 —— 谁要那 64 位谁现算（值与"喂进去的那批字节"逐位对应）。
std::string viewport_scene_digest(const ViewportScene &scene);

//   同一个道理的另两枚（单个实例的两条流）：dump 与 gizmo 证据自己现算。
std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data);
std::string viewport_instance_index_sha256(const ViewportInstanceData &data);

}  // namespace gui
}  // namespace mmdm
