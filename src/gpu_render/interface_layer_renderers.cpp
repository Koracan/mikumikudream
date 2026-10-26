#include "cpu_render/interface_layer_renderers.h"

#include "gpu_render/gpu_frame.h"

namespace mmdm {

// 有界面层的那一版多一格 gpu：设备与画法都在 gui/ 这一侧，所以它由界面层交，别的前端交空表。
std::vector<cpu_render::Renderer> interface_layer_renderers() {
    cpu_render::Renderer gpu;
    gpu.name = cpu_render::kGpuRendererName;
    //   骨骼叠加层的事实由挂上来的那一格 provider 交：这一条缝里只有一条 RenderRequest，而层级的事实
    //   不属于它（它是会话与绘制处之间的东西）。
    gpu.render = [](const cpu_render::RenderRequest &request) {
        return gui::draw_the_frame_with_the_gpu(request, gui::the_bone_overlay_facts());
    };
    gpu.why_it_cannot_draw_now = [] { return gui::the_gpu_cannot_draw_now(); };
    return {gpu};
}

} // namespace mmdm
