import mmdm.cpu_render;
import mmdm.text;
#include "gpu_render/gpu_frame.h"

#include "gpu_render/offscreen_frame.h"

#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

//   这一跑的前端装进来的那一格：设备与目标都在它手里，这一层只借它画一张图。
OffscreenFrameProvider g_frame;

std::string no_frame_sentence() {
    return "this front end holds no offscreen graphics frame, so there is no device to draw a picture with (the device"
           " belongs to the window of this run, and this run has none)";
}

} // namespace

void set_offscreen_frame_provider(OffscreenFrameProvider provider) { g_frame = std::move(provider); }

OffscreenFrame *offscreen_frame_in_hand() { return g_frame ? g_frame() : nullptr; }

std::string gpu_cannot_draw_now() {
    //   这一格问的是"拿不拿得到一台 QRhi"，不是"平台插件是不是声称有 RHI 组合能力"：离屏目标与设备不需要那份能力，
    //   视口在这台没有显示器的机器上就是这么画的。于是这一句由真建一次设备来答。
    OffscreenFrame *frame = offscreen_frame_in_hand();
    if (frame == nullptr)
        return no_frame_sentence();
    RhiRequest backend;
    std::string failure;
    if (!backend_this_run_asks_for(&backend, &failure))
        return failure;
    return frame->make_sure_device_stands(backend, &failure);
}

cpu_render::RenderImage draw_frame_with_gpu(const cpu_render::RenderRequest &request) {
    cpu_render::RenderImage image;
    if (request.width <= 0 || request.height <= 0) {
        image.problem = TextBuilder()
                            .literal("a picture needs two positive sides, and this run asked for ")
                            .integer(request.width)
                            .literal("x")
                            .integer(request.height)
                            .take();
        return image;
    }
    OffscreenFrame *frame = offscreen_frame_in_hand();
    if (frame == nullptr) {
        image.problem = no_frame_sentence();
        return image;
    }
    RhiRequest backend;
    std::string failure;
    if (!backend_this_run_asks_for(&backend, &failure)) {
        image.problem = failure;
        return image;
    }
    const mmdm::values::BoneOverlayFacts bones =
        request.bone_overlay == nullptr ? mmdm::values::BoneOverlayFacts() : *request.bone_overlay;
    return frame->draw(backend, request, bones);
}

} // namespace gui
} // namespace mmdm
