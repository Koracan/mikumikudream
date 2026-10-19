#include "gui/render_core.h"

#include <cstring>

namespace mmdm {
namespace gui {
namespace {

//   顶点流是**三组三格**（position.xyz / normal.xyz / color.rgb）：格数从 cpu_render 那一份声明来
//   （kViewportVertexFloats == 9），这里不另写一个 9。属性偏移按同一份推出来。
constexpr int kComponentsPerAttribute = 3;
constexpr int kPositionOffset = 0;
constexpr int kNormalOffset = kComponentsPerAttribute * static_cast<int>(sizeof(float));
constexpr int kColourOffset = 2 * kComponentsPerAttribute * static_cast<int>(sizeof(float));
static_assert(kComponentsPerAttribute * 3 == cpu_render::kViewportVertexFloats,
              "the interleaved format is three 3-component attributes; change cpu_render/vertex_format.h and this"
              " layout together");

//   着色器那一份字面量**只在这里**。两面 lambert（abs(dot)）保留既有那一份，基色是顶点流里的材质色。
const char *const kVertexShaderHlsl = R"Hlsl(
cbuffer Camera : register(b0)
{
    row_major float4x4 viewproj;
};

struct VSInput
{
    float3 position : TEXCOORD0;
    float3 normal   : TEXCOORD1;
    float3 color    : TEXCOORD2;
};

struct VSOutput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
    float3 color        : TEXCOORD1;
};

VSOutput main(VSInput input)
{
    VSOutput output;
    output.clip_pos = mul(viewproj, float4(input.position, 1.0));
    output.world_normal = input.normal;
    output.color = input.color;
    return output;
}
)Hlsl";

const char *const kFragmentShaderHlsl = R"Hlsl(
struct PSInput
{
    float4 clip_pos     : SV_Position;
    float3 world_normal : TEXCOORD0;
    float3 color        : TEXCOORD1;
};

float4 main(PSInput input) : SV_Target0
{
    float3 normal = normalize(input.world_normal);
    float3 light = normalize(float3(0.35, 0.80, -0.45));
    float lambert = abs(dot(normal, light));
    float3 base = input.color;
    return float4(saturate(base * (0.28 + 0.85 * lambert)), 1.0);
}
)Hlsl";

QShader make_hlsl_shader(QShader::Stage stage, const char *source) {
    QShader shader;
    shader.setStage(stage);
    shader.setShader(QShaderKey(QShader::HlslShader, QShaderVersion(50)),
                     QShaderCode(QByteArray(source), QByteArrayLiteral("main")));
    return shader;
}

//   相机那一格进 cbuffer 的字节：一份 4x4 原样（shader 里是 row_major）。
constexpr int kCameraUniformBytes = 256;

}  // namespace

RenderCore::~RenderCore() { release(); }

void RenderCore::drop_geometry() {
    for (QRhiBuffer *buffer : vertex_buffers_) delete buffer;
    vertex_buffers_.clear();
    for (QRhiBuffer *buffer : index_buffers_) delete buffer;
    index_buffers_.clear();
    index_counts_.clear();
}

void RenderCore::release() {
    drop_geometry();
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete pipeline_;
    pipeline_ = nullptr;
    graphics_ = nullptr;
    target_ = nullptr;
    display_ = RenderCoreDisplay();
    ready_ = false;
}

bool RenderCore::prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display,
                         std::string *failure) {
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no graphics device (rhi() == nullptr)";
        return false;
    }
    if (target == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no render target (there is nothing to render into)";
        return false;
    }
    //   同一份设备 / 目标上再 prepare 一次 = 重建那一份画法：先放掉旧的（几何由 upload 自己管）。
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete pipeline_;
    pipeline_ = nullptr;
    ready_ = false;
    graphics_ = graphics;
    target_ = target;
    display_ = display;

    uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kCameraUniformBytes);
    if (!uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the camera uniform buffer";
        return false;
    }
    shader_resources_ = graphics->newShaderResourceBindings();
    shader_resources_->setBindings({QRhiShaderResourceBinding::uniformBuffer(
        0, QRhiShaderResourceBinding::VertexStage, uniform_buffer_)});
    if (!shader_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings";
        return false;
    }

    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(cpu_render::kViewportVertexStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, kPositionOffset),   // position
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, kNormalOffset),     // normal
        QRhiVertexInputAttribute(0, 2, QRhiVertexInputAttribute::Float3, kColourOffset),     // material colour
    });

    pipeline_ = graphics->newGraphicsPipeline();
    pipeline_->setTopology(QRhiGraphicsPipeline::Triangles);
    pipeline_->setShaderStages(
        {QRhiShaderStage(QRhiShaderStage::Vertex,
                         make_hlsl_shader(QShader::VertexStage, kVertexShaderHlsl)),
         QRhiShaderStage(QRhiShaderStage::Fragment,
                         make_hlsl_shader(QShader::FragmentStage, kFragmentShaderHlsl))});
    pipeline_->setVertexInputLayout(layout);
    pipeline_->setShaderResourceBindings(shader_resources_);
    pipeline_->setRenderPassDescriptor(target_->renderPassDescriptor());
    pipeline_->setDepthTest(true);
    pipeline_->setDepthWrite(true);
    pipeline_->setDepthOp(QRhiGraphicsPipeline::Less);
    pipeline_->setCullMode(QRhiGraphicsPipeline::None);
    pipeline_->setSampleCount(target_->sampleCount());
    if (!pipeline_->create()) {
        *failure = "[FAIL] viewport: cannot create the graphics pipeline (D3DCompile rejected the vertex/fragment HLSL or the input layout)";
        return false;
    }
    ready_ = true;
    return true;
}

bool RenderCore::upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded,
                        std::string *failure) {
    if (!ready_ || graphics_ == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch before its pipeline was built";
        return false;
    }
    if (cb == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch outside a command buffer";
        return false;
    }
    //   这一批取代上一批：几何 buffer 是核心自己的，先放掉旧的。
    drop_geometry();

    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    Upload tally;
    for (const RenderCoreInstance &instance : frame.instances) {
        const std::size_t vertex_bytes = instance.vertex_floats * sizeof(float);
        tally.vertex_bytes += vertex_bytes;
        tally.index_bytes += instance.index_count * sizeof(std::uint32_t);
        tally.instances += 1;
        if (instance.vertices != nullptr && instance.vertex_floats > 0) {
            QRhiBuffer *vertex_buffer = graphics_->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, static_cast<quint32>(vertex_bytes));
            if (!vertex_buffer->create()) {
                *failure = "[FAIL] viewport: cannot create the vertex buffer (" +
                           std::to_string(vertex_bytes) + " bytes, instance " +
                           std::to_string(instance.index) + ")";
                delete vertex_buffer;
                return false;
            }
            if (static_cast<std::size_t>(vertex_buffer->size()) != vertex_bytes) {
                *failure = "[FAIL] viewport: instance " + std::to_string(instance.index) +
                           " has vertex buffer size " + std::to_string(vertex_buffer->size()) +
                           " which does not match the " + std::to_string(vertex_bytes) +
                           " bytes about to be uploaded";
                delete vertex_buffer;
                return false;
            }
            batch->uploadStaticBuffer(vertex_buffer, instance.vertices);
            vertex_buffers_.push_back(vertex_buffer);
        } else {
            vertex_buffers_.push_back(nullptr);
        }
        const std::size_t index_bytes = instance.index_count * sizeof(std::uint32_t);
        if (instance.indices != nullptr && instance.index_count > 0) {
            QRhiBuffer *index_buffer = graphics_->newBuffer(
                QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer, static_cast<quint32>(index_bytes));
            if (!index_buffer->create()) {
                *failure = "[FAIL] viewport: cannot create the index buffer (" +
                           std::to_string(index_bytes) + " bytes, instance " +
                           std::to_string(instance.index) + ")";
                delete index_buffer;
                return false;
            }
            if (static_cast<std::size_t>(index_buffer->size()) != index_bytes) {
                *failure = "[FAIL] viewport: instance " + std::to_string(instance.index) +
                           " has index buffer size " + std::to_string(index_buffer->size()) +
                           " which does not match the " + std::to_string(index_bytes) +
                           " bytes about to be uploaded";
                delete index_buffer;
                return false;
            }
            batch->uploadStaticBuffer(index_buffer, instance.indices);
            index_buffers_.push_back(index_buffer);
        } else {
            index_buffers_.push_back(nullptr);
        }
        index_counts_.push_back(static_cast<std::uint32_t>(instance.index_count));
    }
    cb->resourceUpdate(batch);
    if (uploaded != nullptr) *uploaded = tally;
    return true;
}

void RenderCore::draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame) {
    if (!ready_ || cb == nullptr || pipeline_ == nullptr) return;

    float uniform[16];
    std::memcpy(uniform, frame.view_projection.m, sizeof(uniform));

    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    batch->updateDynamicBuffer(uniform_buffer_, 0, sizeof(uniform), uniform);
    cb->resourceUpdate(batch);

    cb->beginPass(target_, display_.clear_colour, {1.0f, 0});
    cb->setViewport(QRhiViewport(0.0f, 0.0f, static_cast<float>(frame.pixels.width()),
                                 static_cast<float>(frame.pixels.height())));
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
}

}  // namespace gui
}  // namespace mmdm
