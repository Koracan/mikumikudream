// 票 14：视口的**渲染路径** —— QRhiWidget + D3D11 后端断言。
//
// 三条纪律：
//
// ① **几何是数据路径给的那一份**：本类不碰求值/蒙皮，只把 ViewportScene::instances[i].vertices /
//    ::indices 这**两个 vector 本身**交给 QRhiBuffer::setData（没有第二份拷贝），
//    并在上传之后调**同一个** viewport_scene_fingerprint() 再算一次指纹 ——
//    它与 --viewport-dump 印出来的必须逐字相同（这就是"两条路打的是同一份数据"的字据）。
//
// ② **后端断言**：initialize() 里跑 viewport_rhi.h 的判定①（环境变量）与判定②（实际后端 + 设备）。
//    任何一个不通过：**不建任何资源、不画一个像素**、把点名文本放进 report().failure，
//    由调用方变成非零退出码（票面：不是 D3D11 就报错退出；不许静默退回软件光栅）。
//    enforce=false 的无头模式（--smoke-test / --screenshot / --python）不改变退出码，但失败**照样记**
//    （谁都可以读 report()），绝不假装画过了。
//
// ③ **着色器是运行时 HLSL**：钉死的 Qt 只装了 qtbase（没有 qsb / Qt6ShaderTools 这个模块），
//    所以拿不到 .qsb。这不是障碍：D3D11 后端本来就是**运行时**用 D3DCompile 编 HLSL
//    （qtbase:src/gui/rhi/qrhid3d11.cpp  compileHlslShaderSource()：key = {HlslShader, 50, variant}
//    → D3DCompile(..., "vs_5_0"/"ps_5_0")）。我们把 HLSL 直接塞进 QShader（公开 API：
//    QShader::setStage/setShader(QShaderKey, QShaderCode)）。两条上游约定必须照做：
//      * 顶点输入的**语义名固定是 TEXCOORD<location>**（qrhid3d11.cpp:4878-4891 的 input layout），
//        所以 HLSL 里申明 float3 position : TEXCOORD0; float3 normal : TEXCOORD1;；
//      * 资源绑定没有 native map 时按 1:1 映射（同文件 mapBinding()：没 map 就是 binding → bN），
//        所以 SRB 的 binding 0 就是 HLSL 的 register(b0)。
//    矩阵：本仓的 Mat4 是**行主序内存布局 + 列向量约定**（eval/math.h：平移在**最后一列**，
//    mat4_transform_point 就是 M*v），所以 cbuffer 里声明 row_major float4x4 viewproj
//    （row_major 让 HLSL 的内存布局与我们的行主序一致 —— 默认的 column_major 会把矩阵转置着读），
//    用 mul(viewproj, float4(p,1))（HLSL 的 mul(矩阵, 向量) 把向量当**列**向量），
//    上传的是 P*V（列向量约定下 p_clip = P*(V*p)；视口是**唯一**一处 P*V）。
//
//    ★ 上面三条（运行期 D3DCompile / 语义名 TEXCOORD<location> / 无 native map 时 bN 映射）是
//    **换 Qt 大版本时的核对清单**，不是背景说明：出处 = qrhid3d11.cpp 的 compileHlslShaderSource()、
//    建 input layout 的那段（6.11.2 的 4878-4891）、mapBinding()。同一张清单也抄在 viewport.cpp 的
//    着色器注释里（改着色器的人第一眼就能看到）。
//    顶点已经是**场景世界**坐标（蒙皮矩阵含实例变换，见 eval/skeleton_evaluator.h），
//    因此每次 draw 只需要一个 view*projection，不需要 per-instance 矩阵 —— 两个实例各自摆位
//    体现在**它们自己的顶点值**里（--viewport-dump 里能直接看出来）。
#pragma once

#include "gui/viewport_rhi.h"
#include "gui/viewport_scene.h"

#include <QRhiWidget>
#include <rhi/qrhi.h>

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class Viewport : public QRhiWidget {
public:
    explicit Viewport(QWidget *parent = nullptr);
    ~Viewport() override;

    // 要画的东西 = 数据路径装配好的那份（**上传的就是它**）。请在 show() 之前给。
    void set_scene(ViewportScene scene);
    const ViewportScene &scene() const { return scene_; }

    // 后端策略。enforce=true 时失败要由调用方变成**非零退出码**（真窗口那条路）。
    void set_rhi_policy(const RhiRequest &request, bool enforce);
    bool enforced() const { return enforce_; }
    const RhiRequest &rhi_request() const { return request_; }

    struct Report {
        bool attempted = false;         // initialize() 被调用过（= 真的走到了 RHI）
        bool ok = false;                // 后端断言 + 资源创建都成了
        bool enforced = false;          // 这一次是否 arm（失败要不要影响退出码）
        std::string line;               // 成功的一行（backend=/adapter=/env.*/fingerprint=…）
        std::string failure;            // 失败的逐条点名（可能多行）；空 = 没失败
        std::string fingerprint;        // 上传之后按**同一批 vector** 重算的指纹
        int frames = 0;                 // render() 真的跑了几帧
    };
    const Report &report() const { return report_; }
    bool resources_ready() const { return resources_ready_; }

protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void render(QRhiCommandBuffer *cb) override;
    void releaseResources() override;

private:
    void reset_resources();
    bool build_resources(QRhiCommandBuffer *cb, std::string *failure);

    ViewportScene scene_;
    RhiRequest request_;
    bool enforce_ = false;
    Report report_;
    bool resources_ready_ = false;
    std::vector<QRhiBuffer *> vertex_buffers_;
    std::vector<QRhiBuffer *> index_buffers_;
    std::vector<std::uint32_t> index_counts_;
    QRhiBuffer *uniform_buffer_ = nullptr;
    QRhiShaderResourceBindings *shader_resources_ = nullptr;
    QRhiGraphicsPipeline *pipeline_ = nullptr;
};

}  // namespace gui
}  // namespace mmdm

