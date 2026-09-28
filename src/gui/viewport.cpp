// 票 14：视口渲染路径的实现（设计理由与上游证据见 viewport.h）。
#include "gui/viewport.h"

#include <QtGui/QColor>

#include <cstring>

namespace mmdm {
namespace gui {
namespace {

// 运行时 HLSL。为什么是 HLSL 而不是 .qsb、以及三条前提的完整证据链见 viewport.h 的 ③。
//
// ★ 下面这张清单是**换 Qt 大版本时的核对清单**（tech lead 裁决 ③：出处写进代码，不只是票面）。
//   全部在 qtbase:src/gui/rhi/qrhid3d11.cpp：
//   1) 着色器是**运行期**编的：compileHlslShaderSource() 找 key = {HlslShader, 50, variant} 并调
//      D3DCompile(..., "vs_5_0"/"ps_5_0") ⇒ 手写 HLSL 可以，不需要 .qsb / qsb 工具链；
//   2) 顶点输入的**语义名写死是 TEXCOORD<location>**（同文件建 input layout 的那段，6.11.2 是 4878-4891），
//      与我们的 QRhiVertexInputAttribute（location 0/1）一一对应；
//   3) 资源绑定没有 native map 时按 1:1 映射（同文件 mapBinding()：没 map 就是 binding → bN）
//      ⇒ SRB 的 binding 0 就是这里的 register(b0)。
//   矩阵：本仓 Mat4 是行主序内存布局 + 列向量约定 ⇒ row_major + mul(viewproj, float4(p,1))，
//   上传 P*V（视口是**唯一**一处 P*V；写成 V*P 的症状是"画面只有背景色"，见 docs/build/qt-gui.md §13.7）。
const char *const kVertexShaderHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
};

struct VSInput
{
    float3 position : TEXCOORD0;
    float3 normal   : TEXCOORD1;
};

struct VSOutput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
};

VSOutput main(VSInput input)
{
    VSOutput output;
    output.clip_pos = mul(viewproj, float4(input.position, 1.0));
    output.world_normal = input.normal;
    return output;
}
)Hlsl";

const char *const kFragmentShaderHlsl = R"Hlsl(
struct PSInput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
};

float4 main(PSInput input) : SV_Target0
{
    float3 normal = normalize(input.world_normal);
    float3 light = normalize(float3(0.35, 0.80, -0.45));
    float lambert = abs(dot(normal, light));
    float3 base = float3(0.62, 0.66, 0.72);
    return float4(saturate(base * (0.28 + 0.85 * lambert)), 1.0);
}
)Hlsl";

// 手搓 QShader：stage 决定 D3DCompile 的目标 profile（vs_5_0/ps_5_0），
// key 的 50 = shader model 5.0（Qt 找的就是这两个键）。
QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

}  // namespace

Viewport::Viewport(QWidget *parent) : QRhiWidget(parent) {
    // 票面：默认 D3D11（QRhiWidget 在 Windows 上的默认也是它，这里显式写出来 —— 默认值不是契约）。
    setApi(QRhiWidget::Api::Direct3D11);
    request_.name = kDefaultRhiName;
    request_.api = QRhiWidget::Api::Direct3D11;
}

Viewport::~Viewport() {
    // QRhiWidget 的析构会先调用 releaseResources()（在我们的 RHI 还有效的时候），
    // 所以这里不需要再做别的；资源清理由 reset_resources() 负责。
}

void Viewport::set_scene(ViewportScene scene) { scene_ = std::move(scene); }

void Viewport::set_rhi_policy(const RhiRequest &request, bool enforce) {
    request_ = request;
    enforce_ = enforce;
    report_.enforced = enforce;
    // 请求的后端必须**在顶层窗口建自己的 RHI 之前**告诉 Qt（QRhiWidget 把它声明在控件树里，
    // 顶层窗口第一次 show/flush 时按它建 QBackingStoreRhiSupport）。所以本函数要在 show() 前调。
    setApi(request.api);
}

void Viewport::reset_resources() {
    resources_ready_ = false;
    for (QRhiBuffer *buffer : vertex_buffers_) delete buffer;
    vertex_buffers_.clear();
    for (QRhiBuffer *buffer : index_buffers_) delete buffer;
    index_buffers_.clear();
    index_counts_.clear();
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete pipeline_;
    pipeline_ = nullptr;
}

void Viewport::releaseResources() {
    reset_resources();
    report_.ok = false;
    report_.line.clear();
    report_.fingerprint.clear();
    report_.frames = 0;
}

bool Viewport::build_resources(QRhiCommandBuffer *cb, std::string *failure) {
    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: 建资源时 rhi() 又变成 nullptr 了（RHI 生命周期比控件短？）";
        return false;
    }

    // ---- 上传缓冲区：**直接引用数据路径那两个 vector**（setData 读的就是它们，没有副本）----
    QRhiResourceUpdateBatch *batch = graphics->nextResourceUpdateBatch();
    for (const ViewportInstanceData &data : scene_.instances) {
        if (!data.vertices.empty()) {
            QRhiBuffer *vertex_buffer = graphics->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer,
                static_cast<quint32>(data.vertices.size() * sizeof(float)));
            if (!vertex_buffer->create()) {
                *failure = "[FAIL] viewport: 顶点缓冲建不出来（" +
                           std::to_string(data.vertices.size() * sizeof(float)) + " 字节，实例 " +
                           std::to_string(data.index) + "）";
                delete vertex_buffer;
                return false;
            }
            // ★ 上传的就是 ViewportInstanceData::vertices 本身（同一个 vector 的数据指针）。
            batch->uploadStaticBuffer(vertex_buffer, data.vertices.data());
            vertex_buffers_.push_back(vertex_buffer);
        } else {
            vertex_buffers_.push_back(nullptr);
        }
        if (!data.indices.empty()) {
            QRhiBuffer *index_buffer = graphics->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer,
                static_cast<quint32>(data.indices.size() * sizeof(std::uint32_t)));
            if (!index_buffer->create()) {
                *failure = "[FAIL] viewport: 索引缓冲建不出来（" +
                           std::to_string(data.indices.size() * sizeof(std::uint32_t)) + " 字节，实例 " +
                           std::to_string(data.index) + "）";
                delete index_buffer;
                return false;
            }
            batch->uploadStaticBuffer(index_buffer, data.indices.data());
            index_buffers_.push_back(index_buffer);
        } else {
            index_buffers_.push_back(nullptr);
        }
        index_counts_.push_back(static_cast<std::uint32_t>(data.indices.size()));
    }

    // ---- 相机 uniform：view * projection（行向量约定，见 viewport.h 的 ③）----
    // 大小必须是 256 的倍数（QRhi 对 UniformBuffer 的约束），内容只有 64 字节。
    uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, 256);
    if (!uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: 相机 uniform 缓冲建不出来";
        return false;
    }
    shader_resources_ = graphics->newShaderResourceBindings();
    shader_resources_->setBindings({QRhiShaderResourceBinding::uniformBuffer(
        0, QRhiShaderResourceBinding::VertexStage, uniform_buffer_)});
    if (!shader_resources_->create()) {
        *failure = "[FAIL] viewport: shader resource bindings 建不出来";
        return false;
    }

    // ---- 顶点输入布局：与 kViewportVertexFormat（viewport_scene.h）逐字段对应 ----
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(kViewportVertexStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, 0),                 // position
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, 3 * sizeof(float)),  // normal
    });

    if (renderTarget() == nullptr) {
        *failure = "[FAIL] viewport: renderTarget() 是 nullptr（QRhiWidget 的自动 render target 没建起来）";
        return false;
    }
    pipeline_ = graphics->newGraphicsPipeline();
    pipeline_->setTopology(QRhiGraphicsPipeline::Triangles);
    pipeline_->setShaderStages(
        {QRhiShaderStage(QRhiShaderStage::Vertex,
                         make_hlsl_shader(QShader::VertexStage, kVertexShaderHlsl)),
         QRhiShaderStage(QRhiShaderStage::Fragment,
                         make_hlsl_shader(QShader::FragmentStage, kFragmentShaderHlsl))});
    pipeline_->setVertexInputLayout(layout);
    pipeline_->setShaderResourceBindings(shader_resources_);
    pipeline_->setRenderPassDescriptor(renderTarget()->renderPassDescriptor());
    pipeline_->setDepthTest(true);
    pipeline_->setDepthWrite(true);
    pipeline_->setDepthOp(QRhiGraphicsPipeline::Less);
    // 不剔除面：PMX 的绕向 + 我们的简单着色器不值得赌一个静默的黑模型（那正是"看起来不对"最难查的样子）。
    pipeline_->setCullMode(QRhiGraphicsPipeline::None);
    pipeline_->setSampleCount(renderTarget()->sampleCount());
    if (!pipeline_->create()) {
        *failure = "[FAIL] viewport: 图形管线建不出来（顶点/片元 HLSL 或输入布局被 D3DCompile 拒了）";
        return false;
    }

    cb->resourceUpdate(batch);
    resources_ready_ = true;
    return true;
}

void Viewport::initialize(QRhiCommandBuffer *cb) {
    report_.attempted = true;
    report_.enforced = enforce_;
    report_.failure.clear();
    report_.line.clear();
    report_.ok = false;
    report_.fingerprint.clear();
    reset_resources();

    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        // 这是**决定性**的一条：offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ 顶层窗口根本没有 RHI
        // （Qt 的 QBackingStoreRhiSupport::create() 直接 return false），QRhiWidget 也就没有 rhi()。
        // 无头模式（--smoke-test 等）在这里不改变退出码，但**照样**记下来（谁都可以读 report()）。
        report_.failure =
            "[FAIL] viewport: rhi() == nullptr —— 一个 RHI 都没建起来（请求后端 '" + request_.name +
            "'，来源 " + request_.source +
            "）。可能的来源：平台插件没有 RhiBasedRendering 能力（offscreen 就是这种，"
            "所以票 14 的真渲染只能在真窗口下验）、顶层窗口已经用了别的合成后端、或设备创建失败。\n"
            "       " + rhi_environment_report();
        return;
    }

    // 判定①（环境变量的强制）与判定②（实际后端 + 设备）—— 与 --rhi-probe 共用同一份实现。
    std::string failure;
    const std::string env_error = rhi_environment_error(request_.api);
    const std::string device_error = validate_rhi(graphics, request_.api);
    if (!env_error.empty()) failure += env_error + "\n";
    if (!device_error.empty()) failure += device_error + "\n";
    if (!failure.empty()) {
        failure += "       " + rhi_environment_report();
        report_.failure = failure;
        return;   // **不建资源、不画一个像素**：不许在别的后端/软件光栅上假装成功
    }

    if (!build_resources(cb, &failure)) {
        report_.failure = failure + "\n       " + rhi_environment_report();
        return;
    }

    report_.ok = true;
    std::string line = "[OK] gui viewport: requested=" + request_.name + " " +
                       rhi_description(graphics) + " " + rhi_environment_report();
    line += " instances=" + std::to_string(scene_.instances.size());
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const ViewportInstanceData &data : scene_.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    line += " vertices=" + std::to_string(vertices) + " triangles=" + std::to_string(triangles);
    line += " scene_fingerprint=" + scene_.fingerprint;
    report_.line = line;
}

void Viewport::render(QRhiCommandBuffer *cb) {
    // 后端断言没过时**什么都不画**（否则就是"在别的后端上假装成功"）。
    if (!report_.ok || !resources_ready_) return;

    QRhi *graphics = rhi();
    if (graphics == nullptr || renderTarget() == nullptr || pipeline_ == nullptr) return;

    // ★ 列向量约定（eval/math.h：平移在**最后列**，mat4_transform_point 就是 M*v）⇒ p_clip = (P*V)*p。
    const Mat4 view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    float uniform[16];
    std::memcpy(uniform, view_projection.m, sizeof(uniform));

    QRhiResourceUpdateBatch *batch = graphics->nextResourceUpdateBatch();
    batch->updateDynamicBuffer(uniform_buffer_, 0, sizeof(uniform), uniform);
    cb->resourceUpdate(batch);

    const QSize pixel_size = renderTarget()->pixelSize();
    cb->beginPass(renderTarget(), QColor::fromRgbF(0.09f, 0.10f, 0.12f, 1.0f), {1.0f, 0});
    cb->setViewport(QRhiViewport(0.0f, 0.0f, static_cast<float>(pixel_size.width()),
                                 static_cast<float>(pixel_size.height())));
    cb->setGraphicsPipeline(pipeline_);
    cb->setShaderResources(shader_resources_);
    for (std::size_t i = 0; i < vertex_buffers_.size(); i++) {
        if (vertex_buffers_[i] == nullptr || index_buffers_[i] == nullptr || index_counts_[i] == 0) {
            continue;
        }
        const QRhiCommandBuffer::VertexInput input(vertex_buffers_[i], 0);
        cb->setVertexInput(0, 1, &input, index_buffers_[i], 0, QRhiCommandBuffer::IndexUInt32);
        cb->drawIndexed(index_counts_[i]);
    }
    cb->endPass();

    report_.frames += 1;
    // ★ 上传**之后**按同一批 vector 再算一次指纹：它与 --viewport-dump 印出来的必须逐字相同。
    report_.fingerprint = viewport_scene_fingerprint(scene_);
}

}  // namespace gui
}  // namespace mmdm
