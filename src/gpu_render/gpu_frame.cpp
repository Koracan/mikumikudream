#include "gpu_render/gpu_frame.h"

#include "gpu_render/offscreen_frame.h"

#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

//   这一跑的前端装进来的那一格：设备与目标都在它手里，这一层只借它画一张图。
OffscreenFrameProvider g_the_frame;

std::string the_no_frame_sentence() {
    return "this front end holds no offscreen graphics frame, so there is no device to draw a picture with (the device"
           " belongs to the window of this run, and this run has none)";
}

} // namespace

void set_the_offscreen_frame_provider(OffscreenFrameProvider provider) { g_the_frame = std::move(provider); }

OffscreenFrame *the_offscreen_frame_in_hand() { return g_the_frame ? g_the_frame() : nullptr; }

std::string the_gpu_cannot_draw_now() {
    //   这一格问的是"拿不拿得到一台 QRhi"，不是"平台插件是不是声称有 RHI 组合能力"：离屏目标与设备不需要那份能力，
    //   视口在这台没有显示器的机器上就是这么画的。于是这一句由真建一次设备来答。
    OffscreenFrame *frame = the_offscreen_frame_in_hand();
    if (frame == nullptr)
        return the_no_frame_sentence();
    RhiRequest backend;
    std::string failure;
    if (!the_backend_this_run_asks_for(&backend, &failure))
        return failure;
    return frame->make_sure_the_device_stands(backend, &failure);
}

cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request) {
    cpu_render::RenderImage image;
    if (request.width <= 0 || request.height <= 0) {
        image.problem = "a picture needs two positive sides, and this run asked for " + std::to_string(request.width) +
                        "x" + std::to_string(request.height);
        return image;
    }
    OffscreenFrame *frame = the_offscreen_frame_in_hand();
    if (frame == nullptr) {
        image.problem = the_no_frame_sentence();
        return image;
    }
    RhiRequest backend;
    std::string failure;
    if (!the_backend_this_run_asks_for(&backend, &failure)) {
        image.problem = failure;
        return image;
    }
    const mmdm::values::BoneOverlayFacts bones =
        request.bone_overlay == nullptr ? mmdm::values::BoneOverlayFacts() : *request.bone_overlay;
    return frame->draw(backend, request, bones);
}

} // namespace gui
} // namespace mmdm
