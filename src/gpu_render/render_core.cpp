#include "gpu_render/render_core.h"

#include "cpu_render/part_colours.h"
#include "gpu_render/clip_space.h"
#include "gpu_render/shader_source.h"
#include "gpu_render/viewport_rhi.h"
#include "core/text_builder.h"

#include <QtCore/QElapsedTimer>

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace mmdm {
namespace gui {
namespace {

//   静置顶点流是三组（position.xyz / normal.xyz / uv.xy），蒙皮属性那一条是另外五组（骨下标、权重、
//   种类与形态那一段的四个数、SDEF 的三组）。两族各自一条顶点缓冲，这个布局读的是两边的每一格：
//   cpu_render/vertex_format.h 改了格数，这里与着色器要一起改。
constexpr int kPositionComponents = 3;
constexpr int kNormalComponents = 3;
constexpr int kUvComponents = 2;
constexpr int kPositionOffset = 0;
constexpr int kNormalOffset = kPositionComponents * static_cast<int>(sizeof(float));
constexpr int kUvOffset = (kPositionComponents + kNormalComponents) * static_cast<int>(sizeof(float));
static_assert(kPositionComponents + kNormalComponents + kUvComponents == cpu_render::kViewportVertexFloats,
              "the interleaved stream is position, normal and uv and this layout reads all three of them;"
              " change cpu_render/vertex_format.h and this layout together");
constexpr int kSkinBonesOffset = cpu_render::kSkinAttributeBonesCell * static_cast<int>(sizeof(float));
constexpr int kSkinWeightsOffset = cpu_render::kSkinAttributeWeightsCell * static_cast<int>(sizeof(float));
constexpr int kSkinShapeOffset = cpu_render::kSkinAttributeKindCell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefCenterOffset = cpu_render::kSkinAttributeSdefCenterCell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefOffset0Offset = cpu_render::kSkinAttributeSdefOffset0Cell * static_cast<int>(sizeof(float));
constexpr int kSkinSdefOffset1Offset = cpu_render::kSkinAttributeSdefOffset1Cell * static_cast<int>(sizeof(float));
static_assert(cpu_render::kSkinAttributeWeightCountCell == cpu_render::kSkinAttributeKindCell + 1 &&
                  cpu_render::kSkinAttributeMorphStartCell == cpu_render::kSkinAttributeKindCell + 2 &&
                  cpu_render::kSkinAttributeMorphCountCell == cpu_render::kSkinAttributeKindCell + 3,
              "the shader reads the kind, the weight count and the two shape cells as one float4; the four cells"
              " have to be next to each other for that to be one attribute");

//   每段材质的 uniform，与 shaders/model.frag 的 Material 块同一份布局：漫反射四格（rgb 是材质色、a 是
//   不透明度）+ 阈值与标记两格 + 标记色三格 + 环境色三格（第四格是环境色的份额）+ 高光三格与其幂一格 +
//   toon 取样轴两格 + 球面四格（模式与 y 符号）+ 按部位染色四格，128 字节正好放满；一条 256 字节的边界里
//   放两段（常量缓冲视图的偏移要对齐到这个数）。再加第五个字段就得连这个边界与那个 Material 块一起动。
//   漫反射、环境色与高光那三格是形态改得了的，由每拍那一份材质颜色写进来；其余几格随资产几何常驻。
constexpr quint32 kMaterialUniformBytes = 128;
constexpr quint32 kMaterialUniformStride = 256;
static_assert(kMaterialUniformStride % kMaterialUniformBytes == 0,
              "the uniform buffer of the material segments is cut into whole strides");

//   相机那一格两个阶段都要：顶点着色器要 viewproj，片元着色器要 eye（高光的那一支"表面指向相机"）。
QRhiShaderResourceBinding::StageFlags camera_stages() {
    return QRhiShaderResourceBinding::VertexStage | QRhiShaderResourceBinding::FragmentStage;
}

//   一拍的更新批只有一个出口：无论函数从哪一行返回，批都在那一行之前交回设备 —— 没交回去的那一份一直算
//   "在用"，池里 64 份都用完之后 nextResourceUpdateBatch() 就交白卷，接着就是解一份空指针。拒绝也要交：
//   拒绝的是画面，不是已经排进批里的那些更新。
class HandOver {
  public:
    HandOver(QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *batch) : cb_(cb), batch_(batch) {}
    ~HandOver() { now(); }
    HandOver(const HandOver &) = delete;
    HandOver &operator=(const HandOver &) = delete;

    void now() {
        if (batch_ == nullptr)
            return;
        cb_->resourceUpdate(batch_);
        batch_ = nullptr;
    }

  private:
    QRhiCommandBuffer *cb_ = nullptr;
    QRhiResourceUpdateBatch *batch_ = nullptr;
};

//   一段的价钱：构造到析构之间那一条，结束时加进调用方要的那一格。没人要时一个钟也不读，于是量不算在
//   自己头上。
class CostClock {
  public:
    CostClock(double RenderCoreCost::*cell, RenderCoreCost *cost) : cell_(cell), cost_(cost) {
        if (cost_ != nullptr)
            watch_.start();
    }
    ~CostClock() {
        if (cost_ != nullptr)
            cost_->*cell_ += static_cast<double>(watch_.nsecsElapsed()) / 1000.0;
    }
    CostClock(const CostClock &) = delete;
    CostClock &operator=(const CostClock &) = delete;

  private:
    double RenderCoreCost::*cell_ = nullptr;
    RenderCoreCost *cost_ = nullptr;
    QElapsedTimer watch_;
};

//   哪一边算正面是量出来的，不是从左手法与屏幕 y 的翻转推出来的：先把四格的剔除都改成不剔除，画一张 miku 的
//   第 0 帧，再分别用 CW 与 CCW 剔除各画一张（702x643，逐像素每通道差 2 以内不算不同）。两个后端各量一遍：
//   Direct3D 11 上 CW 那张与不剔除那张差 23 个像素（0.005%），CCW 那张差 52330 个（11.6%，留下的是远侧表面，
//   也就是模型内壁）；Vulkan 上同样是 23 与 52330。两臂的结论一样：CW 是正面。这一处翻过来，两个视角的取舍
//   整体对调。
constexpr QRhiGraphicsPipeline::FrontFace kFrontFace = QRhiGraphicsPipeline::CW;

//   模型的两个 stage：每段一份烘好的包，SPIR-V 与 Direct3D 11 两个变体同在，与线那一对走同一条装载路径。
constexpr const char *kModelVertexResource = ":/shaders/model.vert.qsb";
constexpr const char *kModelFragmentResource = ":/shaders/model.frag.qsb";

constexpr int kCameraUniformBytes = 256;

// 手柄那一层的顶点数上限：三个轴向手柄各一段线加一个端点方块、加上一个视图环，一百多个顶点就够。
constexpr std::size_t kMaxScreenWireVertices = 8192;

std::vector<float> wire_stream(const std::vector<RenderCoreWire> &wires) {
    std::vector<float> vertices;
    vertices.reserve(wires.size() * 2 * kWireFloats);
    for (const RenderCoreWire &wire : wires)
        push_wire(wire.from, wire.to, wire.colour, &vertices);
    return vertices;
}

std::size_t segment_count_of(const RenderCoreInstance &instance) {
    return instance.materials == nullptr ? 0 : instance.material_count;
}

} // namespace

QRhiGraphicsPipeline *RenderCore::model_pipeline(bool culling_disabled, bool translucent) const {
    return model_pipelines_.cells[culling_disabled ? 1 : 0][translucent ? 1 : 0];
}

RenderCore::~RenderCore() { release(); }

void RenderCore::drop_geometry() {
    delete world_wire_buffer_;
    world_wire_buffer_ = nullptr;
    world_wire_vertices_ = 0;
    for (QRhiShaderResourceBindings *resources : material_resources_)
        delete resources;
    material_resources_.clear();
    delete material_buffer_;
    material_buffer_ = nullptr;
    material_static_cells_.clear();
    for (InstanceBuffers &resident : skinned_) {
        delete resident.vertices;
        delete resident.attributes;
        delete resident.morph_hits_texture;
        delete resident.bone_stream_texture;
        delete resident.morph_weights;
    }
    skinned_.clear();
    for (QRhiBuffer *buffer : index_buffers_)
        delete buffer;
    index_buffers_.clear();
    index_counts_.clear();
    //   身份跟着缓冲一起放下：缓冲没了，"同一份"这件事也就无从说起了。
    asset_geometry_ids_.clear();
    world_line_identity_ = 0;
}

void RenderCore::drop_device_layer() {
    delete uniform_buffer_;
    uniform_buffer_ = nullptr;
    delete shader_resources_;
    shader_resources_ = nullptr;
    delete placeholder_material_buffer_;
    placeholder_material_buffer_ = nullptr;
    delete placeholder_material_resources_;
    placeholder_material_resources_ = nullptr;
    delete placeholder_bone_texture_;
    placeholder_bone_texture_ = nullptr;
    delete placeholder_morph_weight_buffer_;
    placeholder_morph_weight_buffer_ = nullptr;
    delete placeholder_morph_hit_texture_;
    placeholder_morph_hit_texture_ = nullptr;
    for (auto &row : model_pipelines_.cells) {
        for (QRhiGraphicsPipeline *&pipeline : row)
            delete pipeline;
        for (QRhiGraphicsPipeline *&pipeline : row)
            pipeline = nullptr;
    }
    delete pixel_uniform_buffer_;
    pixel_uniform_buffer_ = nullptr;
    delete pixel_shader_resources_;
    pixel_shader_resources_ = nullptr;
    delete world_wire_pipeline_;
    world_wire_pipeline_ = nullptr;
    delete screen_wire_pipeline_;
    screen_wire_pipeline_ = nullptr;
    delete screen_wire_buffer_;
    screen_wire_buffer_ = nullptr;
    bone_overlay_.release();
    //   贴图与采样器是这台设备的资源：核心放下它们之前，逐段的着色资源（引用它们的那一批）已经在上一步删掉了。
    textures_.release();
}

void RenderCore::release() {
    drop_geometry();
    drop_device_layer();
    graphics_ = nullptr;
    target_ = nullptr;
    display_ = RenderCoreDisplay();
    ready_ = false;
}

bool RenderCore::prepare(QRhi *graphics, QRhiRenderTarget *target, const RenderCoreDisplay &display,
                         std::string *failure, RenderCoreCost *cost) {
    //   设备那一层（着色器、管线、贴图表）只在换设备或换目标时重建：一拍的交接那一段里真的动它的时候，
    //   它算交接的价钱。
    const CostClock hand_over(&RenderCoreCost::hand_over_us, cost);
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no graphics device (rhi() == nullptr)";
        return false;
    }
    if (target == nullptr) {
        *failure = "[FAIL] viewport: the render core was given no render target (there is nothing to render into)";
        return false;
    }
    drop_device_layer();
    //   逐段材质的着色资源与它们那一份缓冲跟的是管线那一套布局：新管线建的是另一份布局，旧的这一族
    //   不能再拿去画（几何缓冲不在这里，它们按身份留到下一张图）。
    for (QRhiShaderResourceBindings *resources : material_resources_)
        delete resources;
    material_resources_.clear();
    delete material_buffer_;
    material_buffer_ = nullptr;
    ready_ = false;
    graphics_ = graphics;
    target_ = target;
    display_ = display;
    //   这块设备的 NDC 方向问它自己：后端名不是这个事实。
    y_up_in_ndc_ = graphics->isYUpInNDC();

    //   贴图表先建：下面两种着色资源都要绑一格"漫反射贴图"，建管线时还需要其中一张标记在那儿。
    if (!textures_.prepare(graphics, failure))
        return false;

    uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kCameraUniformBytes);
    if (!uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the camera uniform buffer";
        return false;
    }
    shader_resources_ = graphics->newShaderResourceBindings();
    shader_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, uniform_buffer_)});
    if (!shader_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings";
        return false;
    }

    //   建管线时还不知道这一帧有几段材质，但着色资源的布局必须是一份"相机 + 一段材质 + 一条骨矩阵流 +
    //   一条形态权重 + 一条形态偏移表"的样子：这一份占位只给布局看，从不拿来画（内容从未上传），
    //   绘制时用的是每段自己那一份。
    placeholder_material_buffer_ =
        graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kMaterialUniformStride);
    if (!placeholder_material_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder material uniform buffer";
        return false;
    }
    placeholder_bone_texture_ = graphics->newTexture(QRhiTexture::RGBA32F, QSize(1, 1));
    if (placeholder_bone_texture_ == nullptr || !placeholder_bone_texture_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder bone matrix texture";
        return false;
    }
    placeholder_morph_weight_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                                           static_cast<quint32>(kSkinMorphRows * sizeof(float) * 4));
    if (placeholder_morph_weight_buffer_ == nullptr || !placeholder_morph_weight_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder morph weight buffer";
        return false;
    }
    placeholder_morph_hit_texture_ = graphics->newTexture(QRhiTexture::RGBA32F, QSize(1, 1));
    if (placeholder_morph_hit_texture_ == nullptr || !placeholder_morph_hit_texture_->create()) {
        *failure = "[FAIL] viewport: cannot create the placeholder morph offset texture";
        return false;
    }
    //   相机那一格两个阶段都要：顶点着色器要 viewproj，片元着色器要 eye。
    placeholder_material_resources_ = graphics->newShaderResourceBindings();
    placeholder_material_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, camera_stages(), uniform_buffer_),
         QRhiShaderResourceBinding::uniformBuffer(1, QRhiShaderResourceBinding::FragmentStage,
                                                  placeholder_material_buffer_, 0, kMaterialUniformStride),
         QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage, textures_.white(),
                                                   textures_.sampler()),
         QRhiShaderResourceBinding::sampledTexture(3, QRhiShaderResourceBinding::FragmentStage,
                                                   textures_.generated_ramp(), textures_.ramp_sampler()),
         //   没有球面图的材质绑的是 1x1 白：布局里这一格必须在，模式为 0 时着色器不采它。
         QRhiShaderResourceBinding::sampledTexture(4, QRhiShaderResourceBinding::FragmentStage, textures_.white(),
                                                   textures_.sampler()),
         //   顶点阶段那三格：这一拍的骨矩阵流（一张 RGBA32F 贴图，只经 texelFetch 读）、这一拍的形态权重、
         //   常驻的形态偏移表。
         QRhiShaderResourceBinding::sampledTexture(5, QRhiShaderResourceBinding::VertexStage, placeholder_bone_texture_,
                                                   textures_.float_table_sampler()),
         QRhiShaderResourceBinding::uniformBuffer(6, QRhiShaderResourceBinding::VertexStage,
                                                  placeholder_morph_weight_buffer_),
         QRhiShaderResourceBinding::sampledTexture(7, QRhiShaderResourceBinding::VertexStage,
                                                   placeholder_morph_hit_texture_, textures_.float_table_sampler())});
    if (!placeholder_material_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the material uniform";
        return false;
    }

    std::string model_shader_failure;
    const QShader model_vertex = load_shader(kModelVertexResource, QShader::VertexStage, model_shader_failure);
    if (!model_vertex.isValid()) {
        *failure = model_shader_failure;
        return false;
    }
    const QShader model_fragment = load_shader(kModelFragmentResource, QShader::FragmentStage, model_shader_failure);
    if (!model_fragment.isValid()) {
        *failure = model_shader_failure;
        return false;
    }

    //   两条顶点缓冲：静置顶点流（位置 / 法线 / uv）与每顶点的那条蒙皮属性（骨下标、权重、种类与形态那一段、
    //   SDEF 三组）。蒙皮的算式在顶点着色器里，于是这一批每拍要换的只有骨矩阵与形态权重两条 uniform。
    QRhiVertexInputLayout layout;
    layout.setBindings({QRhiVertexInputBinding(cpu_render::kViewportVertexStride),
                        QRhiVertexInputBinding(cpu_render::kSkinAttributeStride)});
    layout.setAttributes({
        QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute::Float3, kPositionOffset),
        QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute::Float3, kNormalOffset),
        QRhiVertexInputAttribute(0, 2, QRhiVertexInputAttribute::Float2, kUvOffset),
        QRhiVertexInputAttribute(1, 3, QRhiVertexInputAttribute::Float4, kSkinBonesOffset),
        QRhiVertexInputAttribute(1, 4, QRhiVertexInputAttribute::Float4, kSkinWeightsOffset),
        QRhiVertexInputAttribute(1, 5, QRhiVertexInputAttribute::Float4, kSkinShapeOffset),
        QRhiVertexInputAttribute(1, 6, QRhiVertexInputAttribute::Float3, kSkinSdefCenterOffset),
        QRhiVertexInputAttribute(1, 7, QRhiVertexInputAttribute::Float3, kSkinSdefOffset0Offset),
        QRhiVertexInputAttribute(1, 8, QRhiVertexInputAttribute::Float3, kSkinSdefOffset1Offset),
    });

    //   四格：(剔除 / 不剔除) × (写深度 / 不写深度)。四格共用同一份 srb 布局与同一份着色器，只差剔除与
    //   "深度写开不开"。四格都混合，权重是着色器交出的 alpha（贴图 alpha × 材质不透明度）：alpha 为 1 的那一片
    //   混合与不混合逐位相同，而作者描在 0 与 1 之间的软边只有混合画得出它那份浓度——不混合就只有满强度
    //   一种写法。alpha 那一格按覆盖度累加（One / OneMinusSrcAlpha）：拿权重乘它自己会把它压到 1 以下，
    //   窗口合成那一步就透出背景，成了这一块的一个洞。
    const auto make_model_pipeline = [&](QRhiGraphicsPipeline::CullMode cull, bool translucent) {
        QRhiGraphicsPipeline *pipeline = graphics->newGraphicsPipeline();
        pipeline->setTopology(QRhiGraphicsPipeline::Triangles);
        pipeline->setShaderStages({QRhiShaderStage(QRhiShaderStage::Vertex, model_vertex),
                                   QRhiShaderStage(QRhiShaderStage::Fragment, model_fragment)});
        pipeline->setVertexInputLayout(layout);
        pipeline->setShaderResourceBindings(placeholder_material_resources_);
        pipeline->setRenderPassDescriptor(target_->renderPassDescriptor());
        pipeline->setDepthTest(true);
        pipeline->setDepthWrite(!translucent);
        pipeline->setDepthOp(QRhiGraphicsPipeline::Less);
        QRhiGraphicsPipeline::TargetBlend blend;
        blend.enable = true;
        blend.srcColor = QRhiGraphicsPipeline::SrcAlpha;
        blend.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        blend.srcAlpha = QRhiGraphicsPipeline::One;
        blend.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        pipeline->setTargetBlends({blend});
        pipeline->setCullMode(cull);
        pipeline->setFrontFace(kFrontFace);
        pipeline->setSampleCount(target_->sampleCount());
        if (!pipeline->create()) {
            delete pipeline;
            return static_cast<QRhiGraphicsPipeline *>(nullptr);
        }
        return pipeline;
    };
    for (auto &row : model_pipelines_.cells)
        for (QRhiGraphicsPipeline *&pipeline : row)
            pipeline = nullptr;
    model_pipelines_.cells[0][0] = make_model_pipeline(QRhiGraphicsPipeline::Back, false);
    model_pipelines_.cells[0][1] = make_model_pipeline(QRhiGraphicsPipeline::Back, true);
    model_pipelines_.cells[1][0] = make_model_pipeline(QRhiGraphicsPipeline::None, false);
    model_pipelines_.cells[1][1] = make_model_pipeline(QRhiGraphicsPipeline::None, true);
    if (model_pipelines_.cells[0][0] == nullptr || model_pipelines_.cells[0][1] == nullptr ||
        model_pipelines_.cells[1][0] == nullptr || model_pipelines_.cells[1][1] == nullptr) {
        refuse(failure, TextBuilder()
                            .literal("[FAIL] viewport: cannot create the four model pipeline cells: the ")
                            .literal(rhi_backend_name(graphics))
                            .literal(" device rejected the shader segments model.vert / model.frag against"
                                     " the model vertex layout and the material resources"));
        return false;
    }

    pixel_uniform_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kCameraUniformBytes);
    if (!pixel_uniform_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the pixel uniform buffer of the handle layer";
        return false;
    }
    pixel_shader_resources_ = graphics->newShaderResourceBindings();
    pixel_shader_resources_->setBindings(
        {QRhiShaderResourceBinding::uniformBuffer(0, QRhiShaderResourceBinding::VertexStage, pixel_uniform_buffer_)});
    if (!pixel_shader_resources_->create()) {
        *failure = "[FAIL] viewport: cannot create the shader resource bindings of the handle layer";
        return false;
    }

    std::string wire_shader_failure;
    const QShader wire_vertex = load_shader(wire_source::kVertexResource, QShader::VertexStage, wire_shader_failure);
    if (!wire_vertex.isValid()) {
        *failure = wire_shader_failure;
        return false;
    }
    const QShader wire_fragment =
        load_shader(wire_source::kFragmentResource, QShader::FragmentStage, wire_shader_failure);
    if (!wire_fragment.isValid()) {
        *failure = wire_shader_failure;
        return false;
    }

    const auto make_wire_pipeline = [&](QRhiShaderResourceBindings *resources, bool depth_test) {
        QRhiGraphicsPipeline *pipeline = graphics->newGraphicsPipeline();
        pipeline->setTopology(QRhiGraphicsPipeline::Lines);
        pipeline->setShaderStages({QRhiShaderStage(QRhiShaderStage::Vertex, wire_vertex),
                                   QRhiShaderStage(QRhiShaderStage::Fragment, wire_fragment)});
        pipeline->setVertexInputLayout(wire_layout());
        pipeline->setShaderResourceBindings(resources);
        pipeline->setRenderPassDescriptor(target_->renderPassDescriptor());
        pipeline->setDepthTest(depth_test);
        pipeline->setDepthWrite(depth_test);
        pipeline->setDepthOp(QRhiGraphicsPipeline::Less);
        pipeline->setCullMode(QRhiGraphicsPipeline::None);
        pipeline->setSampleCount(target_->sampleCount());
        if (!pipeline->create()) {
            delete pipeline;
            return static_cast<QRhiGraphicsPipeline *>(nullptr);
        }
        return pipeline;
    };
    world_wire_pipeline_ = make_wire_pipeline(shader_resources_, true);
    screen_wire_pipeline_ = make_wire_pipeline(pixel_shader_resources_, false);
    if (world_wire_pipeline_ == nullptr || screen_wire_pipeline_ == nullptr) {
        *failure = "[FAIL] viewport: cannot create the line pipelines of the overlays: the device rejected"
                   " wire.vert or wire.frag against the wire layout";
        return false;
    }
    //   骨骼叠加层自成一族：模板 + 每骨一份实例。它的管线与缓冲归它自己，换设备或换目标才重建。
    if (!bone_overlay_.prepare(graphics, target_, target_->sampleCount(), failure))
        return false;
    screen_wire_buffer_ = graphics->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer,
                                              static_cast<quint32>(kMaxScreenWireVertices * kWireStride));
    if (!screen_wire_buffer_->create()) {
        *failure = "[FAIL] viewport: cannot create the vertex buffer of the handle layer";
        return false;
    }
    ready_ = true;
    return true;
}

bool RenderCore::upload(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, Upload *uploaded, std::string *failure,
                        std::vector<std::string> *log, RenderCoreCost *cost) {
    //   这一段的钟停在 resourceUpdate 那一行之前：铺进更新批的是上传，把批量送进设备的是交接。
    QElapsedTimer staging;
    if (cost != nullptr)
        staging.start();
    if (!ready_ || graphics_ == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch before its pipeline was built";
        return false;
    }
    if (cb == nullptr) {
        *failure = "[FAIL] viewport: the render core was asked to upload a batch outside a command buffer";
        return false;
    }
    //   每一族按身份分别决定重建什么：身份没变就留着上一拍那一份缓冲（不重建、不重传）。
    //   实例的个数变了，缓冲与身份就配不上了，对不上就整批重来。
    if (skinned_.size() != frame.instances.size())
        drop_geometry();
    skinned_.resize(frame.instances.size());
    index_buffers_.resize(frame.instances.size(), nullptr);
    index_counts_.resize(frame.instances.size(), 0);
    asset_geometry_ids_.resize(frame.instances.size(), 0);

    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    if (batch == nullptr) {
        *failure = "[FAIL] viewport: the device handed out no resource update batch for this round's upload (every"
                   " batch in the pool is still in use)";
        return false;
    }
    HandOver hand_over(cb, batch);
    Upload tally;
    //   凭什么跳过：这一格记的是**这一拍真的没做的事**的理由（没有东西可放进去的那一份）。
    TextBuilder skipped;
    std::size_t skipped_lines = 0;
    //   这一拍每一份实例的资产几何身份（材质段那一族拿它当自己的身份）。
    std::vector<std::size_t> current_asset_geometry_ids;
    current_asset_geometry_ids.reserve(frame.instances.size());
    //   这一拍有没有新建过一份"每拍那一半"的缓冲：逐段的着色资源指向它，于是那些资源得跟着重建。
    bool a_beat_buffer_was_created = false;
    //   这一拍有没有一份实例的骨流真的传上去了：材质的颜色与形态权重同属这一半，于是它也换了。
    bool a_beat_was_transferred = false;
    for (std::size_t at = 0; at < frame.instances.size(); at++) {
        const RenderCoreInstance &instance = frame.instances[at];
        InstanceBuffers &resident = skinned_[at];
        const std::size_t vertex_bytes = instance.vertex_floats * sizeof(float);
        const std::size_t attribute_bytes = instance.attribute_floats * sizeof(float);
        tally.vertex_bytes += vertex_bytes;
        tally.index_bytes += instance.index_count * sizeof(std::uint32_t);
        tally.instances += 1;
        current_asset_geometry_ids.push_back(instance.asset_geometry_id);
        //   不变的那一半（静置顶点流与每顶点的蒙皮属性）：按资产几何的身份命中。身份没变 = 这几条字节
        //   已经在设备上，于是这一拍一个字节也不传 —— 换帧、换姿态都不动它。
        const bool still_hits = instance.asset_geometry_id != 0 &&
                                resident.asset_geometry_id == instance.asset_geometry_id &&
                                resident.vertex_bytes == vertex_bytes && resident.attribute_bytes == attribute_bytes;
        if (still_hits) {
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(": the still mesh hit (the asset geometry #")
                .integer(static_cast<long long>(instance.asset_geometry_id))
                .literal(" is the same one: the rest vertex stream and its skin attributes are already on the device)");
        } else if (instance.vertices != nullptr && instance.vertex_floats > 0) {
            const auto a_static_buffer = [&](QRhiBuffer **slot, const void *bytes, std::size_t count,
                                             const char *what) {
                delete *slot;
                *slot = nullptr;
                QRhiBuffer *fresh =
                    graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, static_cast<quint32>(count));
                if (fresh == nullptr || !fresh->create()) {
                    delete fresh;
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the ")
                                        .literal(what)
                                        .literal(" (")
                                        .integer(static_cast<long long>(count))
                                        .literal(" bytes, instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(")"));
                    return false;
                }
                batch->uploadStaticBuffer(fresh, bytes);
                *slot = fresh;
                return true;
            };
            const char *const creation = instance.asset_geometry_id != resident.asset_geometry_id
                                             ? "asset geometry changed"
                                             : "buffer size changed";
            if (!a_static_buffer(&resident.vertices, instance.vertices, vertex_bytes, "vertex buffer"))
                return false;
            tally.facts.created_vertex_buffers += 1;
            tally.facts.uploaded_vertex_bytes += vertex_bytes;
            resident.vertex_bytes = vertex_bytes;
            resident.asset_geometry_id = instance.asset_geometry_id;
            if (instance.skin_attributes != nullptr && attribute_bytes > 0) {
                if (!a_static_buffer(&resident.attributes, instance.skin_attributes, attribute_bytes,
                                     "skin attribute buffer"))
                    return false;
                tally.facts.created_skin_attribute_buffers += 1;
                tally.facts.uploaded_skin_attribute_bytes += attribute_bytes;
                resident.attribute_bytes = attribute_bytes;
            }
            if (instance.morph_hits != nullptr && instance.morph_hit_count > 0) {
                const std::size_t columns = static_cast<std::size_t>(kMorphHitColumns);
                const std::size_t rows = (instance.morph_hit_count + columns - 1) / columns;
                const std::size_t hit_bytes =
                    rows * columns * static_cast<std::size_t>(cpu_render::kMorphHitFloats) * sizeof(float);
                delete resident.morph_hits_texture;
                resident.morph_hits_texture = nullptr;
                QRhiTexture *fresh = graphics_->newTexture(QRhiTexture::RGBA32F,
                                                           QSize(static_cast<int>(columns), static_cast<int>(rows)));
                if (fresh == nullptr || !fresh->create()) {
                    delete fresh;
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the morph offset texture (")
                                        .integer(static_cast<long long>(columns))
                                        .literal("x")
                                        .integer(static_cast<long long>(rows))
                                        .literal(", instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(")"));
                    return false;
                }
                //   最后一行只有前几段是真的：整张纹理按满行上传，尾巴补 0，读不到的段权重是 0。
                std::vector<float> padded(rows * columns * static_cast<std::size_t>(cpu_render::kMorphHitFloats), 0.0f);
                std::memcpy(padded.data(), instance.morph_hits,
                            instance.morph_hit_count * static_cast<std::size_t>(cpu_render::kMorphHitFloats) *
                                sizeof(float));
                batch->uploadTexture(
                    fresh,
                    QRhiTextureUploadDescription(QRhiTextureUploadEntry(
                        0, 0,
                        QRhiTextureSubresourceUploadDescription(padded.data(), static_cast<quint32>(hit_bytes)))));
                resident.morph_hits_texture = fresh;
                tally.facts.created_skin_attribute_buffers += 1;
                tally.facts.uploaded_skin_attribute_bytes += hit_bytes;
            }
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(": the still mesh was transferred (the ")
                .literal(creation)
                .literal("): the rest vertex stream and its skin attributes go up once per asset");
        } else {
            delete resident.vertices;
            resident.vertices = nullptr;
            delete resident.attributes;
            resident.attributes = nullptr;
            delete resident.morph_hits_texture;
            resident.morph_hits_texture = nullptr;
            resident.asset_geometry_id = 0;
            resident.vertex_bytes = 0;
            resident.attribute_bytes = 0;
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(" carries no still mesh");
        }

        //   每拍变的那一半（骨矩阵流与形态权重）：按版本号命中。版本没变 = 这一份骨矩阵流已经在设备上。
        const std::string_view version = instance.bone_stream_version == nullptr
                                             ? std::string_view()
                                             : std::string_view(instance.bone_stream_version);
        if (instance.morph_weight_count > kSkinMorphLimit) {
            refuse(failure, TextBuilder()
                                .literal("[FAIL] viewport: instance ")
                                .integer(static_cast<long long>(instance.index))
                                .literal(" carries ")
                                .integer(static_cast<long long>(instance.morph_weight_count))
                                .literal(" morph weight(s) and the morph weight stream holds ")
                                .integer(static_cast<long long>(kSkinMorphLimit))
                                .literal(": refuse to draw it with a stream that would be cut short"));
            return false;
        }
        if (instance.material_value_count != segment_count_of(instance)) {
            refuse(failure, TextBuilder()
                                .literal("[FAIL] viewport: instance ")
                                .integer(static_cast<long long>(instance.index))
                                .literal(" carries ")
                                .integer(static_cast<long long>(instance.material_value_count))
                                .literal(" material value(s) for ")
                                .integer(static_cast<long long>(segment_count_of(instance)))
                                .literal(" material segment(s): the colours of one beat and the material sections"
                                         " of one asset have to line up"));
            return false;
        }
        const std::size_t bone_rows = instance.bone_count + 1;
        const std::size_t bone_bytes = bone_rows * sizeof(Mat4);
        const std::size_t weight_rows = (instance.morph_weight_count + 3) / 4;
        const std::size_t weight_bytes = weight_rows * 4 * sizeof(float);
        if (resident.bone_stream_texture != nullptr && resident.morph_weights != nullptr &&
            version == std::string_view(resident.bone_stream_version)) {
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(": the bone matrix stream hit (the version '")
                .literal(version)
                .literal("' did not change: the bone matrices and the morph weights are already on the device)");
        } else {
            //   两张表都按版本命中：容量不变就复用，只把这一拍的字节写进去。
            const std::size_t bone_texels = bone_rows * kBoneStreamTexelsPerBone;
            const std::size_t bone_texture_rows = (bone_texels + kBoneStreamColumns - 1) / kBoneStreamColumns;
            const bool bone_fits = resident.bone_stream_texture != nullptr &&
                                   resident.bone_stream_texture->pixelSize() ==
                                       QSize(static_cast<int>(kBoneStreamColumns), static_cast<int>(bone_texture_rows));
            if (!bone_fits) {
                delete resident.bone_stream_texture;
                resident.bone_stream_texture =
                    graphics_->newTexture(QRhiTexture::RGBA32F, QSize(static_cast<int>(kBoneStreamColumns),
                                                                      static_cast<int>(bone_texture_rows)));
                if (resident.bone_stream_texture == nullptr || !resident.bone_stream_texture->create()) {
                    delete resident.bone_stream_texture;
                    resident.bone_stream_texture = nullptr;
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the bone matrix texture (")
                                        .integer(static_cast<long long>(kBoneStreamColumns))
                                        .literal("x")
                                        .integer(static_cast<long long>(bone_texture_rows))
                                        .literal(" RGBA32F, instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(")"));
                    return false;
                }
                tally.facts.created_beat_buffers += 1;
                a_beat_buffer_was_created = true;
            }
            if (resident.morph_weights == nullptr) {
                resident.morph_weights = graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer,
                                                              static_cast<quint32>(kSkinMorphRows * 4 * sizeof(float)));
                if (resident.morph_weights == nullptr || !resident.morph_weights->create()) {
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the morph weight buffer (")
                                        .integer(static_cast<long long>(kSkinMorphRows * 4 * sizeof(float)))
                                        .literal(" bytes, instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(")"));
                    return false;
                }
                tally.facts.created_beat_buffers += 1;
                a_beat_buffer_was_created = true;
            }
            //   只传这一具骨架真的有的那几行：骨数加最后那一行单位矩阵（形态权重同理，只传用到的那几行）。
            if (instance.bone_matrices != nullptr && bone_bytes > 0) {
                //   贴图整张按满行上传，最后一行的尾巴补 0：读不到的那几格永远没人取（每根骨的格数正好满四格）。
                const std::size_t padded_floats = bone_texture_rows * kBoneStreamColumns * 4;
                bone_stream_scratch_.assign(padded_floats, 0.0f);
                std::memcpy(bone_stream_scratch_.data(), instance.bone_matrices, bone_bytes);
                batch->uploadTexture(
                    resident.bone_stream_texture,
                    QRhiTextureUploadDescription(QRhiTextureUploadEntry(
                        0, 0,
                        QRhiTextureSubresourceUploadDescription(bone_stream_scratch_.data(),
                                                                static_cast<quint32>(padded_floats * sizeof(float))))));
                tally.bone_matrix_bytes += bone_bytes;
                tally.facts.uploaded_bone_matrix_bytes += bone_bytes;
                tally.facts.uploaded_bone_matrix_rows += bone_rows;
            }
            if (instance.morph_weights != nullptr && weight_bytes > 0) {
                batch->updateDynamicBuffer(resident.morph_weights, 0, weight_bytes, instance.morph_weights);
                tally.morph_weight_bytes += weight_bytes;
                tally.facts.uploaded_morph_weight_bytes += weight_bytes;
            }
            resident.bone_stream_version.assign(version);
            a_beat_was_transferred = true;
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(": the bone matrix stream was transferred (the version became '")
                .literal(version)
                .literal("'): ")
                .integer(static_cast<long long>(bone_bytes))
                .literal(" byte(s) of bone matrices and ")
                .integer(static_cast<long long>(weight_bytes))
                .literal(" byte(s) of morph weights");
        }
        //   索引流：身份（这一份实例的资产几何）没变就命中 —— 不重建、不重传。
        const std::size_t index_bytes = instance.index_count * sizeof(std::uint32_t);
        const bool index_hits = instance.asset_geometry_id != 0 && index_buffers_[at] != nullptr &&
                                asset_geometry_ids_[at] == instance.asset_geometry_id &&
                                static_cast<std::size_t>(index_buffers_[at]->size()) == index_bytes;

        if (instance.indices != nullptr && instance.index_count > 0) {
            if (index_hits) {
                skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                    .literal("instance ")
                    .integer(static_cast<long long>(instance.index))
                    .literal(": the index stream hit (the asset geometry #")
                    .integer(static_cast<long long>(instance.asset_geometry_id))
                    .literal(" is the same one)");
            } else {
                delete index_buffers_[at];
                index_buffers_[at] = nullptr;
                QRhiBuffer *fresh = graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer,
                                                         static_cast<quint32>(index_bytes));
                if (!fresh->create()) {
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the index buffer (")
                                        .integer(static_cast<long long>(index_bytes))
                                        .literal(" bytes, instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(")"));
                    delete fresh;
                    return false;
                }
                if (static_cast<std::size_t>(fresh->size()) != index_bytes) {
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(" has index buffer size ")
                                        .integer(static_cast<long long>(fresh->size()))
                                        .literal(" which does not match the ")
                                        .integer(static_cast<long long>(index_bytes))
                                        .literal(" bytes about to be uploaded"));
                    delete fresh;
                    return false;
                }
                batch->uploadStaticBuffer(fresh, instance.indices);
                index_buffers_[at] = fresh;
                tally.facts.created_index_buffers += 1;
                tally.facts.uploaded_index_bytes += index_bytes;
            }
        } else {
            delete index_buffers_[at];
            index_buffers_[at] = nullptr;
            skipped.literal(skipped_lines++ == 0 ? "" : "; ")
                .literal("instance ")
                .integer(static_cast<long long>(instance.index))
                .literal(" carries no index stream");
        }
        index_counts_[at] = static_cast<std::uint32_t>(instance.index_count);
    }

    std::size_t segments = 0;
    for (const RenderCoreInstance &instance : frame.instances)
        segments += segment_count_of(instance);
    //   材质段那一族：身份（每一份实例的资产几何）没变就留着上一拍那一份 uniform 缓冲与逐段的着色资源。
    //   逐段的着色资源里还接着这一份实例的骨矩阵流与形态权重，那两条缓冲新建过就一并重建。
    //   上一拍画过品红的也算没命中：那一格是"这一次没读到"，这一拍要再问一遍，读到了就画回贴图。
    //   上一拍染不染色也是这一族的身份：颜色就装在这一族 uniform 里，两种写法是两份字节。
    const std::size_t cells_per_material = kMaterialUniformBytes / sizeof(float);
    const bool last_batch_drew_a_marker = markers_in_last_batch_ > 0;
    const bool materials_hit = material_buffer_ != nullptr && material_resources_.size() == segments &&
                               asset_geometry_ids_ == current_asset_geometry_ids && !a_beat_buffer_was_created &&
                               !last_batch_drew_a_marker && part_colours_in_last_batch_ == frame.part_colours;
    if (!materials_hit) {
        for (QRhiShaderResourceBindings *resources : material_resources_)
            delete resources;
        material_resources_.clear();
        delete material_buffer_;
        material_buffer_ = nullptr;
    }
    if (segments == 0) {
        skipped.literal(skipped_lines++ == 0 ? "" : "; ").literal("this batch carries no material segment");
        //   没有一段材质要画：这一帧的着色资源已经不在了（上面那一族刚删完），于是显存里那几张也都不必留。
        textures_.release_entries();
    }
    if (segments > 0 && !materials_hit) {
        material_static_cells_.assign(segments * cells_per_material, 0.0f);
        textures_.begin_round();
        const std::size_t bytes = segments * kMaterialUniformStride;
        material_buffer_ =
            graphics_->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, static_cast<quint32>(bytes));
        if (!material_buffer_->create()) {
            refuse(failure, TextBuilder()
                                .literal("[FAIL] viewport: cannot create the material uniform buffer (")
                                .integer(static_cast<long long>(bytes))
                                .literal(" bytes for ")
                                .integer(static_cast<long long>(segments))
                                .literal(" material segment(s))"));
            delete material_buffer_;
            material_buffer_ = nullptr;
            return false;
        }
        tally.facts.created_material_buffers += 1;
        std::size_t at = 0;
        std::size_t built_in_toons = 0;
        std::size_t subtexture_materials = 0;
        std::vector<std::string> said;
        for (std::size_t instance_at = 0; instance_at < frame.instances.size(); instance_at++) {
            const RenderCoreInstance &instance = frame.instances[instance_at];
            const std::string model_path =
                instance.model_path == nullptr ? std::string() : std::string(instance.model_path);
            for (std::size_t slot = 0; slot < segment_count_of(instance); slot++, at++) {
                const cpu_render::MaterialSegment &material = instance.materials[slot];
                const quint32 offset = static_cast<quint32>(at * kMaterialUniformStride);
                float uniform[kMaterialUniformBytes / sizeof(float)] = {};
                uniform[4] = kAlphaTestThreshold;
                uniform[8] = kMarkerRgba[0] / 255.0f;
                uniform[9] = kMarkerRgba[1] / 255.0f;
                uniform[10] = kMarkerRgba[2] / 255.0f;
                uniform[15] = kAmbientShare;
                uniform[20] = kToonRampPinnedCoordinate;
                //   toon 那一格占 20..23（四个 float），球面从 24 起：x = 模式，y = y 符号。
                uniform[24] = 0.0f;
                uniform[25] = kSphereUvYSign;
                //   按部位染色那一格占 28..31：rgb 是这一段所在组的颜色，w = 1 说这一帧染色（着色器据此既不采
                //   贴图也不打光）。染色关着时四格全 0，于是两种写法在这一格上分得开，缓冲因此不能混用。
                const cpu_render::PartColour part = cpu_render::part_colour_of(slot);
                uniform[28] = frame.part_colours ? static_cast<float>(part.red) / 255.0f : 0.0f;
                uniform[29] = frame.part_colours ? static_cast<float>(part.green) / 255.0f : 0.0f;
                uniform[30] = frame.part_colours ? static_cast<float>(part.blue) / 255.0f : 0.0f;
                uniform[31] = frame.part_colours ? 1.0f : 0.0f;
                //   这张材质挂的那一格贴图：没挂 = 1x1 白，挂了解不开 = 1x1 品红 + 一句点名理由。
                const auto declared_of = [&instance](int slot_index) {
                    return slot_index >= 0 && static_cast<std::size_t>(slot_index) < instance.texture_count &&
                                   instance.textures != nullptr
                               ? std::string(instance.textures[slot_index])
                               : std::string();
                };
                const std::string declared = declared_of(material.diffuse_texture);
                const TextureTable::Lookup texture = textures_.acquire(batch, model_path, declared, failure);
                if (texture.texture == nullptr)
                    return false;
                uniform[5] = texture.marker ? 1.0f : 0.0f;
                tally.marker_segments += texture.marker ? 1 : 0;
                //   球面：乘算与加算各有一格，取样点由视空间法线定。subtexture 那一格各家实现的算式互相矛盾
                //   （没有出处），这一版按无球面画，并在这一帧末尾按份数报一句。挂了球面图却解不开的也按无球面
                //   画，并留一行点名理由：深色材质乘上品红标记会把它压成一团近黑，"这一块坏了"就不再可见。
                QRhiTexture *sphere = nullptr;
                if (material.sphere_texture >= 0 && (material.sphere_mode == cpu_render::kSphereModeMultiply ||
                                                     material.sphere_mode == cpu_render::kSphereModeAdd)) {
                    if (const std::string sphere_declared = declared_of(material.sphere_texture);
                        !sphere_declared.empty()) {
                        const TextureTable::Lookup map = textures_.acquire(batch, model_path, sphere_declared, failure);
                        if (map.texture == nullptr)
                            return false;
                        if (map.problem.empty()) {
                            sphere = map.texture;
                            uniform[24] = material.sphere_mode == cpu_render::kSphereModeAdd ? 2.0f : 1.0f;
                        } else if (log != nullptr) {
                            const std::string line = TextBuilder()
                                                         .literal("[WARN] render: material '")
                                                         .literal(material.name)
                                                         .literal("' sphere map '")
                                                         .literal(sphere_declared)
                                                         .literal("' cannot be decoded: ")
                                                         .literal(map.problem)
                                                         .literal("; this material is drawn without a sphere map")
                                                         .take();
                            bool repeated = false;
                            for (const std::string &kept : said)
                                repeated = repeated || kept == line;
                            if (!repeated) {
                                said.push_back(line);
                                log->push_back(line);
                            }
                        }
                    }
                }
                if (material.sphere_mode == cpu_render::kSphereModeSubTexture)
                    subtexture_materials++;
                std::copy(uniform, uniform + cells_per_material,
                          material_static_cells_.begin() + static_cast<std::ptrdiff_t>(at * cells_per_material));
                if (!texture.problem.empty() && log != nullptr) {
                    const std::string line = TextBuilder()
                                                 .literal("[WARN] render: material '")
                                                 .literal(material.name)
                                                 .literal("' texture '")
                                                 .literal(declared)
                                                 .literal("' cannot be decoded: ")
                                                 .literal(texture.problem)
                                                 .literal("; this material is drawn magenta")
                                                 .take();
                    bool repeated = false;
                    for (const std::string &kept : said)
                        repeated = repeated || kept == line;
                    if (!repeated) {
                        said.push_back(line);
                        log->push_back(line);
                    }
                }
                //   toon：内建编号（那一格是 0..9 的数、盘上没有文件）与完全没挂的那一格都用程序生成的渐变，
                //   挂了文件就用那张文件，解不开时退回渐变并留一行点名理由。缺资产的那种按这一帧的份数报。
                QRhiTexture *ramp = textures_.generated_ramp();
                if (material.toon_is_shared) {
                    built_in_toons++;
                } else if (const std::string toon_declared = declared_of(material.toon_texture);
                           !toon_declared.empty()) {
                    const TextureTable::Lookup toon = textures_.acquire(batch, model_path, toon_declared, failure);
                    if (toon.texture == nullptr)
                        return false;
                    if (toon.problem.empty()) {
                        ramp = toon.texture;
                    } else if (log != nullptr) {
                        const std::string line = TextBuilder()
                                                     .literal("[WARN] render: material '")
                                                     .literal(material.name)
                                                     .literal("' toon ramp '")
                                                     .literal(toon_declared)
                                                     .literal("' cannot be decoded: ")
                                                     .literal(toon.problem)
                                                     .literal("; this material is drawn with the generated ramp")
                                                     .take();
                        bool repeated = false;
                        for (const std::string &kept : said)
                            repeated = repeated || kept == line;
                        if (!repeated) {
                            said.push_back(line);
                            log->push_back(line);
                        }
                    }
                }
                const InstanceBuffers &resident = skinned_[instance_at];
                QRhiShaderResourceBindings *resources = graphics_->newShaderResourceBindings();
                resources->setBindings(
                    {QRhiShaderResourceBinding::uniformBuffer(0, camera_stages(), uniform_buffer_),
                     QRhiShaderResourceBinding::uniformBuffer(1, QRhiShaderResourceBinding::FragmentStage,
                                                              material_buffer_, offset, kMaterialUniformStride),
                     QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage,
                                                               texture.texture, textures_.sampler()),
                     QRhiShaderResourceBinding::sampledTexture(3, QRhiShaderResourceBinding::FragmentStage, ramp,
                                                               textures_.ramp_sampler()),
                     QRhiShaderResourceBinding::sampledTexture(4, QRhiShaderResourceBinding::FragmentStage,
                                                               sphere == nullptr ? textures_.white() : sphere,
                                                               textures_.sampler()),
                     //   顶点阶段那三格：这一份实例这一拍的骨矩阵流与形态权重，加上随资产常驻的形态偏移表。
                     QRhiShaderResourceBinding::sampledTexture(5, QRhiShaderResourceBinding::VertexStage,
                                                               resident.bone_stream_texture,
                                                               textures_.float_table_sampler()),
                     QRhiShaderResourceBinding::uniformBuffer(6, QRhiShaderResourceBinding::VertexStage,
                                                              resident.morph_weights),
                     QRhiShaderResourceBinding::sampledTexture(7, QRhiShaderResourceBinding::VertexStage,
                                                               resident.morph_hits_texture != nullptr
                                                                   ? resident.morph_hits_texture
                                                                   : placeholder_morph_hit_texture_,
                                                               textures_.float_table_sampler())});
                if (!resources->create()) {
                    refuse(failure, TextBuilder()
                                        .literal("[FAIL] viewport: cannot create the shader resource bindings of "
                                                 "material segment ")
                                        .integer(static_cast<long long>(at))
                                        .literal(" (instance ")
                                        .integer(static_cast<long long>(instance.index))
                                        .literal(", material ")
                                        .integer(static_cast<long long>(slot))
                                        .literal(")"));
                    delete resources;
                    return false;
                }
                material_resources_.push_back(resources);
            }
        }
        //   这一轮建完了：材质段这一轮一次也没问到的格子连同它们的设备贴图在这一行走掉。
        textures_.end_round();
        //   共享 toon 的那一格是内建编号，资产里没有对应的文件：这一帧有几个材质落到那条渐变上说一句，
        //   一句就够（同一个材质重复出现时不重复报），条数是这一帧的材质个数。
        if (built_in_toons > 0 && log != nullptr) {
            log->push_back(TextBuilder()
                               .literal("[WARN] render: ")
                               .integer(static_cast<long long>(built_in_toons))
                               .literal(" material(s) name a built-in toon ramp (a number, not a file in the asset); "
                                        "this frame draws them with the generated ramp")
                               .take());
        }
        //   subtexture 那一格：各家实现的算式互相矛盾（没有出处），这一版按无球面画，这一帧有几个材质声明了它
        //   说一句，条数是这一帧的材质个数。
        if (subtexture_materials > 0 && log != nullptr) {
            log->push_back(TextBuilder()
                               .literal("[WARN] render: ")
                               .integer(static_cast<long long>(subtexture_materials))
                               .literal(" material(s) declare the subtexture sphere mode, whose arithmetic differs "
                                        "between implementations; this frame draws them without a sphere map")
                               .take());
        }
    }
    if (materials_hit)
        skipped.literal(skipped_lines++ == 0 ? "" : "; ")
            .literal("the material segments hit (the asset geometry did not change)");
    //   每段材质 uniform 里形态能改的那几格（材质色与不透明度、环境色、高光色与它的幂）来自这一拍：结构重建过，
    //   或者这一拍有一份骨流换了（材质颜色与形态权重同属这一半），就整份写一遍。没有材质形态的模型因此一拍
    //   也不重传它：它那份颜色的字节与上一拍逐位相同，只是没人问过。
    if (segments > 0 && material_buffer_ != nullptr && (!materials_hit || a_beat_was_transferred)) {
        std::size_t at = 0;
        for (const RenderCoreInstance &instance : frame.instances) {
            for (std::size_t slot = 0; slot < segment_count_of(instance); slot++, at++) {
                float uniform[kMaterialUniformBytes / sizeof(float)] = {};
                const float *given = &material_static_cells_[at * cells_per_material];
                std::copy(given, given + cells_per_material, uniform);
                const cpu_render::MaterialValues &values = instance.material_values[slot];
                for (int cell = 0; cell < 4; cell++)
                    uniform[cell] = values.diffuse[cell];
                for (int channel = 0; channel < 3; channel++) {
                    uniform[12 + channel] = values.ambient[channel];
                    uniform[16 + channel] = values.specular[channel];
                }
                uniform[19] = values.specular[3];
                batch->updateDynamicBuffer(material_buffer_, static_cast<quint32>(at * kMaterialUniformStride),
                                           kMaterialUniformBytes, uniform);
            }
        }
    }
    asset_geometry_ids_ = current_asset_geometry_ids;
    markers_in_last_batch_ = tally.marker_segments;
    part_colours_in_last_batch_ = frame.part_colours;

    const std::vector<float> wires = wire_stream(frame.in_world);
    //   世界线那一族：显示声明（网格与坐标轴那两个开关）没变就留着上一拍那一份。
    const bool world_lines_hit = world_wire_buffer_ != nullptr && world_line_identity_ == frame.world_line_identity;
    if (!wires.empty() && !world_lines_hit) {
        delete world_wire_buffer_;
        world_wire_buffer_ = nullptr;
        const std::size_t bytes = wires.size() * sizeof(float);
        world_wire_buffer_ =
            graphics_->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, static_cast<quint32>(bytes));
        if (!world_wire_buffer_->create()) {
            refuse(failure, TextBuilder()
                                .literal("[FAIL] viewport: cannot create the vertex buffer of the grid and the axes (")
                                .integer(static_cast<long long>(bytes))
                                .literal(" bytes)"));
            delete world_wire_buffer_;
            world_wire_buffer_ = nullptr;
            return false;
        }
        batch->uploadStaticBuffer(world_wire_buffer_, wires.data());
        world_wire_vertices_ = static_cast<std::uint32_t>(wires.size() / kWireFloats);
        tally.facts.created_world_line_buffers += 1;
    } else if (!wires.empty()) {
        skipped.literal(skipped_lines++ == 0 ? "" : "; ")
            .literal("the world lines hit (the display declaration did not change)");
    } else {
        delete world_wire_buffer_;
        world_wire_buffer_ = nullptr;
        world_wire_vertices_ = 0;
        skipped.literal(skipped_lines++ == 0 ? "" : "; ").literal("this batch carries no world line");
    }
    world_line_identity_ = frame.world_line_identity;
    tally.facts.skipped = skipped_lines == 0 ? std::string("nothing was skipped") : skipped.take();
    if (cost != nullptr)
        cost->upload_us += static_cast<double>(staging.nsecsElapsed()) / 1000.0;
    {
        //   把这一批排队的更新交给设备：提交是交接那一段的另一半，字节在这里才真的往设备走。
        const CostClock committing(&RenderCoreCost::hand_over_us, cost);
        hand_over.now();
        //   批交了，铺进去的那几份像素到这里就不再有人读（设备那边拿的是它自己的一份）。
        textures_.drop_uploaded_pixels();
    }
    if (uploaded != nullptr)
        *uploaded = tally;
    return true;
}

bool RenderCore::draw(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, std::string *failure, RenderCoreCost *cost) {
    if (!ready_ || cb == nullptr || model_pipelines_.cells[0][0] == nullptr ||
        model_pipelines_.cells[0][1] == nullptr || model_pipelines_.cells[1][0] == nullptr ||
        model_pipelines_.cells[1][1] == nullptr)
        return true;

    std::vector<float> handles;
    {
        //   这一帧的相机与手柄那几格，加上把这两格与骨骼叠加层那一条送进设备：交接里"提交"的那一半。
        const CostClock committing(&RenderCoreCost::hand_over_us, cost);
        //   两张矩阵各喂一半的读者：frame.view_projection 还是"NDC y 向上"那一份（CPU 那一侧按它把叠加层的
        //   记录摆到像素里），交进设备的那一份按这块设备的 NDC 方向镜像过。
        const Mat4 clip_camera = clip_camera_matrix(frame.view_projection, y_up_in_ndc_);
        const Mat4 pixel_matrix = pixel_matrix_of(frame.pixels, y_up_in_ndc_);
        //   相机那一格：viewproj 在前（世界那几条线的着色器只读它），后面是 view 自己与 eye 的位置。
        float uniform[kCameraUniformBytes / sizeof(float)] = {};
        std::memcpy(uniform, clip_camera.m, 16 * sizeof(float));
        std::memcpy(uniform + 16, frame.view.m, 16 * sizeof(float));
        uniform[32] = frame.eye.x;
        uniform[33] = frame.eye.y;
        uniform[34] = frame.eye.z;

        handles = wire_stream(frame.on_screen);
        if (handles.size() / kWireFloats > kMaxScreenWireVertices) {
            handles.clear();
        }
        QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
        if (batch == nullptr) {
            *failure = "[FAIL] viewport: the device handed out no resource update batch for this round's drawing"
                       " (every batch in the pool is still in use)";
            return false;
        }
        batch->updateDynamicBuffer(uniform_buffer_, 0, sizeof(uniform), uniform);
        if (pixel_uniform_buffer_ != nullptr)
            batch->updateDynamicBuffer(pixel_uniform_buffer_, 0, sizeof(pixel_matrix.m), pixel_matrix.m);
        if (screen_wire_buffer_ != nullptr && !handles.empty())
            batch->updateDynamicBuffer(screen_wire_buffer_, 0, handles.size() * sizeof(float), handles.data());
        //   骨骼叠加层那一拍：输入没变就一次也不重建（那一笔由它自己数），更新记进同一个 batch。
        bone_overlay_.record_beat(batch, frame.bone_overlay, frame.pixels, frame.bone_overlay_scale,
                                  frame.view_projection, clip_camera, pixel_matrix);
        cb->resourceUpdate(batch);
    }
    //   记进调用方目标的那一段：一个回合加上每条材质段一次索引绘制。钟在这一段结束时停。
    const CostClock recording(&RenderCoreCost::draw_us, cost);
    cb->beginPass(target_, display_.clear_colour, {1.0f, 0});
    //   Vulkan 的图形管线一律带动态剪刀矩形（QRhi 不认 UsesScissor，它总要一个），而 QRhi 只在这一步已经绑着一条
    //   管线时才把默认那一格写进命令流；没写过的动态剪刀矩形在绘制时是未定义的。顺序就是这条约束：先绑，再设视口。
    cb->setGraphicsPipeline(world_wire_pipeline_);
    cb->setViewport(
        QRhiViewport(0.0f, 0.0f, static_cast<float>(frame.pixels.width()), static_cast<float>(frame.pixels.height())));
    //   逐段挑管线：剔除看这一段自己的禁用剔除开关，混合看它的不透明度（小于 1 才走混合且不写深度）。
    //   选中的那一条只在换段时才重新绑定；段与段之间不排序，画的顺序就是资产里材质的顺序。
    QRhiGraphicsPipeline *bound = nullptr;
    std::size_t segment = 0;
    for (std::size_t i = 0; i < skinned_.size() && i < frame.instances.size(); i++) {
        const RenderCoreInstance &instance = frame.instances[i];
        const std::size_t segments = segment_count_of(instance);
        const InstanceBuffers &resident = skinned_[i];
        //   形态偏移表不在这张单子里：一个资产没有形态偏移就没有那张贴图（着色资源换的是占位的那一张，而
        //   这种资产的每个顶点那一段都是 0 条，着色器一次也不取它）。把它算作"画不了"，没有形态的模型就整份
        //   都不画了。
        if (resident.vertices == nullptr || resident.attributes == nullptr || resident.bone_stream_texture == nullptr ||
            resident.morph_weights == nullptr || index_buffers_[i] == nullptr || index_counts_[i] == 0) {
            segment += segments;
            continue;
        }
        //   两条顶点缓冲：静置网格与每顶点的那条蒙皮属性；那两半每拍变的东西在着色资源里。
        const QRhiCommandBuffer::VertexInput inputs[2] = {QRhiCommandBuffer::VertexInput(resident.vertices, 0),
                                                          QRhiCommandBuffer::VertexInput(resident.attributes, 0)};
        for (std::size_t slot = 0; slot < segments && segment + slot < material_resources_.size(); slot++) {
            const cpu_render::MaterialSegment &material = instance.materials[slot];
            if (material.index_count == 0)
                continue;
            //   染色的那一帧每一段都按不透明画：着色器交出的是不透明的整份颜色，它要与答案里那一行对上。
            const bool translucent = !frame.part_colours && instance.material_values[slot].diffuse[3] < 1.0f;
            QRhiGraphicsPipeline *wanted = model_pipeline(material.culling_disabled, translucent);
            if (wanted != bound) {
                cb->setGraphicsPipeline(wanted);
                bound = wanted;
            }
            cb->setShaderResources(material_resources_[segment + slot]);
            cb->setVertexInput(0, 2, inputs, index_buffers_[i], material.index_offset * sizeof(quint32),
                               QRhiCommandBuffer::IndexUInt32);
            cb->drawIndexed(material.index_count);
        }
        segment += segments;
    }
    if (world_wire_pipeline_ != nullptr && world_wire_buffer_ != nullptr && world_wire_vertices_ > 0) {
        cb->setGraphicsPipeline(world_wire_pipeline_);
        cb->setShaderResources(shader_resources_);
        const QRhiCommandBuffer::VertexInput input(world_wire_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(world_wire_vertices_);
    }
    bone_overlay_.draw(cb);
    if (screen_wire_pipeline_ != nullptr && screen_wire_buffer_ != nullptr && !handles.empty()) {
        cb->setGraphicsPipeline(screen_wire_pipeline_);
        cb->setShaderResources(pixel_shader_resources_);
        const QRhiCommandBuffer::VertexInput input(screen_wire_buffer_, 0);
        cb->setVertexInput(0, 1, &input);
        cb->draw(static_cast<quint32>(handles.size() / kWireFloats));
    }
    cb->endPass();
    return true;
}

} // namespace gui
} // namespace mmdm
