#include "gpu_render/gpu_frame.h"
#include "core/env.h"

#include "cpu_render/display_options.h"
#include "cpu_render/raster.h"
#include "cpu_render/vertex_format.h"
#include "gpu_render/render_core.h"
#include "gpu_render/viewport_rhi.h"

#include <QtCore/QSize>
#include <QtGui/QColor>
#include <QtGui/QGuiApplication>
#include <rhi/qrhi.h>

#include <cstddef>
#include <cstdlib>
#include <memory>
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

//   有会话的那一侧挂上来的那一格：离屏那一帧的叠加层事实从它取。没有这一格 = 这一帧没有那一层。
BoneOverlayFactsProvider g_bone_overlay_facts_provider;

//   这一跑用哪个图形后端：render_frame 没有 --backend，只有环境变量那条入口（与别的入口同一份解析）。
bool the_backend_this_run_asks_for(RhiRequest *request, std::string *failure) {
    const char *from_env = mmdm::environment("MMDM_RHI_BACKEND");
    const std::string name = from_env == nullptr ? std::string() : std::string(from_env);
    const RhiArgs resolved = resolve_rhi_request(std::string(), false, name, from_env != nullptr);
    if (!resolved.ok) {
        *failure = resolved.error;
        return false;
    }
    *request = resolved.request;
    if (from_env != nullptr)
        request->explicit_request = true;
    return true;
}

//   一帧的离屏目标：颜色纹理、深度与 render pass 都随这一帧建，也随这一帧放。
struct OffscreenTarget {
    QRhiTexture *colour = nullptr;
    QRhiRenderBuffer *depth = nullptr;
    QRhiRenderPassDescriptor *pass = nullptr;
    QRhiTextureRenderTarget *target = nullptr;

    ~OffscreenTarget() {
        delete target;
        delete pass;
        delete depth;
        delete colour;
    }
};

bool open_target(QRhi *graphics, const QSize &pixels, OffscreenTarget *out, std::string *failure) {
    const std::string size = std::to_string(pixels.width()) + "x" + std::to_string(pixels.height());
    out->colour = graphics->newTexture(QRhiTexture::RGBA8, pixels, 1,
                                       QRhiTexture::RenderTarget | QRhiTexture::UsedAsTransferSource);
    if (!out->colour->create()) {
        *failure = "[FAIL] gpu renderer: cannot create the " + size + " RGBA8 texture to draw into";
        return false;
    }
    out->depth = graphics->newRenderBuffer(QRhiRenderBuffer::DepthStencil, pixels);
    if (!out->depth->create()) {
        *failure = "[FAIL] gpu renderer: cannot create the depth buffer of the " + size + " offscreen target";
        return false;
    }
    QRhiTextureRenderTargetDescription description(QRhiColorAttachment(out->colour));
    description.setDepthStencilBuffer(out->depth);
    out->target = graphics->newTextureRenderTarget(description);
    out->pass = out->target->newCompatibleRenderPassDescriptor();
    out->target->setRenderPassDescriptor(out->pass);
    if (!out->target->create()) {
        *failure = "[FAIL] gpu renderer: cannot create the " + size + " offscreen render target";
        return false;
    }
    return true;
}

RenderCoreFrame the_frame_of(const cpu_render::RenderRequest &request, const BoneOverlayFacts &bones) {
    RenderCoreFrame frame;
    frame.pixels = QSize(request.width, request.height);
    frame.view_projection = mat4_mul(request.projection, request.view);
    frame.view = request.view;
    frame.eye = request.eye;
    //   网格与坐标轴：与 cpu 渲染器同一份线段几何、同一份显示选项。手柄不在这里（离屏那一帧没有鼠标）。
    for (const cpu_render::LineSegment &segment : cpu_render::overlay_segments(request.display)) {
        RenderCoreWire wire;
        wire.from = segment.from;
        wire.to = segment.to;
        wire.colour[0] = segment.colour[0];
        wire.colour[1] = segment.colour[1];
        wire.colour[2] = segment.colour[2];
        frame.in_the_world.push_back(wire);
    }
    frame.instances.reserve(request.instances.size());
    for (std::size_t index = 0; index < request.instances.size(); index++) {
        const cpu_render::RenderInstanceView &given = request.instances[index];
        RenderCoreInstance instance;
        instance.vertices = given.vertices;
        instance.vertex_floats = given.vertex_count * cpu_render::kViewportVertexFloats;
        instance.indices = given.indices;
        instance.index_count = given.index_count;
        instance.materials = given.materials;
        instance.material_count = given.material_count;
        instance.textures = given.textures;
        instance.texture_count = given.texture_count;
        instance.model_path = given.model_path;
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

void set_the_bone_overlay_facts_provider(BoneOverlayFactsProvider provider) {
    g_bone_overlay_facts_provider = std::move(provider);
}

BoneOverlayFacts the_bone_overlay_facts() {
    return g_bone_overlay_facts_provider ? g_bone_overlay_facts_provider() : BoneOverlayFacts();
}

std::string the_gpu_cannot_draw_now() {
    //   没有图形后端的平台（offscreen 那个插件就是）连一个设备都不该往上建：这一版不在那种宿主上假装出图。
    if (!rhi_can_arrive()) {
        return "the platform plugin '" + QGuiApplication::platformName().toStdString() +
               "' reports no RHI-based rendering capability, so this host has no graphics backend to draw"
               " with (offscreen is one of those platforms)";
    }
    RhiRequest backend;
    std::string failure;
    if (!the_backend_this_run_asks_for(&backend, &failure))
        return failure;
    const std::unique_ptr<QRhi> graphics = make_verified_rhi(backend, &failure);
    if (!graphics)
        return failure;
    //   建得起设备还不够：贴着图的这条管线在这台设备上到底建不建得起来，只有真建一次才说得出来。一个
    //   最小的离屏目标加一份核心，建成的管线当场丢掉——这一格问的是"兑现得了吗"，不是"画一张"。
    const QSize pixels(8, 8);
    OffscreenTarget target;
    if (!open_target(graphics.get(), pixels, &target, &failure))
        return failure;
    RenderCoreDisplay display;
    display.clear_colour =
        QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);
    RenderCore core;
    if (!core.prepare(graphics.get(), target.target, display, &failure))
        return failure;
    return {};
}

cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request,
                                                    const BoneOverlayFacts &bones) {
    cpu_render::RenderImage image;
    if (request.width <= 0 || request.height <= 0) {
        image.problem = "a picture needs two positive sides, and this run asked for " + std::to_string(request.width) +
                        "x" + std::to_string(request.height);
        return image;
    }
    std::string failure;
    RhiRequest backend;
    if (!the_backend_this_run_asks_for(&backend, &failure)) {
        image.problem = failure;
        return image;
    }
    const std::unique_ptr<QRhi> graphics = make_verified_rhi(backend, &failure);
    if (!graphics) {
        image.problem = failure;
        return image;
    }

    const QSize pixels(request.width, request.height);
    OffscreenTarget target;
    if (!open_target(graphics.get(), pixels, &target, &failure)) {
        image.problem = failure;
        return image;
    }

    //   清屏色读显示声明那一份：cpu 渲染器写的是同一个数，两种画法因此是同一份观感。
    RenderCoreDisplay display;
    display.clear_colour =
        QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);

    RenderCore core;
    if (!core.prepare(graphics.get(), target.target, display, &failure)) {
        image.problem = failure;
        return image;
    }
    const RenderCoreFrame frame = the_frame_of(request, bones);

    QRhiCommandBuffer *cb = nullptr;
    if (graphics->beginOffscreenFrame(&cb) != QRhi::FrameOpSuccess || cb == nullptr) {
        image.problem = "[FAIL] gpu renderer: the graphics backend refused to start a frame"
                        " (beginOffscreenFrame() handed over no command buffer)";
        return image;
    }
    RenderCore::Upload uploaded;
    if (!core.upload(cb, frame, &uploaded, &failure, &image.log)) {
        graphics->endOffscreenFrame();
        image.problem = failure;
        return image;
    }
    core.draw(cb, frame);

    QRhiReadbackResult readback;
    readback.completed = [] {};
    QRhiResourceUpdateBatch *batch = graphics->nextResourceUpdateBatch();
    batch->readBackTexture(QRhiReadbackDescription(target.colour), &readback);
    cb->resourceUpdate(batch);
    graphics->endOffscreenFrame();

    const std::size_t expected =
        static_cast<std::size_t>(request.width) * static_cast<std::size_t>(request.height) * std::size_t{4};
    if (static_cast<std::size_t>(readback.data.size()) != expected || readback.pixelSize != pixels) {
        image.problem = "[FAIL] gpu renderer: the frame was drawn but " + std::to_string(readback.data.size()) +
                        " byte(s) came back at " + std::to_string(readback.pixelSize.width()) + "x" +
                        std::to_string(readback.pixelSize.height()) + " where " + std::to_string(expected) +
                        " bytes at " + std::to_string(request.width) + "x" + std::to_string(request.height) +
                        " were expected";
        return image;
    }
    image.ok = true;
    image.width = request.width;
    image.height = request.height;
    image.rgba8.assign(readback.data.begin(), readback.data.end());
    //   这一帧是哪块设备画的，由画它的那个设备说：表里那两格说的是"这一版有它"，不是"这一台是它"。
    image.backend = rhi_backend_name(graphics.get());
    image.adapter = rhi_adapter_name(graphics.get()) + " (" + rhi_device_facts(graphics.get()) + ")";
    return image;
}

} // namespace gui
} // namespace mmdm
