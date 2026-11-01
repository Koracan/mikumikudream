#include "gpu_render/gpu_frame.h"
#include "core/env.h"

#include "gpu_render/offscreen_frame.h"
#include "session/offscreen_session.h"

#include <QtGui/QGuiApplication>
#include <rhi/qrhi.h>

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

} // namespace

void set_the_bone_overlay_facts_provider(BoneOverlayFactsProvider provider) {
    g_bone_overlay_facts_provider = std::move(provider);
}

session::BoneOverlayFacts the_bone_overlay_facts() {
    return g_bone_overlay_facts_provider ? g_bone_overlay_facts_provider() : session::BoneOverlayFacts();
}

std::string the_gpu_cannot_draw_now() {
    //   这一格先建起来：它没有设备也能存在，退出时那一行因此说得清"这一台一个设备都没建"。
    OffscreenFrame *frame = offscreen_frame_of(mmdm::session::the_offscreen_session());
    //   没有图形后端的平台（offscreen 那个插件就是）连一个设备都不该往上建：这一版不在那种宿主上假装出图。
    if (!rhi_can_arrive()) {
        return "the platform plugin '" + QGuiApplication::platformName().toStdString() +
               "' reports no RHI-based rendering capability, so this host has no graphics backend to draw"
               " with (offscreen is one of those platforms)";
    }
    if (frame == nullptr)
        return "this host holds no offscreen session, so it has nowhere to keep the device these pictures need";
    RhiRequest backend;
    std::string failure;
    if (!the_backend_this_run_asks_for(&backend, &failure))
        return failure;
    //   建得起设备这一件事只有真建一次说得出来；建出来的就是画图那一台（不再建一次、也不当场丢掉）：
    //   贴着图的这条管线建不建得起来由第一张图说出来，那也是同一句具名理由。
    return frame->make_sure_the_device_stands(backend, &failure);
}

cpu_render::RenderImage draw_the_frame_with_the_gpu(const cpu_render::RenderRequest &request,
                                                    const session::BoneOverlayFacts &bones) {
    cpu_render::RenderImage image;
    if (request.width <= 0 || request.height <= 0) {
        image.problem = "a picture needs two positive sides, and this run asked for " + std::to_string(request.width) +
                        "x" + std::to_string(request.height);
        return image;
    }
    OffscreenFrame *frame = offscreen_frame_of(mmdm::session::the_offscreen_session());
    if (frame == nullptr) {
        image.problem = "this host holds no offscreen session, so there is no device to draw this frame with";
        return image;
    }
    std::string failure;
    RhiRequest backend;
    if (!the_backend_this_run_asks_for(&backend, &failure)) {
        image.problem = failure;
        return image;
    }
    return frame->draw(backend, request, bones);
}

} // namespace gui
} // namespace mmdm
