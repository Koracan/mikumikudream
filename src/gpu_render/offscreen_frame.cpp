#include "gpu_render/offscreen_frame.h"
#include "core/env.h"

#include "core/display_options.h"
#include "core/text_builder.h"
#include "cpu_render/raster.h"
#include "cpu_render/vertex_format.h"
#include "gpu_render/render_core.h"

#include <QtCore/QSize>
#include <QtGui/QColor>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdlib>
#include <memory>
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

void cell(TextBuilder &line, const char *name, std::size_t value) {
    line.literal(" ").literal(name).literal("=").integer(static_cast<long long>(value));
}

RenderCoreFrame frame_of(const cpu_render::RenderRequest &request, const mmdm::values::BoneOverlayFacts &bones) {
    RenderCoreFrame frame;
    frame.pixels = QSize(request.width, request.height);
    frame.view_projection = mat4_mul(request.projection, request.view);
    frame.view = request.view;
    frame.eye = request.eye;
    //   网格与坐标轴：与 cpu 渲染器同一份线段几何、同一份显示选项。手柄不在这里（离屏那一帧没有鼠标）。
    //   相机图形那只视锥不在这条线上：它随叠加层的事实走（session/bone_overlay.h），由那一层过深度画。
    frame.world_line_identity = cpu_render::world_line_identity_of(request.display);
    for (const cpu_render::LineSegment &segment : cpu_render::overlay_segments(request.display)) {
        RenderCoreWire wire;
        wire.from = segment.from;
        wire.to = segment.to;
        wire.colour[0] = segment.colour[0];
        wire.colour[1] = segment.colour[1];
        wire.colour[2] = segment.colour[2];
        frame.in_world.push_back(wire);
    }
    frame.instances.reserve(request.instances.size());
    for (std::size_t index = 0; index < request.instances.size(); index++) {
        const cpu_render::RenderInstanceView &given = request.instances[index];
        RenderCoreInstance instance;
        //   不变的那一半：静置顶点流与每顶点的蒙皮属性（形态偏移表挂在资产上，核心按身份取）。
        instance.vertices = given.vertices;
        instance.vertex_floats = given.vertex_count * cpu_render::kViewportVertexFloats;
        instance.skin_attributes = given.skin_attributes;
        instance.attribute_floats = given.vertex_count * cpu_render::kSkinAttributeFloats;
        instance.morph_hits = given.morph_hits;
        instance.morph_hit_count = given.morph_hit_count;
        //   每拍变的那一半：骨矩阵流与形态权重。
        instance.bone_matrices = given.bone_matrices;
        instance.bone_count = given.bone_count;
        instance.morph_weights = given.morph_weights;
        instance.morph_weight_count = given.morph_weight_count;
        instance.bone_stream_version = given.bone_stream_version;
        instance.indices = given.indices;
        instance.index_count = given.index_count;
        instance.materials = given.materials;
        instance.material_count = given.material_count;
        instance.textures = given.textures;
        instance.texture_count = given.texture_count;
        instance.model_path = given.model_path;
        instance.asset_geometry_id = given.asset_geometry_id;
        instance.index = index;
        frame.instances.push_back(instance);
    }
    frame.bone_overlay = bones;
    //   离屏这一帧按 dpr = 1 画（逻辑 px 就是设备 px）；窗口那一侧按渲染目标 / 控件的那一对换算。
    //   两条路之间只差这一个比例。
    frame.bone_overlay_scale = 1.0f;
    return frame;
}

} // namespace

//   一帧的离屏目标：颜色纹理、深度与 render pass 都随这一对像素建，也随这一对像素放。
struct OffscreenFrame::Target {
    QRhiTexture *colour = nullptr;
    QRhiRenderBuffer *depth = nullptr;
    QRhiRenderPassDescriptor *pass = nullptr;
    QRhiTextureRenderTarget *target = nullptr;

    ~Target() {
        delete target;
        delete pass;
        delete depth;
        delete colour;
    }
};

OffscreenFrame::~OffscreenFrame() { give_everything_back(); }

void OffscreenFrame::give_everything_back() {
    //   核心的管线与缓冲属于这台设备：先放下它们，再放目标，最后放设备。
    core_.release();
    target_.reset();
    pixels_ = QSize();
    graphics_.reset();
    prepared_pair_ = 0;
}

std::string OffscreenFrame::release() {
    give_everything_back();
    TextBuilder line;
    line.literal("offscreen session: released");
    cell(line, "devices", facts_.devices);
    cell(line, "targets", facts_.targets);
    cell(line, "pipelines", facts_.pipelines);
    cell(line, "static_geometry_uploads", facts_.static_geometry_uploads);
    return line.take();
}

bool OffscreenFrame::open_target(const QSize &pixels, std::string *failure) {
    target_.reset();
    pixels_ = QSize();
    std::unique_ptr<Target> target(new Target());
    TextBuilder size;
    size.integer(pixels.width()).literal("x").integer(pixels.height());
    target->colour = graphics_->newTexture(QRhiTexture::RGBA8, pixels, 1,
                                           QRhiTexture::RenderTarget | QRhiTexture::UsedAsTransferSource);
    if (!target->colour->create()) {
        refuse(failure, TextBuilder()
                            .literal("[FAIL] gpu renderer: cannot create the ")
                            .literal(size.value())
                            .literal(" RGBA8 texture to draw into"));
        return false;
    }
    target->depth = graphics_->newRenderBuffer(QRhiRenderBuffer::DepthStencil, pixels);
    if (!target->depth->create()) {
        refuse(failure, TextBuilder()
                            .literal("[FAIL] gpu renderer: cannot create the depth buffer of the ")
                            .literal(size.value())
                            .literal(" offscreen target"));
        return false;
    }
    QRhiTextureRenderTargetDescription description(QRhiColorAttachment(target->colour));
    description.setDepthStencilBuffer(target->depth);
    target->target = graphics_->newTextureRenderTarget(description);
    target->pass = target->target->newCompatibleRenderPassDescriptor();
    target->target->setRenderPassDescriptor(target->pass);
    if (!target->target->create()) {
        refuse(failure, TextBuilder()
                            .literal("[FAIL] gpu renderer: cannot create the ")
                            .literal(size.value())
                            .literal(" offscreen render target"));
        return false;
    }
    target_ = std::move(target);
    pixels_ = pixels;
    facts_.targets += 1;
    pair_ += 1;
    return true;
}

bool OffscreenFrame::device_and_target_for(const RhiRequest &backend, const QSize &pixels, std::string *failure) {
    if (graphics_ == nullptr || backend_.name != backend.name) {
        //   另一块设备是另一个世界：目标、管线与那些缓冲都跟着它走。
        give_everything_back();
        std::unique_ptr<QRhi> fresh = make_verified_rhi(backend, failure);
        if (!fresh)
            return false;
        graphics_ = std::move(fresh);
        backend_ = backend;
        facts_.devices += 1;
    }
    if (target_ != nullptr && pixels_ == pixels)
        return true;
    return open_target(pixels, failure);
}

std::string OffscreenFrame::make_sure_device_stands(const RhiRequest &backend, std::string *failure) {
    if (graphics_ != nullptr && backend_.name == backend.name)
        return {};
    std::unique_ptr<QRhi> fresh = make_verified_rhi(backend, failure);
    if (!fresh)
        return failure->empty() ? std::string("the graphics device could not be built") : *failure;
    give_everything_back();
    graphics_ = std::move(fresh);
    backend_ = backend;
    facts_.devices += 1;
    return {};
}

cpu_render::RenderImage OffscreenFrame::draw(const RhiRequest &backend, const cpu_render::RenderRequest &request,
                                             const mmdm::values::BoneOverlayFacts &bones) {
    return draw_batch_with(backend, frame_of(request, bones));
}

cpu_render::RenderImage OffscreenFrame::draw_batch(const RenderCoreFrame &frame) {
    cpu_render::RenderImage image;
    RhiRequest backend;
    std::string refusal;
    if (!backend_this_run_asks_for(&backend, &refusal)) {
        image.problem = refusal;
        return image;
    }
    return draw_batch_with(backend, frame);
}

cpu_render::RenderImage OffscreenFrame::draw_batch_with(const RhiRequest &backend, const RenderCoreFrame &frame) {
    cpu_render::RenderImage image;
    std::string failure;
    const QSize pixels = frame.pixels;
    if (pixels.width() <= 0 || pixels.height() <= 0) {
        image.problem =
            TextBuilder()
                .literal("[FAIL] gpu renderer: a picture needs two positive sides, and this batch asks for ")
                .integer(pixels.width())
                .literal("x")
                .integer(pixels.height())
                .take();
        return image;
    }
    if (!device_and_target_for(backend, pixels, &failure)) {
        image.problem = failure;
        return image;
    }

    //   清屏色读显示声明那一份：cpu 渲染器写的是同一个数，两种画法因此是同一份观感。
    RenderCoreDisplay display;
    display.clear_colour =
        QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);
    //   设备那一层（管线、采样器、贴图表）只属于一台设备与一个渲染目标：同一对就一个也不重建。
    //   这一对的号是判据，不是那两个指针：目标放下之后紧接着建的那一个可能拿到同一个地址，于是
    //   "指针没变"会把管线留在上一对里（读数会读到目标动了、管线没动）。
    const bool same_pair =
        prepared_pair_ != 0 && prepared_pair_ == pair_ && core_.prepared_for(graphics_.get(), target_->target);
    if (!same_pair) {
        if (!core_.prepare(graphics_.get(), target_->target, display, &failure)) {
            image.problem = failure;
            return image;
        }
        facts_.pipelines += 1;
        prepared_pair_ = pair_;
    }

    QRhiCommandBuffer *cb = nullptr;
    if (graphics_->beginOffscreenFrame(&cb) != QRhi::FrameOpSuccess || cb == nullptr) {
        image.problem = "[FAIL] gpu renderer: the graphics backend refused to start a frame"
                        " (beginOffscreenFrame() handed over no command buffer)";
        return image;
    }
    RenderCore::Upload uploaded;
    if (!core_.upload(cb, frame, &uploaded, &failure, &image.log)) {
        graphics_->endOffscreenFrame();
        image.problem = failure;
        return image;
    }
    if (!core_.draw(cb, frame, &failure)) {
        graphics_->endOffscreenFrame();
        image.problem = failure;
        return image;
    }

    QRhiReadbackResult readback;
    readback.completed = [] {};
    QRhiResourceUpdateBatch *batch = graphics_->nextResourceUpdateBatch();
    if (batch == nullptr) {
        graphics_->endOffscreenFrame();
        image.problem = "[FAIL] gpu renderer: the device handed out no resource update batch for the read-back"
                        " (every batch in the pool is still in use)";
        return image;
    }
    batch->readBackTexture(QRhiReadbackDescription(target_->colour), &readback);
    cb->resourceUpdate(batch);
    graphics_->endOffscreenFrame();

    //   资产几何（索引流）真的又传上去过一张：同一台设备同一份资产只该有这么一张。
    if (uploaded.facts.created_index_buffers > 0)
        facts_.static_geometry_uploads += 1;

    const std::size_t expected =
        static_cast<std::size_t>(pixels.width()) * static_cast<std::size_t>(pixels.height()) * std::size_t{4};
    if (static_cast<std::size_t>(readback.data.size()) != expected || readback.pixelSize != pixels) {
        image.problem = TextBuilder()
                            .literal("[FAIL] gpu renderer: the frame was drawn but ")
                            .integer(static_cast<long long>(readback.data.size()))
                            .literal(" byte(s) came back at ")
                            .integer(readback.pixelSize.width())
                            .literal("x")
                            .integer(readback.pixelSize.height())
                            .literal(" where ")
                            .integer(static_cast<long long>(expected))
                            .literal(" bytes at ")
                            .integer(pixels.width())
                            .literal("x")
                            .integer(pixels.height())
                            .literal(" were expected")
                            .take();
        return image;
    }
    image.ok = true;
    image.width = pixels.width();
    image.height = pixels.height();
    image.rgba8.assign(readback.data.begin(), readback.data.end());
    image.created_beat_buffers = uploaded.facts.created_beat_buffers;
    image.uploaded_bone_matrix_bytes = uploaded.facts.uploaded_bone_matrix_bytes;
    facts_.bone_overlay_beats = core_.bone_overlay_reading().beats;
    facts_.bone_overlay_rebuilds = core_.bone_overlay_reading().rebuilds;
    facts_.bone_overlay_capacity_bytes = core_.bone_overlay_reading().capacity_bytes;
    image.facts = facts_;
    //   这一帧是哪块设备画的，由画它的那个设备说：表里那两格说的是"这一版有它"，不是"这一台是它"。
    image.backend = rhi_backend_name(graphics_.get());
    TextBuilder adapter;
    adapter.literal(rhi_adapter_name(graphics_.get())).literal(" (");
    rhi_device_facts(adapter, graphics_.get());
    image.adapter = adapter.literal(")").take();
    return image;
}

std::unique_ptr<OffscreenFrame> make_offscreen_frame() { return std::unique_ptr<OffscreenFrame>(new OffscreenFrame()); }

OffscreenFrame *offscreen_frame_of(OffscreenSession *held) {
    //   这一层是造它的那一层：主机手里那一格只可能是这里交出去的这一种。
    return dynamic_cast<OffscreenFrame *>(held);
}

} // namespace gui

} // namespace mmdm
