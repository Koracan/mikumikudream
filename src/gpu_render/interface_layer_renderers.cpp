#include "cpu_render/interface_layer_renderers.h"

#include "gpu_render/gpu_frame.h"

namespace mmdm {

// 有界面层的那一版多一格 gpu：设备与画法都在 gui/ 这一侧，所以它由界面层交，别的前端交空表。
std::vector<cpu_render::Renderer> interface_layer_renderers() {
    cpu_render::Renderer gpu;
    gpu.name = cpu_render::kGpuRendererName;
    //   这一格只交画法：设备、目标与核心在窗口手里，这一格按那台设备画（画不出来时它自己那句具名理由说了算）。
    gpu.render = [](const cpu_render::RenderRequest &request) { return gui::draw_frame_with_gpu(request); };
    //   按部位染色只有这一格认得：那一个颜色进的是每段材质的 uniform，cpu 的光栅一个材质字段都不读。
    gpu.draws_part_colours = true;
    gpu.why_it_cannot_draw_now = [] { return gui::gpu_cannot_draw_now(); };
    return {gpu};
}

} // namespace mmdm
